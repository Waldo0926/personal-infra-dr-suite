import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestBackupShellScripts(unittest.TestCase):
    def test_shell_scripts_pass_bash_syntax_check(self) -> None:
        for rel in ("scripts/backup_pull.sh", "scripts/restore_drill_postgres.sh"):
            script = ROOT / rel
            proc = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, msg=f"{rel} syntax error: {proc.stderr}")

    def test_prune_old_files_keeps_exact_newest_copies_and_handles_empty_dir(self) -> None:
        script_text = (ROOT / "scripts" / "backup_pull.sh").read_text(encoding="utf-8")
        start = script_text.index("prune_old_files() {")
        end = script_text.index("\n}\n", start) + 3
        fn_def = script_text[start:end]

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            # Create 5 files with deterministic ascending mtimes (f5 is newest)
            for idx in range(1, 6):
                p = d / f"dump-{idx}.sql.gz"
                p.write_text(f"payload-{idx}", encoding="utf-8")
                mtime = 1700000000 + idx * 60
                os.utime(p, (mtime, mtime))

            cmd = f"set -euo pipefail\n{fn_def}\nprune_old_files {td!r} '*.sql.gz' 2\nprune_old_files {td!r} '*.missing' 2\n"
            proc = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)

            remaining = sorted(p.name for p in d.glob("*.sql.gz"))
            self.assertEqual(remaining, ["dump-4.sql.gz", "dump-5.sql.gz"])

    def test_prune_old_files_excludes_live_sqlite_snapshot(self) -> None:
        script_text = (ROOT / "scripts" / "backup_pull.sh").read_text(encoding="utf-8")
        start = script_text.index("prune_old_files() {")
        end = script_text.index("\n}\n", start) + 3
        fn_def = script_text[start:end]

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            names = ["kb-20261220.sqlite", "other-20261221.sqlite", "kb-20261222.sqlite", "kb-live.sqlite"]
            for idx, name in enumerate(names, 1):
                p = d / name
                p.write_text(f"db-{idx}", encoding="utf-8")
                mtime = 1700000000 + idx * 60
                os.utime(p, (mtime, mtime))

            cmd = f"set -euo pipefail\n{fn_def}\nprune_old_files {td!r} '*.sqlite' 2 'kb-live.sqlite'\n"
            proc = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)

            remaining = sorted(p.name for p in d.glob("*.sqlite"))
            self.assertEqual(remaining, ["kb-20261222.sqlite", "kb-live.sqlite", "other-20261221.sqlite"])

    def test_restore_drill_requires_dump_argument_and_checks_file_exists(self) -> None:
        script = ROOT / "scripts" / "restore_drill_postgres.sh"
        proc_no_args = subprocess.run(["bash", str(script)], capture_output=True, text=True)
        self.assertEqual(proc_no_args.returncode, 2)

        proc_missing = subprocess.run(
            ["bash", str(script), "/nonexistent/path/missing.sql.gz"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc_missing.returncode, 1)


if __name__ == "__main__":
    unittest.main()
