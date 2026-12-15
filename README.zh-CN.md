# personal-infra-dr-suite

[![CI](https://github.com/Waldo0926/personal-infra-dr-suite/actions/workflows/ci.yml/badge.svg)](https://github.com/Waldo0926/personal-infra-dr-suite/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-0ea5e9)

[English](README.md) · **简体中文**

一套用于把个人云VPS上的数据库备份拉回本地Linux工作站、做文件完整性校验与恢复演练、定时镜像GitHub仓库的脱敏运维脚本和纯回环Docker Compose模板集。

> **脱敏说明**：仓库中所有主机名、IP（`198.51.100.10`）、路径与样例域名（`example.com`）均为占位符。

## 背景

以前PostgreSQL备份和问答机器人的SQLite库都只存在同一台云VPS磁盘里，一旦VPS磁盘出问题就会一起丢。这里整理了我实际用来做异地拉取、校验、恢复演练和GitHub冷备的脚本，以及仅监听`127.0.0.1`的Uptime Kuma和Immich配置模板。

## 仓库内容

1. **拉取式异地备份脚本（`scripts/backup_pull.sh`）**：
   - 由本地工作站主动连VPS拉取（VPS端不存连回工作站的凭据），用`rsync --partial`同步最新的`*.sql.gz`数据库备份，并对WAL模式SQLite调用`sqlite3.Connection.backup()`生成在线快照后再拷贝，避免拷出写到一半的残缺库。
   - 默认每类保留最近14份。
2. **备份文件完整性校验脚本（`scripts/verify_backup_integrity.py`）**：
   - 对每个`.sql.gz`做完整gzip解压校验CRC并拒绝空文件，对每个`.sqlite`/`.db`执行`PRAGMA integrity_check`；只要有文件失败或备份目录为空即返回非零退出码。
3. **临时Docker PostgreSQL恢复演练脚本（`scripts/restore_drill_postgres.sh`）**：
   - 临时起一个`postgres:17-alpine`容器，用`ON_ERROR_STOP=1`导入指定`.sql.gz`备份，统计恢复后的表数量与耗时，退出时自动删除容器。
4. **GitHub仓库裸镜像脚本（`scripts/mirror_github_repos.py`）**：
   - 通过GitHub API分页拉取账号下仓库列表并执行`git clone --mirror`/`git remote update --prune`。配置`GITHUB_TOKEN`时通过临时`GIT_ASKPASS`脚本传令牌，避免令牌写入URL、`.git/config`或命令行参数。
5. **有状态基础设施巡检脚本（`scripts/fleet_audit.py`）**：
   - 支持本地磁盘、内存、HTTP探活（`example.com`）、Docker容器状态、cron安全的用户级systemd单元（自动注入`XDG_RUNTIME_DIR`与`DBUS_SESSION_BUS_ADDRESS`）及可选SSH远端巡检（`198.51.100.10`），仅在状态变化（`OK -> FAIL`或`FAIL -> OK`）时触发通知并持久化`state.json`与`events.jsonl`。
6. **声明式Uptime Kuma监控同步脚本（`scripts/kuma_import.py`）**：
   - 校验`deploy/kuma/monitors.example.json`，支持导出Kuma兼容JSON备份（`--export-backup`），并以幂等方式向Uptime Kuma SQLite `monitor`表同步新增、更新或清理规则（`--sqlite-db`、`--dry-run`、`--prune`）。
7. **加密异地第3副本导出脚本（`scripts/export_encrypted_offsite.sh`）**：
   - 支持`age`（生成`.tar.gz.age`归档与`.sha256`清单）和`restic`（读取`RESTIC_PASSWORD_FILE`执行快照、清理与5%读校验）两种后端，可选经`rclone`或`aws s3`推送至云端对象存储，提供`--dry-run`安全预览。
8. **纯回环Compose模板（`deploy/`）**：
   - `deploy/kuma/docker-compose.yml`与`deploy/kuma/monitors.example.json`：SQLite版Uptime Kuma，仅监听`127.0.0.1:3011`。
   - `deploy/immich/docker-compose.yml`：独立Immich相册模板，仅监听`127.0.0.1:2283`。

实际跑通时，首次全量拉取校验过一份113MB的PostgreSQL压缩备份（解压约608MB）和3份SQLite快照，并将37个公开GitHub仓库裸镜像为84MB本地归档。

## 快速开始

```bash
# 1. 运行Python与Shell单元测试
python3 -m unittest discover -s tests -v

# 2. 校验本地备份目录完整性
python3 scripts/verify_backup_integrity.py --dir ./backups

# 3. 用临时Docker容器演练导入PostgreSQL备份
bash scripts/restore_drill_postgres.sh ./backups/postgres/latest.sql.gz

# 4. 演练列出GitHub仓库镜像清单
python3 scripts/mirror_github_repos.py --user Waldo0926 --dest ./git-mirrors --dry-run

# 5. 演练有状态节点巡检
python3 scripts/fleet_audit.py --state-dir ./fleet-ops --dry-run

# 6. 校验并导出声明式Uptime Kuma监控清单
python3 scripts/kuma_import.py --config deploy/kuma/monitors.example.json --export-backup ./kuma-backup.json --format text

# 7. 演练加密第3副本异地归档
ENCRYPT_BACKEND=age AGE_RECIPIENT=age1exampleplaceholder BACKUP_ROOT=./backups bash scripts/export_encrypted_offsite.sh --dry-run
```

## 文档索引

| 文档 | 英文 | 中文 |
| --- | --- | --- |
| 概览 | [README.md](README.md) | [README.zh-CN.md](README.zh-CN.md) |
| 范围与边界 | [docs/PROJECT_SCOPE.md](docs/PROJECT_SCOPE.md) | [docs/PROJECT_SCOPE.zh-CN.md](docs/PROJECT_SCOPE.zh-CN.md) |
| 系统架构 | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | [docs/ARCHITECTURE.zh-CN.md](docs/ARCHITECTURE.zh-CN.md) |
| 备份与恢复记录 | [docs/BACKUP_AND_RECOVERY.md](docs/BACKUP_AND_RECOVERY.md) | [docs/BACKUP_AND_RECOVERY.zh-CN.md](docs/BACKUP_AND_RECOVERY.zh-CN.md) |
| 进度与待办 | [TODO.md](TODO.md) | [TODO.zh-CN.md](TODO.zh-CN.md) |
| 安全说明 | [SECURITY.md](SECURITY.md) | 无 |

## 许可协议

MIT，见[LICENSE](LICENSE)。
