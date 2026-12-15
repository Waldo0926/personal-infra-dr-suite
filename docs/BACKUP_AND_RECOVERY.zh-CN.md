# 备份与恢复演练手册

## 1. 恢复目标（RPO / RTO）

| 数据集 | 备份频率 | 保留策略 | 目标 RPO | 目标 RTO |
|---|---|---|---|---|
| PostgreSQL（`*.sql.gz`） | 每日 05:00 | 滚动保留 14 份 | ≤ 24 小时 | ≤ 15 分钟 |
| SQLite WAL（`kb*.sqlite`） | 每日 05:00（在线快照 API） | 滚动保留 14 份 + 最新快照 | ≤ 24 小时 | ≤ 5 分钟 |
| GitHub 全部仓库 | 每日/每周镜像 | 完整裸仓库提交历史 | ≤ 24 小时 | ≤ 5 分钟 |

## 2. 自动化完整性巡检

每次备份拉取结束后自动执行：
```bash
python3 scripts/verify_backup_integrity.py --dir /opt/personal-dr/backups
```
一旦出现压缩包截断或 SQLite 页损坏，脚本立即返回非零状态码并触发告警。

## 3. 恢复演练命令

### 恢复 PostgreSQL
```bash
gunzip -c /opt/personal-dr/backups/postgres/app-YYYYMMDD.sql.gz | psql "$TARGET_DATABASE_URL"
```

### 恢复 SQLite
```bash
sqlite3 /opt/personal-dr/backups/sqlite/kb-live.sqlite "PRAGMA integrity_check;"
cp /opt/personal-dr/backups/sqlite/kb-live.sqlite /opt/app/data/kb.sqlite
```

## 4. 加密第 3 副本（云端对象存储）

本地校验通过后，可通过 `age` 或 `restic` 推送加密异地第 3 副本：

```bash
ENCRYPT_BACKEND=age AGE_RECIPIENTS_FILE=/etc/personal-dr/age-recipients.txt CLOUD_TARGET=remote:personal-dr \
  bash scripts/export_encrypted_offsite.sh
```
