#!/usr/bin/env python3
"""Declarative Uptime Kuma monitor validator, backup exporter, and idempotent SQLite importer."""
from __future__ import annotations

import argparse
import json
import sqlite3
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class KumaConfigError(ValueError):
    """Raised when the declarative monitors config or database schema is invalid."""


DEFAULT_MONITOR_DDL = """
CREATE TABLE IF NOT EXISTS monitor (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    active INTEGER NOT NULL DEFAULT 1,
    interval INTEGER NOT NULL DEFAULT 60,
    url TEXT,
    type TEXT NOT NULL DEFAULT 'http',
    accepted_statuscodes_json TEXT NOT NULL DEFAULT '["200-299"]'
)
"""


@dataclass(frozen=True)
class MonitorSpec:
    name: str
    monitor_type: str
    url: str
    interval_seconds: int
    accepted_statuscodes: tuple[str, ...]
    active: bool = True

    @property
    def accepted_json(self) -> str:
        return json.dumps(list(self.accepted_statuscodes))


def _parse_status_codes(raw: Any) -> tuple[str, ...]:
    if raw is None:
        return ("200-299",)
    if isinstance(raw, list):
        items = [str(x).strip() for x in raw if str(x).strip()]
    else:
        items = [part.strip() for part in str(raw).split(",") if part.strip()]
    if not items:
        raise KumaConfigError("expected_status must not be empty")
    return tuple(items)


def load_monitor_specs(config_path: Path) -> list[MonitorSpec]:
    """Load and validate monitor definitions from a declarative JSON file."""
    if not config_path.is_file():
        raise KumaConfigError(f"Monitors config not found: {config_path}")
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise KumaConfigError(f"Failed to read monitors config {config_path}: {exc}") from exc

    entries = raw.get("monitors") if isinstance(raw, dict) else None
    if not isinstance(entries, list) or not entries:
        raise KumaConfigError("Config must contain a non-empty 'monitors' list")

    seen_names: set[str] = set()
    specs: list[MonitorSpec] = []
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise KumaConfigError(f"Monitor entry #{idx} must be a JSON object")
        name = str(entry.get("name") or "").strip()
        if not name:
            raise KumaConfigError(f"Monitor entry #{idx} is missing 'name'")
        if name in seen_names:
            raise KumaConfigError(f"Duplicate monitor name: {name!r}")
        seen_names.add(name)

        monitor_type = str(entry.get("type") or "http").strip().lower()
        if monitor_type not in {"http", "keyword", "port", "ping"}:
            raise KumaConfigError(f"Unsupported monitor type {monitor_type!r} for {name!r}")

        url = str(entry.get("url") or "").strip()
        if monitor_type in {"http", "keyword"}:
            parsed = urllib.parse.urlsplit(url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise KumaConfigError(f"Monitor {name!r} requires a valid http(s) URL, got {url!r}")
        elif not url:
            raise KumaConfigError(f"Monitor {name!r} requires a non-empty target/url")

        raw_interval = entry.get("interval_seconds", 60)
        if isinstance(raw_interval, bool) or not isinstance(raw_interval, int) or raw_interval < 20:
            raise KumaConfigError(f"Monitor {name!r} interval_seconds must be an integer >= 20")

        accepted = _parse_status_codes(entry.get("expected_status", "200-299"))
        active = bool(entry.get("active", True))
        specs.append(
            MonitorSpec(
                name=name,
                monitor_type=monitor_type,
                url=url,
                interval_seconds=raw_interval,
                accepted_statuscodes=accepted,
                active=active,
            )
        )
    return specs


def build_kuma_backup_payload(specs: list[MonitorSpec]) -> dict[str, Any]:
    """Render an Uptime Kuma JSON backup structure ready for Web UI or API import."""
    monitor_list = [
        {
            "name": spec.name,
            "type": spec.monitor_type,
            "url": spec.url,
            "interval": spec.interval_seconds,
            "active": spec.active,
            "accepted_statuscodes": list(spec.accepted_statuscodes),
        }
        for spec in specs
    ]
    return {
        "version": "1.23.0",
        "notificationList": [],
        "monitorList": monitor_list,
    }


def reconcile_sqlite_monitors(
    db_path: Path,
    specs: list[MonitorSpec],
    *,
    prune: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Idempotently reconcile declarative monitors into an Uptime Kuma SQLite database."""
    if dry_run and not db_path.exists():
        return {
            "dry_run": True,
            "db_path": str(db_path),
            "created": [s.name for s in specs],
            "updated": [],
            "unchanged": [],
            "pruned": [],
        }

    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    try:
        has_table = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='monitor'"
        ).fetchone()
        if not has_table:
            if dry_run:
                return {
                    "dry_run": True,
                    "db_path": str(db_path),
                    "created": [s.name for s in specs],
                    "updated": [],
                    "unchanged": [],
                    "pruned": [],
                }
            con.execute(DEFAULT_MONITOR_DDL)

        columns = {row["name"] for row in con.execute("PRAGMA table_info(monitor)").fetchall()}
        for required in ("id", "name", "type", "url", "interval"):
            if required not in columns:
                raise KumaConfigError(f"SQLite 'monitor' table missing required column {required!r}")

        has_status_json = "accepted_statuscodes_json" in columns
        has_active = "active" in columns

        select_cols = ["id", "name", "type", "url", "interval"]
        if has_status_json:
            select_cols.append("accepted_statuscodes_json")
        if has_active:
            select_cols.append("active")

        existing_rows = con.execute(f"SELECT {', '.join(select_cols)} FROM monitor").fetchall()
        by_name: dict[str, sqlite3.Row] = {str(r["name"]): r for r in existing_rows}
        desired_names = {spec.name for spec in specs}

        created: list[str] = []
        updated: list[str] = []
        unchanged: list[str] = []
        pruned: list[str] = []

        for spec in specs:
            row = by_name.get(spec.name)
            if row is None:
                created.append(spec.name)
                if not dry_run:
                    insert_cols = ["name", "type", "url", "interval"]
                    vals: list[Any] = [spec.name, spec.monitor_type, spec.url, spec.interval_seconds]
                    if has_status_json:
                        insert_cols.append("accepted_statuscodes_json")
                        vals.append(spec.accepted_json)
                    if has_active:
                        insert_cols.append("active")
                        vals.append(1 if spec.active else 0)
                    placeholders = ", ".join("?" for _ in insert_cols)
                    con.execute(
                        f"INSERT INTO monitor ({', '.join(insert_cols)}) VALUES ({placeholders})",
                        vals,
                    )
                continue

            changed = (
                str(row["type"] or "") != spec.monitor_type
                or str(row["url"] or "") != spec.url
                or int(row["interval"] or 0) != spec.interval_seconds
                or (has_status_json and str(row["accepted_statuscodes_json"] or "") != spec.accepted_json)
                or (has_active and bool(row["active"]) != spec.active)
            )
            if changed:
                updated.append(spec.name)
                if not dry_run:
                    sets = ["type = ?", "url = ?", "interval = ?"]
                    uvals: list[Any] = [spec.monitor_type, spec.url, spec.interval_seconds]
                    if has_status_json:
                        sets.append("accepted_statuscodes_json = ?")
                        uvals.append(spec.accepted_json)
                    if has_active:
                        sets.append("active = ?")
                        uvals.append(1 if spec.active else 0)
                    uvals.append(row["id"])
                    con.execute(f"UPDATE monitor SET {', '.join(sets)} WHERE id = ?", uvals)
            else:
                unchanged.append(spec.name)

        if prune:
            for existing_name, row in sorted(by_name.items()):
                if existing_name not in desired_names:
                    pruned.append(existing_name)
                    if not dry_run:
                        con.execute("DELETE FROM monitor WHERE id = ?", (row["id"],))

        if dry_run:
            con.rollback()
        else:
            con.commit()

        return {
            "dry_run": dry_run,
            "db_path": str(db_path),
            "created": created,
            "updated": updated,
            "unchanged": unchanged,
            "pruned": pruned,
        }
    finally:
        con.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate declarative Uptime Kuma monitors and sync SQLite or backup JSON."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("deploy/kuma/monitors.example.json"),
        help="Path to declarative monitors JSON file",
    )
    parser.add_argument("--sqlite-db", type=Path, default=None, help="Target Uptime Kuma kuma.db path")
    parser.add_argument("--export-backup", type=Path, default=None, help="Optional Kuma JSON backup export path")
    parser.add_argument("--prune", action="store_true", help="Delete monitors absent from config")
    parser.add_argument("--dry-run", action="store_true", help="Report planned changes without modifying SQLite")
    parser.add_argument("--format", choices=("json", "text"), default="json")
    args = parser.parse_args()

    try:
        specs = load_monitor_specs(args.config)
        result: dict[str, Any] = {
            "config": str(args.config),
            "monitor_count": len(specs),
        }
        if args.export_backup is not None:
            payload = build_kuma_backup_payload(specs)
            args.export_backup.parent.mkdir(parents=True, exist_ok=True)
            args.export_backup.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            result["exported_backup"] = str(args.export_backup)
        if args.sqlite_db is not None:
            result["reconcile"] = reconcile_sqlite_monitors(
                args.sqlite_db,
                specs,
                prune=args.prune,
                dry_run=args.dry_run,
            )
    except (KumaConfigError, sqlite3.Error) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        raise SystemExit(1) from exc

    if args.format == "text":
        print(f"Validated {len(specs)} monitor(s) from {args.config}")
        if "exported_backup" in result:
            print(f"Exported Kuma JSON backup to {result['exported_backup']}")
        if "reconcile" in result:
            rec = result["reconcile"]
            print(
                f"SQLite reconcile ({'dry-run' if rec['dry_run'] else 'applied'}): "
                f"created={len(rec['created'])}, updated={len(rec['updated'])}, "
                f"unchanged={len(rec['unchanged'])}, pruned={len(rec['pruned'])}"
            )
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
