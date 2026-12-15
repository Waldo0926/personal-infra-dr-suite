# Changelog

## 2026-12-16

- Added declarative Uptime Kuma importer CLI (`scripts/kuma_import.py`) supporting schema/URL validation, Kuma JSON backup export, and idempotent SQLite reconciliation (`--dry-run`, `--prune`).
- Added encrypted 3rd-copy off-site archive export script (`scripts/export_encrypted_offsite.sh`) supporting `age` and `restic` backends with `--dry-run`, `.sha256` checksums, and optional `rclone`/`aws` upload.
- Added unit and shell tests (`tests/test_kuma_and_encrypted_export.py`) and updated CI checks, `TODO*.md`, `README*.md`, and `docs/BACKUP_AND_RECOVERY*.md`.
- 新增Uptime Kuma声明式监控校验与SQLite幂等导入工具（`scripts/kuma_import.py`）、`age`/`restic`加密第3副本异地归档脚本（`scripts/export_encrypted_offsite.sh`）及对应测试（`tests/test_kuma_and_encrypted_export.py`），同步更新CI检查与中英文文档。
