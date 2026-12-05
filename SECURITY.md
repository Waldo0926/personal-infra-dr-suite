# Security Policy
- Prefer pull-based backups so compromised internet-facing nodes cannot delete historical backups.
- Never commit SSH private keys, GitHub PAT tokens, `.env` files, or real database backups.
- Keep Uptime Kuma and Immich bound to `127.0.0.1` or an authenticated VPN interface.
