import gzip
import sqlite3
import tempfile
import unittest
from pathlib import Path

from scripts.verify_backup_integrity import verify_directory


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


if __name__ == "__main__":
    unittest.main()
