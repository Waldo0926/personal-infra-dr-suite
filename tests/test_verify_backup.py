import gzip
import io
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts.verify_backup_integrity import main, verify_directory, verify_gzip_file


class TestVerifyBackupIntegrity(unittest.TestCase):
    def test_valid_backups_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with gzip.open(root / "app-20261205.sql.gz", "wb") as fh:
                fh.write(b"-- PostgreSQL dump\nSELECT 1;\n")
            conn = sqlite3.connect(str(root / "kb-live.sqlite"))
            conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)")
            conn.execute("INSERT INTO items VALUES (1, 'ok')")
            conn.commit()
            conn.close()

            passed, failed, _ = verify_directory(root)
            self.assertEqual(passed, 2)
            self.assertEqual(failed, 0)

    def test_corrupted_archives_are_caught(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "broken.sql.gz").write_bytes(b"not-a-valid-gzip-stream")
            (root / "broken.sqlite").write_bytes(b"corrupted-header-bytes")

            passed, failed, _ = verify_directory(root)
            self.assertEqual(passed, 0)
            self.assertEqual(failed, 2)

    def test_empty_gzip_stream_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            empty_gz = Path(td) / "empty.sql.gz"
            with gzip.open(empty_gz, "wb") as fh:
                fh.write(b"")
            ok, msg = verify_gzip_file(empty_gz)
            self.assertFalse(ok)
            self.assertIn("empty", msg)

    def test_nested_directories_db_extension_and_ignored_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            nested = root / "sqlite" / "2026"
            nested.mkdir(parents=True)
            conn = sqlite3.connect(str(nested / "service.db"))
            conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
            conn.commit()
            conn.close()
            (root / "notes.txt").write_text("ignored", encoding="utf-8")

            passed, failed, results = verify_directory(root)
            self.assertEqual((passed, failed), (1, 0))
            self.assertEqual(len(results), 1)
            self.assertTrue(results[0][0].name.endswith(".db"))

    def test_main_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            buf = io.StringIO()
            with patch.object(sys, "argv", ["verify_backup_integrity.py", "--dir", str(root)]), redirect_stdout(buf):
                # Empty directory must fail so missing mounts are never treated as green
                self.assertEqual(main(), 1)

            with gzip.open(root / "ok.sql.gz", "wb") as fh:
                fh.write(b"SELECT 1;\n")
            buf = io.StringIO()
            with patch.object(sys, "argv", ["verify_backup_integrity.py", "--dir", str(root)]), redirect_stdout(buf):
                self.assertEqual(main(), 0)
                self.assertIn("[PASS]", buf.getvalue())

            (root / "bad.sql.gz").write_bytes(b"bad")
            buf = io.StringIO()
            with patch.object(sys, "argv", ["verify_backup_integrity.py", "--dir", str(root)]), redirect_stdout(buf):
                self.assertEqual(main(), 1)
                self.assertIn("[FAIL]", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
