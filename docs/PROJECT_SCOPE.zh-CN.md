# 项目范围与需求说明

## 1. 核心目标
1. 通过每日自动异地拉取 PostgreSQL 与 SQLite 数据库备份并执行完整性校验，彻底消除单台云 VPS 故障丢库风险。
2. 在被监控 VPS 之外独立部署纯回环隔离的可用性监控面板（Uptime Kuma + SQLite）。
3. 通过自动化裸仓库镜像冷备保护个人全部 GitHub 资产。
4. 提供与宿主机其他业务隔离的私有相册（Immich）编排模板。

## 2. 纳入范围
- 采用「异地主动拉取（Pull）」模式的备份脚本（`scripts/backup_pull.sh`），避免公网 VPS 持有本地内网写入权限。
- 备份文件完整性校验器（`scripts/verify_backup_integrity.py`），逐一验证 `.sql.gz` 与 `.sqlite`。
- GitHub 全仓库镜像冷备脚本（`scripts/mirror_github_repos.py`）。
- 仅绑定 `127.0.0.1` 的 Uptime Kuma 与 Immich Docker Compose 模板。
- RPO/RTO 恢复演练手册与自动化单元测试。

## 3. 明确不做
- 在无 VPN/隧道鉴权的情况下将监控或私有相册直接暴露到公网。
- 提交真实 SSH 私钥、生产备份文件或个人照片数据。
