# TODO / 待办清单

## 已完成
- [x] 确立拉取式 3-2-1 异地备份架构（`scripts/backup_pull.sh`）
- [x] 实现 gzip 压缩包与 SQLite 完整性自动化校验器（`scripts/verify_backup_integrity.py`）及单元测试
- [x] 实现 GitHub 全账号裸仓库定时冷备镜像脚本（`scripts/mirror_github_repos.py`）
- [x] 沉淀纯回环 Uptime Kuma（SQLite）编排与声明式监控清单模板（`deploy/kuma/`）
- [x] 沉淀独立隔离的 Immich 私有相册编排模板（`deploy/immich/`）
- [x] 编写 RPO/RTO 与灾备恢复演练手册（`docs/BACKUP_AND_RECOVERY.zh-CN.md`）
- [x] 增加 Uptime Kuma 声明式监控批量同步工具（`scripts/kuma_import.py`）
- [x] 增加 `age` / `restic` 加密归档扩展（支持推送第三份异地对象存储副本：`scripts/export_encrypted_offsite.sh`）
- [x] 增加临时容器PostgreSQL恢复演练脚本（`scripts/restore_drill_postgres.sh`）
- [x] 增加带D-Bus环境变量注入的有状态多节点巡检脚本（`scripts/fleet_audit.py`）

## 接下来
- [ ] 为第三副本加密异地归档增加周期性自动恢复演练告警
