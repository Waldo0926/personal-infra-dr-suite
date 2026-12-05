#!/usr/bin/env python3
"""Verify integrity of pulled .sql.gz archives (gzip CRC) and .sqlite files (PRAGMA integrity_check)."""
from __future__ import annotations

import argparse
import gzip
import sqlite3
import sys
from pathlib import Path


def verify_gzip_file(path: Path) -> tuple[bool, str]:
    try:
        with gzip.open(path, "rb") as fh:
            total = 0
            while True:
                chunk = fh.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
        if total == 0:
            return False, "empty decompressed stream"
        return True, f"ok ({total} bytes decompressed)"
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def verify_sqlite_file(path: Path) -> tuple[bool, str]:
    conn = None
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        rows = conn.execute("PRAGMA integrity_check;").fetchall()
        if rows == [("ok",)]:
            return True, "ok"
        return False, "; ".join(str(r[0]) for r in rows)
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)
    finally:
        if conn is not None:
            conn.close()


def verify_directory(root: Path) -> tuple[int, int, list[tuple[Path, bool, str]]]:
    results: list[tuple[Path, bool, str]] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if path.name.endswith(".sql.gz"):
            ok, msg = verify_gzip_file(path)
            results.append((path, ok, msg))
        elif path.name.endswith(".sqlite") or path.name.endswith(".db"):
            ok, msg = verify_sqlite_file(path)
            results.append((path, ok, msg))
    passed = sum(1 for _, ok, _ in results if ok)
    failed = sum(1 for _, ok, _ in results if not ok)
    return passed, failed, results


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify integrity of PostgreSQL .sql.gz and SQLite backups.")
    parser.add_argument("--dir", required=True, type=Path, help="Root backup directory to inspect")
    args = parser.parse_args()

    passed, failed, results = verify_directory(args.dir)
    for path, ok, msg in results:
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {path}: {msg}")
    print(f"\nSummary: {passed} passed, {failed} failed")
    return 0 if failed == 0 and passed > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
