#!/usr/bin/env python3
"""Mirror all repositories for a GitHub account into local bare git repositories."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from typing import Any, Iterator
import urllib.request

_ASKPASS_SCRIPT = """#!/bin/sh
case "$1" in
  *Username*|*username*) printf '%s\\n' "x-access-token" ;;
  *) printf '%s\\n' "$MIRROR_GIT_TOKEN" ;;
esac
"""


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


def build_clone_url(repo: dict[str, Any]) -> str:
    """Return a clean repository clone URL without embedded credentials."""
    clone_url = str(repo["clone_url"]).strip()
    if clone_url.startswith("https://") and "@" in clone_url.split("/", 3)[2]:
        _, rest = clone_url.split("@", 1)
        return f"https://{rest}"
    return clone_url


@contextmanager
def git_auth_env(token: str | None = None) -> Iterator[dict[str, str]]:
    """Build a git subprocess environment using a temporary GIT_ASKPASS helper.

    The token is passed via an environment variable read by the helper script,
    so it never appears in .git/config, command-line arguments, or disk files.
    """
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    if not token:
        yield env
        return

    fd, script_path = tempfile.mkstemp(prefix="git-askpass-", suffix=".sh")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(_ASKPASS_SCRIPT)
        os.chmod(script_path, stat.S_IRWXU)
        env["GIT_ASKPASS"] = script_path
        env["MIRROR_GIT_TOKEN"] = token
        yield env
    finally:
        try:
            os.unlink(script_path)
        except FileNotFoundError:
            pass


def mirror_repo(
    clone_url: str,
    target_dir: Path,
    dry_run: bool = False,
    token: str | None = None,
    env: dict[str, str] | None = None,
) -> str:
    if dry_run:
        action = "update" if target_dir.exists() else "clone"
        return f"[dry-run] would {action} {target_dir.name}"

    def _run(git_env: dict[str, str]) -> str:
        if target_dir.exists():
            subprocess.run(
                ["git", "-C", str(target_dir), "remote", "update", "--prune"],
                check=True,
                env=git_env,
            )
            return f"updated {target_dir.name}"
        target_dir.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "--mirror", clone_url, str(target_dir)],
            check=True,
            env=git_env,
        )
        return f"cloned {target_dir.name}"

    if env is not None:
        return _run(env)
    with git_auth_env(token=token) as managed_env:
        return _run(managed_env)


def main() -> None:
    parser = argparse.ArgumentParser(description="Mirror all GitHub repositories of a user as bare git repos.")
    parser.add_argument("--user", required=True, help="GitHub username")
    parser.add_argument("--dest", required=True, type=Path, help="Destination directory for *.git mirrors")
    parser.add_argument("--dry-run", action="store_true", help="List repositories without running git")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or None
    repos = fetch_repos(args.user, token=token)
    print(f"Discovered {len(repos)} repositories for {args.user}")
    with git_auth_env(token=token) as git_env:
        for repo in sorted(repos, key=lambda r: r["name"].lower()):
            name = repo["name"]
            clone_url = build_clone_url(repo)
            msg = mirror_repo(
                clone_url,
                args.dest / f"{name}.git",
                dry_run=args.dry_run,
                env=git_env,
            )
            print(f"  - {msg}")


if __name__ == "__main__":
    main()
