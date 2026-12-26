#!/usr/bin/env python3
"""Stateful multi-node infrastructure auditor with transition-only alerting.

Supports disk, memory, HTTP endpoints, Docker containers, cron-safe systemd user units,
and optional SSH host checks driven by a JSON configuration file.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import shlex
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def run_cmd(cmd: list[str], timeout: int = 15, env: dict[str, str] | None = None) -> tuple[int, str]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False, env=env)
        return proc.returncode, (proc.stdout + proc.stderr).strip()
    except Exception as exc:  # noqa: BLE001
        return 1, str(exc)


def check_disk(path: str, max_pct: float = 85.0) -> tuple[bool, str]:
    usage = shutil.disk_usage(path)
    pct = usage.used * 100 / usage.total
    free_gb = usage.free / (1024**3)
    return pct < max_pct, f"{pct:.1f}% used ({free_gb:.0f} GB free)"


def check_mem(min_avail_gb: float = 4.0) -> tuple[bool, str]:
    meminfo = Path("/proc/meminfo")
    if not meminfo.is_file():
        return True, "non-linux mem check skipped"
    info: dict[str, int] = {}
    for line in meminfo.read_text(encoding="utf-8").splitlines():
        if ":" in line:
            key, val = line.split(":", 1)
            info[key] = int(val.strip().split()[0])
    avail_gb = info.get("MemAvailable", 0) / (1024**2)
    return avail_gb >= min_avail_gb, f"{avail_gb:.1f} GiB available"


def check_http(
    url: str,
    expected: tuple[int, ...] = (200, 301, 302),
    timeout: float = 15.0,
    retries: int = 3,
    retry_delay: float = 3.0,
) -> tuple[bool, str]:
    attempts = max(1, int(retries))
    last_detail = "unknown error"
    for attempt in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "personal-infra-dr-suite/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = int(resp.status)
                if status in expected:
                    return True, f"HTTP {status}"
                last_detail = f"HTTP {status}"
                if status >= 500 and attempt < attempts:
                    if retry_delay > 0:
                        time.sleep(retry_delay)
                    continue
                return False, last_detail
        except urllib.error.HTTPError as exc:
            status = int(exc.code)
            if status in expected:
                return True, f"HTTP {status}"
            last_detail = f"HTTP {status}"
            if 500 <= status < 600 and attempt < attempts:
                if retry_delay > 0:
                    time.sleep(retry_delay)
                continue
            return False, last_detail
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_detail = str(exc)[:100]
            if attempt < attempts:
                if retry_delay > 0:
                    time.sleep(retry_delay)
                continue
            return False, last_detail
        except Exception as exc:  # noqa: BLE001
            return False, str(exc)[:100]
    return False, last_detail


def check_user_service(name: str, uid: int | None = None) -> tuple[bool, str]:
    """Check `systemctl --user is-active <name>` safely even under stripped cron environments."""
    uid_val = os.getuid() if uid is None else uid
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{uid_val}"
    env = {
        **os.environ,
        "XDG_RUNTIME_DIR": runtime_dir,
        "DBUS_SESSION_BUS_ADDRESS": os.environ.get("DBUS_SESSION_BUS_ADDRESS") or f"unix:path={runtime_dir}/bus",
    }
    rc, out = run_cmd(["systemctl", "--user", "is-active", name], timeout=8, env=env)
    return rc == 0 and out.strip() == "active", out.splitlines()[0] if out else f"rc={rc}"


def check_docker_running(name: str) -> tuple[bool, str]:
    rc, out = run_cmd(["docker", "inspect", "-f", "{{.State.Status}}", name], timeout=8)
    return rc == 0 and out.strip() == "running", out or f"rc={rc}"


def check_ssh_command(host: str, command: str, require_substring: str = "") -> tuple[bool, str]:
    rc, out = run_cmd(["ssh", "-o", "ConnectTimeout=10", host, command], timeout=20)
    if rc != 0:
        return False, f"SSH failed: {out[:100]}"
    if require_substring and require_substring not in out:
        return False, out[:120]
    return True, out[:120]


def extract_check_thresholds(cfg: dict[str, Any]) -> dict[str, int]:
    """Collect optional per-check fail_threshold overrides from config."""
    thresholds: dict[str, int] = {}
    for section in ("disks", "user_services", "docker", "http", "ssh_commands"):
        for item in cfg.get(section, []):
            if "fail_threshold" in item:
                thresholds[str(item["name"])] = max(1, int(item["fail_threshold"]))
    mem_cfg = cfg.get("memory")
    if isinstance(mem_cfg, dict) and "fail_threshold" in mem_cfg:
        thresholds[str(mem_cfg.get("name", "local:memory"))] = max(1, int(mem_cfg["fail_threshold"]))
    return thresholds


def run_checks_from_config(cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw: dict[str, tuple[bool, str]] = {}
    for item in cfg.get("disks", []):
        raw[item["name"]] = check_disk(item["path"], float(item.get("max_pct", 85.0)))
    if "memory" in cfg:
        mem_cfg = cfg["memory"]
        raw[mem_cfg.get("name", "local:memory")] = check_mem(float(mem_cfg.get("min_avail_gb", 4.0)))
    for item in cfg.get("user_services", []):
        raw[item["name"]] = check_user_service(item["unit"])
    for item in cfg.get("docker", []):
        raw[item["name"]] = check_docker_running(item["container"])
    for item in cfg.get("http", []):
        codes = tuple(int(c) for c in item.get("expected", [200, 301, 302]))
        timeout = float(item.get("timeout", 15.0))
        retries = int(item.get("retries", 3))
        retry_delay = float(item.get("retry_delay", 3.0))
        raw[item["name"]] = check_http(
            item["url"],
            expected=codes,
            timeout=timeout,
            retries=retries,
            retry_delay=retry_delay,
        )
    for item in cfg.get("ssh_commands", []):
        raw[item["name"]] = check_ssh_command(
            item["host"], item["command"], str(item.get("require_substring", ""))
        )
    if not raw:
        raw["local:root_disk"] = check_disk("/", 90.0)
        raw["local:memory"] = check_mem(0.5)
    return {name: {"ok": ok, "detail": detail} for name, (ok, detail) in raw.items()}


def evaluate_transitions(
    prev: dict[str, dict[str, Any]],
    curr: dict[str, dict[str, Any]],
    fail_threshold: int = 1,
    check_thresholds: dict[str, int] | None = None,
) -> tuple[list[str], list[str]]:
    """Return (new_failures, recovered) lines for debounced state transitions.

    Enriches each entry in `curr` with `fail_streak` and `alerted` for persistence.
    Defaults to `fail_threshold=1` for backward compatibility with direct callers.
    """
    new_failures: list[str] = []
    recovered: list[str] = []
    default_threshold = max(1, int(fail_threshold))
    for key, cur_val in curr.items():
        prev_entry = prev.get(key) if isinstance(prev.get(key), dict) else {}
        was_ok = bool(prev_entry.get("ok", True))
        prev_streak = int(prev_entry.get("fail_streak", 0 if was_ok else 1))
        was_alerted = bool(prev_entry.get("alerted", not was_ok))
        threshold = max(1, int((check_thresholds or {}).get(key, default_threshold)))
        now_ok = bool(cur_val["ok"])

        if not now_ok:
            streak = prev_streak + 1
            if not was_alerted and streak >= threshold:
                new_failures.append(f"[FAIL] {key}: {cur_val['detail']}")
                alerted = True
            else:
                alerted = was_alerted
            cur_val["fail_streak"] = streak
            cur_val["alerted"] = alerted
        else:
            if was_alerted:
                recovered.append(f"[OK] {key}: {cur_val['detail']}")
            cur_val["fail_streak"] = 0
            cur_val["alerted"] = False
    return new_failures, recovered


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def audit_once(
    state_dir: Path,
    cfg: dict[str, Any] | None = None,
    notify_cmd: str = "",
    dry_run: bool = False,
    fail_threshold: int | None = None,
) -> dict[str, Any]:
    effective_cfg = cfg or {}
    state_file = state_dir / "state.json"
    events_file = state_dir / "events.jsonl"
    prev = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    curr = run_checks_from_config(effective_cfg)
    effective_threshold = (
        max(1, int(fail_threshold))
        if fail_threshold is not None
        else max(1, int(effective_cfg.get("fail_threshold", 2)))
    )
    check_thresholds = extract_check_thresholds(effective_cfg)
    new_failures, recovered = evaluate_transitions(
        prev,
        curr,
        fail_threshold=effective_threshold,
        check_thresholds=check_thresholds,
    )
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    message = ""
    if new_failures or recovered:
        parts = [f"[{ts}] Infrastructure alert"]
        parts.extend(new_failures)
        parts.extend(recovered)
        message = "\n".join(parts)

    if not dry_run:
        state_dir.mkdir(parents=True, exist_ok=True)
        if new_failures or recovered:
            with events_file.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"ts": ts, "failures": new_failures, "recovered": recovered}) + "\n")
            if notify_cmd:
                subprocess.run(shlex.split(notify_cmd), input=message, text=True, timeout=25, check=False)
        _write_json_atomic(state_file, {"updated_at": ts, **curr})

    return {
        "ts": ts,
        "checks": curr,
        "new_failures": new_failures,
        "recovered": recovered,
        "message": message,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Stateful multi-node audit with transition-only alerts.")
    parser.add_argument("--state-dir", type=Path, default=Path("./fleet-ops"))
    parser.add_argument("--config", type=Path, default=None, help="JSON config describing checks")
    parser.add_argument("--notify-cmd", default=os.environ.get("FLEET_NOTIFY_CMD", ""))
    parser.add_argument(
        "--fail-threshold",
        type=int,
        default=None,
        help="Consecutive failures required before alerting (default: config fail_threshold or 2)",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8")) if args.config else {}
    result = audit_once(
        args.state_dir,
        cfg=cfg,
        notify_cmd=args.notify_cmd,
        dry_run=args.dry_run,
        fail_threshold=args.fail_threshold,
    )
    ok_count = sum(1 for item in result["checks"].values() if item["ok"])
    print(f"[{result['ts']}] Fleet audit: {ok_count}/{len(result['checks'])} OK")
    if result["message"]:
        print(result["message"])


if __name__ == "__main__":
    main()
