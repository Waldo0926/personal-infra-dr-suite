# personal-infra-dr-suite（跨机房 3-2-1 异地灾备、监控与数字资产冷备套件）

[![CI](https://github.com/Waldo0926/personal-infra-dr-suite/actions/workflows/ci.yml/badge.svg)](https://github.com/Waldo0926/personal-infra-dr-suite/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![DR](https://img.shields.io/badge/Strategy-3--2--1_Offsite_DR-16a34a)
![Monitoring](https://img.shields.io/badge/Monitoring-Uptime_Kuma_SQLite-0ea5e9)
![License](https://img.shields.io/badge/License-MIT-0ea5e9)

[English](README.md) · **简体中文**

一套轻量、可验证的**跨机房 3-2-1 异地灾备、监控即代码（Uptime Kuma）、GitHub 全仓库定时镜像冷备与私有相册（Immich）编排套件**，面向横跨公网云 VPS 与本地大容量 Linux 工作站的个人生产基础设施。

> **脱敏说明**：本仓库中的所有主机名、IP（`198.51.100.10`）、路径与监控域名（`example.com`）均为脱敏占位符。

---

## 核心能力

1. **跨机房 3-2-1 自动异地拉取备份（`scripts/backup_pull.sh`）**：
   - 自动拉取压缩后的 PostgreSQL 备份（`*.sql.gz`），并通过 **SQLite 在线备份 API（`sqlite3.Connection.backup()`）** 安全快照 WAL 模式数据库，绝不直接拷贝写到一半的数据库文件；
   - 支持断点续传与 14 份滚动保留策略。
2. **备份完整性自动化巡检（`scripts/verify_backup_integrity.py`）**：
   - 对每份 `.sql.gz` 做 gzip CRC 全量解压校验，对每份 `.sqlite` 执行 `PRAGMA integrity_check`，把“以为自己有备份”升级为“经校验可恢复的真灾备”。
3. **GitHub 全账号仓库自动冷备镜像（`scripts/mirror_github_repos.py`）**：
   - 自动枚举指定账号全部公开仓库（配置只读 PAT 后含私有仓库），定时执行裸仓库 `git clone --mirror` / `git remote update --prune` 增量同步。
4. **纯回环隔离监控与私有媒体云编排（`deploy/`）**：
   - SQLite 轻量版 Uptime Kuma Compose 与声明式监控清单模板（`deploy/kuma/monitors.example.json`）；
   - 独立隔离的 Immich 私有相册编排模板（`deploy/immich/docker-compose.example.yml`）。

---

## 快速开始

```bash
# 1. 运行自动化单元测试（验证正常与损坏备份文件的完整性拦截）
python3 -m unittest discover -s tests -v

# 2. 对本地备份目录执行完整性巡检
python3 scripts/verify_backup_integrity.py --dir ./backups

# 3. 演练枚举指定 GitHub 账号全部公开仓库镜像列表
python3 scripts/mirror_github_repos.py --user Waldo0926 --dest ./git-mirrors --dry-run
```

---

## 文档导航

| 文档 | 英文 | 中文 |
|---|---|---|
| 项目概览 | [README.md](README.md) | [README.zh-CN.md](README.zh-CN.md) |
| 需求范围与边界 | [docs/PROJECT_SCOPE.md](docs/PROJECT_SCOPE.md) | [docs/PROJECT_SCOPE.zh-CN.md](docs/PROJECT_SCOPE.zh-CN.md) |
| 系统架构 | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | [docs/ARCHITECTURE.zh-CN.md](docs/ARCHITECTURE.zh-CN.md) |
| 备份与恢复演练手册 | [docs/BACKUP_AND_RECOVERY.md](docs/BACKUP_AND_RECOVERY.md) | [docs/BACKUP_AND_RECOVERY.zh-CN.md](docs/BACKUP_AND_RECOVERY.zh-CN.md) |
| 开发进度与待办 | [TODO.md](TODO.md) | [TODO.zh-CN.md](TODO.zh-CN.md) |
| 安全规范 | [SECURITY.md](SECURITY.md) | — |
| AI 协作规范 | [AGENTS.md](AGENTS.md) | — |

## 开源许可

MIT — 详见 [LICENSE](LICENSE)。
