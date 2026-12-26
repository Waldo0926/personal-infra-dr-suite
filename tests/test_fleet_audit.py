import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

from scripts.fleet_audit import (
    audit_once,
    check_disk,
    check_http,
    check_mem,
    check_user_service,
    evaluate_transitions,
)


class _FakeHttpResponse:
    def __init__(self, status: int) -> None:
        self.status = status

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        return None


class TestFleetAudit(unittest.TestCase):
    def test_evaluate_transitions_alerts_once_and_recovers(self) -> None:
        curr_fail = {"node:disk": {"ok": False, "detail": "91.0% used"}}
        new_fail, recovered = evaluate_transitions({}, curr_fail)
        self.assertEqual(new_fail, ["[FAIL] node:disk: 91.0% used"])
        self.assertEqual(recovered, [])

        # Repeat failure does not emit duplicate alert.
        new_fail2, recovered2 = evaluate_transitions(curr_fail, curr_fail)
        self.assertEqual((new_fail2, recovered2), ([], []))

        curr_ok = {"node:disk": {"ok": True, "detail": "62.0% used"}}
        new_fail3, recovered3 = evaluate_transitions(curr_fail, curr_ok)
        self.assertEqual(new_fail3, [])
        self.assertEqual(recovered3, ["[OK] node:disk: 62.0% used"])

    def test_check_user_service_injects_dbus_env(self) -> None:
        captured: dict[str, object] = {}

        def fake_run_cmd(cmd: list[str], timeout: int = 15, env: dict[str, str] | None = None) -> tuple[int, str]:
            captured["cmd"] = cmd
            captured["env"] = env
            return 0, "active"

        with patch.dict(os.environ, {}, clear=True), patch("scripts.fleet_audit.run_cmd", side_effect=fake_run_cmd):
            ok, detail = check_user_service("example.service", uid=1000)

        self.assertTrue(ok)
        self.assertEqual(detail, "active")
        self.assertEqual(captured["cmd"], ["systemctl", "--user", "is-active", "example.service"])
        env = captured["env"]
        assert isinstance(env, dict)
        self.assertEqual(env["XDG_RUNTIME_DIR"], "/run/user/1000")
        self.assertEqual(env["DBUS_SESSION_BUS_ADDRESS"], "unix:path=/run/user/1000/bus")

    def test_check_disk_mem_and_audit_once_persists_state(self) -> None:
        ok_disk, detail_disk = check_disk("/", max_pct=99.9)
        self.assertTrue(ok_disk)
        self.assertIn("% used", detail_disk)

        ok_mem, _ = check_mem(min_avail_gb=0.0)
        self.assertTrue(ok_mem)

        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td) / "state"
            cfg = {"disks": [{"name": "example:root", "path": "/", "max_pct": 99.9}]}
            res = audit_once(state_dir, cfg=cfg, dry_run=False)
            self.assertTrue(res["checks"]["example:root"]["ok"])
            self.assertTrue((state_dir / "state.json").is_file())
            saved = json.loads((state_dir / "state.json").read_text(encoding="utf-8"))
            self.assertIn("example:root", saved)
            self.assertEqual(saved["example:root"]["fail_streak"], 0)
            self.assertFalse(saved["example:root"]["alerted"])

    def test_audit_once_dry_run_never_mutates_state_or_events(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            # 1. Non-existent state dir is not created on dry-run
            fresh_dir = Path(td) / "fresh"
            with patch(
                "scripts.fleet_audit.run_checks_from_config",
                return_value={"web:blog": {"ok": False, "detail": "HTTP 502"}},
            ):
                res = audit_once(fresh_dir, cfg={}, dry_run=True, fail_threshold=1)
            self.assertEqual(res["new_failures"], ["[FAIL] web:blog: HTTP 502"])
            self.assertFalse(fresh_dir.exists())

            # 2. Existing state.json and events.jsonl remain byte-identical on dry-run
            existing_dir = Path(td) / "existing"
            existing_dir.mkdir()
            state_file = existing_dir / "state.json"
            events_file = existing_dir / "events.jsonl"
            original_state = json.dumps({"web:blog": {"ok": True, "detail": "HTTP 200", "fail_streak": 0, "alerted": False}})
            original_events = '{"ts":"2026-12-26T00:00:00Z","failures":[],"recovered":[]}\n'
            state_file.write_text(original_state, encoding="utf-8")
            events_file.write_text(original_events, encoding="utf-8")

            with (
                patch(
                    "scripts.fleet_audit.run_checks_from_config",
                    return_value={"web:blog": {"ok": False, "detail": "timed out"}},
                ),
                patch("scripts.fleet_audit.subprocess.run") as mock_notify,
            ):
                res2 = audit_once(
                    existing_dir,
                    cfg={},
                    notify_cmd="echo alert",
                    dry_run=True,
                    fail_threshold=1,
                )

            self.assertEqual(res2["new_failures"], ["[FAIL] web:blog: timed out"])
            self.assertEqual(state_file.read_text(encoding="utf-8"), original_state)
            self.assertEqual(events_file.read_text(encoding="utf-8"), original_events)
            mock_notify.assert_not_called()

    def test_check_http_retries_transient_errors_and_recovers(self) -> None:
        http_502 = urllib.error.HTTPError(
            "https://example.invalid/health", 502, "Bad Gateway", hdrs=MagicMock(), fp=None
        )
        side_effects = [
            urllib.error.URLError(ConnectionResetError(104, "Connection reset by peer")),
            http_502,
            _FakeHttpResponse(200),
        ]
        with (
            patch("scripts.fleet_audit.urllib.request.urlopen", side_effect=side_effects) as mock_open,
            patch("scripts.fleet_audit.time.sleep") as mock_sleep,
        ):
            ok, detail = check_http("https://example.invalid/health", retries=3, retry_delay=0.5)

        self.assertTrue(ok)
        self.assertEqual(detail, "HTTP 200")
        self.assertEqual(mock_open.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)

    def test_check_http_does_not_retry_4xx_and_fails_after_exhausting_retries(self) -> None:
        http_404 = urllib.error.HTTPError(
            "https://example.invalid/missing", 404, "Not Found", hdrs=MagicMock(), fp=None
        )
        with (
            patch("scripts.fleet_audit.urllib.request.urlopen", side_effect=[http_404]) as mock_open,
            patch("scripts.fleet_audit.time.sleep") as mock_sleep,
        ):
            ok, detail = check_http("https://example.invalid/missing", retries=3, retry_delay=1.0)
        self.assertFalse(ok)
        self.assertEqual(detail, "HTTP 404")
        self.assertEqual(mock_open.call_count, 1)
        mock_sleep.assert_not_called()

        with (
            patch("scripts.fleet_audit.urllib.request.urlopen", side_effect=TimeoutError("read timed out")) as mock_open2,
            patch("scripts.fleet_audit.time.sleep") as mock_sleep2,
        ):
            ok2, detail2 = check_http("https://example.invalid/slow", retries=3, retry_delay=1.0)
        self.assertFalse(ok2)
        self.assertIn("timed out", detail2)
        self.assertEqual(mock_open2.call_count, 3)
        self.assertEqual(mock_sleep2.call_count, 2)

    def test_consecutive_failure_debounce_suppresses_flapping_and_alerts_on_threshold(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td) / "state"

            # Single transient blip followed by recovery: zero alerts, zero recoveries.
            with patch(
                "scripts.fleet_audit.run_checks_from_config",
                return_value={"web:docs": {"ok": False, "detail": "read timed out"}},
            ):
                r1 = audit_once(state_dir, cfg={}, fail_threshold=2)
            self.assertEqual((r1["new_failures"], r1["recovered"]), ([], []))
            self.assertEqual(r1["checks"]["web:docs"]["fail_streak"], 1)
            self.assertFalse(r1["checks"]["web:docs"]["alerted"])

            with patch(
                "scripts.fleet_audit.run_checks_from_config",
                return_value={"web:docs": {"ok": True, "detail": "HTTP 200"}},
            ):
                r2 = audit_once(state_dir, cfg={}, fail_threshold=2)
            self.assertEqual((r2["new_failures"], r2["recovered"]), ([], []))
            self.assertEqual(r2["checks"]["web:docs"]["fail_streak"], 0)
            self.assertFalse(r2["checks"]["web:docs"]["alerted"])
            self.assertFalse((state_dir / "events.jsonl").exists())

            # Two consecutive failures emit [FAIL] on the 2nd failure; 3rd is silent; recovery emits [OK].
            with patch(
                "scripts.fleet_audit.run_checks_from_config",
                return_value={"web:docs": {"ok": False, "detail": "HTTP 502"}},
            ):
                s1 = audit_once(state_dir, cfg={}, fail_threshold=2)
                s2 = audit_once(state_dir, cfg={}, fail_threshold=2)
                s3 = audit_once(state_dir, cfg={}, fail_threshold=2)
            self.assertEqual((s1["new_failures"], s1["recovered"]), ([], []))
            self.assertEqual(s2["new_failures"], ["[FAIL] web:docs: HTTP 502"])
            self.assertTrue(s2["checks"]["web:docs"]["alerted"])
            self.assertEqual((s3["new_failures"], s3["recovered"]), ([], []))
            self.assertEqual(s3["checks"]["web:docs"]["fail_streak"], 3)

            with patch(
                "scripts.fleet_audit.run_checks_from_config",
                return_value={"web:docs": {"ok": True, "detail": "HTTP 200"}},
            ):
                s4 = audit_once(state_dir, cfg={}, fail_threshold=2)
            self.assertEqual(s4["new_failures"], [])
            self.assertEqual(s4["recovered"], ["[OK] web:docs: HTTP 200"])
            self.assertEqual(s4["checks"]["web:docs"]["fail_streak"], 0)
            self.assertFalse(s4["checks"]["web:docs"]["alerted"])


if __name__ == "__main__":
    unittest.main()
