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


def check_http(url: str, expected: tuple[int, ...] = (200, 301, 302), timeout: float = 12.0) -> tuple[bool, str]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "personal-infra-dr-suite/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status in expected, f"HTTP {resp.status}"
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)[:100]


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
        raw[item["name"]] = check_http(item["url"], expected=codes)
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
) -> tuple[list[str], list[str]]:
    """Return (new_failures, recovered) lines for state transitions only."""
    new_failures: list[str] = []
    recovered: list[str] = []
    for key, cur_val in curr.items():
        was_ok = prev.get(key, {}).get("ok", True)
        now_ok = bool(cur_val["ok"])
        if was_ok and not now_ok:
            new_failures.append(f"[FAIL] {key}: {cur_val['detail']}")
        elif not was_ok and now_ok:
            recovered.append(f"[OK] {key}: {cur_val['detail']}")
    return new_failures, recovered


def audit_once(
    state_dir: Path,
    cfg: dict[str, Any] | None = None,
    notify_cmd: str = "",
    dry_run: bool = False,
) -> dict[str, Any]:
    state_dir.mkdir(parents=True, exist_ok=True)
    state_file = state_dir / "state.json"
    events_file = state_dir / "events.jsonl"
    prev = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    curr = run_checks_from_config(cfg or {})
    new_failures, recovered = evaluate_transitions(prev, curr)
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    message = ""
    if new_failures or recovered:
        parts = [f"[{ts}] Infrastructure alert"]
        parts.extend(new_failures)
        parts.extend(recovered)
        message = "\n".join(parts)
        with events_file.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"ts": ts, "failures": new_failures, "recovered": recovered}) + "\n")
        if notify_cmd and not dry_run:
            subprocess.run(shlex.split(notify_cmd), input=message, text=True, timeout=25, check=False)

    state_file.write_text(json.dumps({"updated_at": ts, **curr}, ensure_ascii=False, indent=2), encoding="utf-8")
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
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8")) if args.config else {}
    result = audit_once(args.state_dir, cfg=cfg, notify_cmd=args.notify_cmd, dry_run=args.dry_run)
    ok_count = sum(1 for item in result["checks"].values() if item["ok"])
    print(f"[{result['ts']}] Fleet audit: {ok_count}/{len(result['checks'])} OK")
    if result["message"]:
        print(result["message"])


if __name__ == "__main__":
    main()
