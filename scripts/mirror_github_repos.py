#!/usr/bin/env python3
"""Mirror all repositories for a GitHub account into local bare git repositories."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import urllib.request
from pathlib import Path
from typing import Any


def fetch_repos(username: str, token: str | None = None) -> list[dict[str, Any]]:
    repos: list[dict[str, Any]] = []
    page = 1
    while True:
        if token:
            url = f"https://api.github.com/user/repos?per_page=100&page={page}&affiliation=owner"
        else:
            url = f"https://api.github.com/users/{username}/repos?per_page=100&page={page}&type=owner"
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "personal-infra-dr-suite"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            batch = json.loads(resp.read().decode("utf-8"))
        if not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return repos


def mirror_repo(clone_url: str, target_dir: Path, dry_run: bool = False) -> str:
    if dry_run:
        action = "update" if target_dir.exists() else "clone"
        return f"[dry-run] would {action} {target_dir.name}"
    if target_dir.exists():
        subprocess.run(["git", "-C", str(target_dir), "remote", "update", "--prune"], check=True)
        return f"updated {target_dir.name}"
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "clone", "--mirror", clone_url, str(target_dir)], check=True)
    return f"cloned {target_dir.name}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Mirror all GitHub repositories of a user as bare git repos.")
    parser.add_argument("--user", required=True, help="GitHub username")
    parser.add_argument("--dest", required=True, type=Path, help="Destination directory for *.git mirrors")
    parser.add_argument("--dry-run", action="store_true", help="List repositories without running git")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or None
    repos = fetch_repos(args.user, token=token)
    print(f"Discovered {len(repos)} repositories for {args.user}")
    for repo in sorted(repos, key=lambda r: r["name"].lower()):
        name = repo["name"]
        clone_url = repo["clone_url"]
        if token and clone_url.startswith("https://"):
            clone_url = clone_url.replace("https://", f"https://x-access-token:{token}@", 1)
        msg = mirror_repo(clone_url, args.dest / f"{name}.git", dry_run=args.dry_run)
        print(f"  - {msg}")


if __name__ == "__main__":
    main()
