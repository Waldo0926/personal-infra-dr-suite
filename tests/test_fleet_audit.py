import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.fleet_audit import audit_once, check_disk, check_mem, check_user_service, evaluate_transitions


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

    def test_check_disk_mem_and_audit_once_dry_run(self) -> None:
        ok_disk, detail_disk = check_disk("/", max_pct=99.9)
        self.assertTrue(ok_disk)
        self.assertIn("% used", detail_disk)

        ok_mem, _ = check_mem(min_avail_gb=0.0)
        self.assertTrue(ok_mem)

        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td) / "state"
            cfg = {"disks": [{"name": "example:root", "path": "/", "max_pct": 99.9}]}
            res = audit_once(state_dir, cfg=cfg, dry_run=True)
            self.assertTrue(res["checks"]["example:root"]["ok"])
            self.assertTrue((state_dir / "state.json").is_file())
            saved = json.loads((state_dir / "state.json").read_text(encoding="utf-8"))
            self.assertIn("example:root", saved)


if __name__ == "__main__":
    unittest.main()
