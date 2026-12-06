# Architecture

## Pull-Based Zero-Trust Off-Site Backup Topology

```mermaid
flowchart LR
    VPS["Public Cloud VPS<br/>(PostgreSQL + SQLite WAL)"]
    WORK["Off-Site Workstation<br/>(Pulls via Dedicated SSH Key)"]
    VERIFY["verify_backup_integrity.py<br/>(gzip CRC + PRAGMA integrity_check)"]
    KUMA["Isolated Uptime Kuma<br/>127.0.0.1:3011 (SQLite)"]
    GIT["GitHub Mirror Vault<br/>(git clone --mirror)"]

    WORK -- "Pull nightly 05:00" --> VPS
    WORK --> VERIFY
    KUMA -- "HTTP /health probes" --> VPS
    GIT -- "Daily mirror sync" --> GH["GitHub API"]
```

### Why Pull Beats Push for Off-Site DR
If an internet-facing VPS pushes backups to your home/office workstation, compromising the VPS exposes SSH write credentials to your off-site backup vault (enabling ransomware deletion of backups). With a **pull-based architecture**, the public VPS holds zero credentials to the backup vault, so even total VPS compromise cannot alter or erase historical snapshots.
