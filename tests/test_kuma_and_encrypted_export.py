"""Unit and shell tests for Uptime Kuma IaC importer and encrypted off-site archive export."""
from __future__ import annotations

import json
import os
import sqlite3
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.kuma_import import (
    KumaConfigError,
    build_kuma_backup_payload,
    load_monitor_specs,
    reconcile_sqlite_monitors,
)

ROOT = Path(__file__).resolve().parents[1]


class TestKumaImporter(unittest.TestCase):
    def test_validates_example_monitors_and_rejects_bad_url(self) -> None:
        specs = load_monitor_specs(ROOT / "deploy" / "kuma" / "monitors.example.json")
        self.assertGreaterEqual(len(specs), 3)
        payload = build_kuma_backup_payload(specs)
        self.assertEqual(len(payload["monitorList"]), len(specs))

        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad.json"
            bad.write_text(
                json.dumps({"monitors": [{"name": "Bad", "type": "http", "url": "ftp://example.invalid", "interval_seconds": 60}]}),
                encoding="utf-8",
            )
            with self.assertRaises(KumaConfigError):
                load_monitor_specs(bad)

    def test_reconcile_sqlite_create_update_unchanged_prune_and_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "kuma.db"
            cfg = ROOT / "deploy" / "kuma" / "monitors.example.json"
            specs = load_monitor_specs(cfg)

            dry = reconcile_sqlite_monitors(db, specs, dry_run=True)
            self.assertEqual(len(dry["created"]), len(specs))
            self.assertFalse(db.exists())

            first = reconcile_sqlite_monitors(db, specs)
            self.assertEqual(len(first["created"]), len(specs))
            self.assertEqual(first["updated"], [])

            second = reconcile_sqlite_monitors(db, specs)
            self.assertEqual(second["created"], [])
            self.assertEqual(len(second["unchanged"]), len(specs))

            con = sqlite3.connect(db)
            con.execute(
                "INSERT INTO monitor (name, active, interval, url, type, accepted_statuscodes_json) "
                "VALUES ('Stale Check', 1, 60, 'https://stale.example.invalid/', 'http', '[\"200\"]')"
            )
            con.execute("UPDATE monitor SET interval = 300 WHERE name = ?", (specs[0].name,))
            con.commit()
            con.close()

            third = reconcile_sqlite_monitors(db, specs, prune=True)
            self.assertEqual(third["updated"], [specs[0].name])
            self.assertEqual(third["pruned"], ["Stale Check"])


class TestEncryptedOffsiteExport(unittest.TestCase):
    def test_dry_run_age_and_restic_and_missing_secret_fail(self) -> None:
        script = ROOT / "scripts" / "export_encrypted_offsite.sh"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            backups = root / "backups"
            backups.mkdir()
            (backups / "db.sql.gz").write_bytes(b"fake")
            pw_file = root / "restic-pass"
            pw_file.write_text("secret-pass\n", encoding="utf-8")

            env_age = os.environ.copy()
            env_age.update(
                {
                    "BACKUP_ROOT": str(backups),
                    "ENCRYPT_BACKEND": "age",
                    "STAGING_DIR": str(root / "out"),
                    "AGE_RECIPIENT": "age1exampleplaceholderrecipient",
                    "CLOUD_TARGET": "remote:personal-dr",
                }
            )
            res_age = subprocess.run(
                ["bash", str(script), "--dry-run"],
                env=env_age,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_age.returncode, 0, msg=res_age.stderr)
            self.assertIn("[dry-run] upload (rclone)", res_age.stdout)

            env_missing = os.environ.copy()
            env_missing.update({"BACKUP_ROOT": str(backups), "ENCRYPT_BACKEND": "age", "AGE_RECIPIENT": "", "AGE_RECIPIENTS_FILE": ""})
            res_missing = subprocess.run(
                ["bash", str(script), "--dry-run"],
                env=env_missing,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(res_missing.returncode, 0)

            env_restic = os.environ.copy()
            env_restic.update(
                {
                    "BACKUP_ROOT": str(backups),
                    "ENCRYPT_BACKEND": "restic",
                    "RESTIC_REPOSITORY": "s3:https://s3.example.invalid/personal-dr",
                    "RESTIC_PASSWORD_FILE": str(pw_file),
                }
            )
            res_restic = subprocess.run(
                ["bash", str(script), "--dry-run"],
                env=env_restic,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_restic.returncode, 0, msg=res_restic.stderr)
            self.assertIn("restic check --read-data-subset=5%", res_restic.stdout)

    def test_stubbed_age_and_rclone_execution_cleans_temp_tar(self) -> None:
        script = ROOT / "scripts" / "export_encrypted_offsite.sh"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            backups = root / "backups"
            backups.mkdir()
            (backups / "app.sql.gz").write_bytes(b"gzdata")
            out_dir = root / "out"
            fake_bin = root / "bin"
            fake_bin.mkdir()

            age_bin = fake_bin / "age"
            age_bin.write_text("#!/usr/bin/env bash\ncp \"$5\" \"$4\"\n", encoding="utf-8")
            age_bin.chmod(age_bin.stat().st_mode | stat.S_IXUSR)

            rclone_bin = fake_bin / "rclone"
            rclone_log = root / "rclone.log"
            rclone_bin.write_text(f"#!/usr/bin/env bash\necho \"$@\" >> \"{rclone_log}\"\n", encoding="utf-8")
            rclone_bin.chmod(rclone_bin.stat().st_mode | stat.S_IXUSR)

            env = os.environ.copy()
            env["PATH"] = f"{fake_bin}:{env.get('PATH', '')}"
            env.update(
                {
                    "BACKUP_ROOT": str(backups),
                    "ENCRYPT_BACKEND": "age",
                    "STAGING_DIR": str(out_dir),
                    "AGE_RECIPIENT": "age1stubrecipient",
                    "CLOUD_TARGET": "remote:personal-dr",
                }
            )
            res = subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True, check=False)
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            archives = list(out_dir.glob("*.tar.gz.age"))
            sums = list(out_dir.glob("*.tar.gz.age.sha256"))
            self.assertEqual(len(archives), 1)
            self.assertEqual(len(sums), 1)
            self.assertEqual(list(out_dir.glob(".staging-*")), [])
            self.assertTrue(rclone_log.exists())


if __name__ == "__main__":
    unittest.main()
