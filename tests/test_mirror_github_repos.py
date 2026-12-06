import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.mirror_github_repos import build_clone_url, fetch_repos, git_auth_env, mirror_repo


class _FakeHttpResponse:
    def __init__(self, payload: object) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, *_args) -> None:
        return None


class TestMirrorGithubRepos(unittest.TestCase):
    def test_build_clone_url_never_embeds_credentials(self) -> None:
        repo = {"name": "demo", "clone_url": "https://github.com/example-user/demo.git"}
        self.assertEqual(build_clone_url(repo), "https://github.com/example-user/demo.git")

        dirty_repo = {
            "name": "demo",
            "clone_url": "https://x-access-token:ghp_secret123@github.com/example-user/demo.git",
        }
        cleaned = build_clone_url(dirty_repo)
        self.assertEqual(cleaned, "https://github.com/example-user/demo.git")
        self.assertNotIn("ghp_secret123", cleaned)

    def test_mirror_repo_uses_askpass_and_keeps_token_out_of_url_and_argv(self) -> None:
        secret_token = "ghp_super_secret_token_for_unit_test"
        clone_url = build_clone_url(
            {"name": "private-repo", "clone_url": "https://github.com/example-user/private-repo.git"}
        )

        captured_calls: list[tuple[list[str], dict[str, str]]] = []
        captured_askpass_contents: list[str] = []

        def fake_run(cmd: list[str], check: bool = False, env: dict[str, str] | None = None) -> None:
            self.assertTrue(check)
            self.assertIsNotNone(env)
            assert env is not None
            captured_calls.append((cmd, env))
            askpass = Path(env["GIT_ASKPASS"])
            self.assertTrue(askpass.exists())
            captured_askpass_contents.append(askpass.read_text(encoding="utf-8"))

        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "private-repo.git"
            with patch("scripts.mirror_github_repos.subprocess.run", side_effect=fake_run):
                result = mirror_repo(clone_url, target, dry_run=False, token=secret_token)

        self.assertEqual(result, "cloned private-repo.git")
        self.assertEqual(len(captured_calls), 1)
        cmd, env = captured_calls[0]
        self.assertEqual(cmd[:3], ["git", "clone", "--mirror"])
        self.assertEqual(cmd[3], "https://github.com/example-user/private-repo.git")
        for arg in cmd:
            self.assertNotIn(secret_token, arg)
        self.assertEqual(env["MIRROR_GIT_TOKEN"], secret_token)
        self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
        self.assertNotIn(secret_token, captured_askpass_contents[0])
        self.assertFalse(Path(env["GIT_ASKPASS"]).exists())

    def test_mirror_repo_updates_existing_bare_repo_and_supports_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            existing = Path(td) / "existing.git"
            existing.mkdir()
            fresh = Path(td) / "fresh.git"

            self.assertEqual(
                mirror_repo("https://github.com/u/existing.git", existing, dry_run=True),
                "[dry-run] would update existing.git",
            )
            self.assertEqual(
                mirror_repo("https://github.com/u/fresh.git", fresh, dry_run=True),
                "[dry-run] would clone fresh.git",
            )

            seen_cmds: list[list[str]] = []

            def fake_run(cmd: list[str], check: bool = False, env: dict[str, str] | None = None) -> None:
                self.assertTrue(check)
                seen_cmds.append(cmd)

            with patch("scripts.mirror_github_repos.subprocess.run", side_effect=fake_run):
                res = mirror_repo("https://github.com/u/existing.git", existing, dry_run=False)
            self.assertEqual(res, "updated existing.git")
            self.assertEqual(seen_cmds[0], ["git", "-C", str(existing), "remote", "update", "--prune"])

    def test_fetch_repos_paginates_and_sets_auth_header(self) -> None:
        page1 = [{"name": f"repo-{i}"} for i in range(100)]
        page2 = [{"name": "repo-100"}]
        seen_requests = []

        def fake_urlopen(req, timeout=30):
            seen_requests.append((req.full_url, dict(req.header_items())))
            return _FakeHttpResponse(page1 if "&page=1&" in req.full_url else page2)

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            repos = fetch_repos("example-user", token="tok_123")

        self.assertEqual(len(repos), 101)
        self.assertEqual(len(seen_requests), 2)
        self.assertIn("/user/repos?", seen_requests[0][0])
        self.assertEqual(seen_requests[0][1].get("Authorization"), "Bearer tok_123")

    def test_git_auth_env_without_token_sets_non_interactive_prompt(self) -> None:
        with git_auth_env(token=None) as env:
            self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
            self.assertNotIn("MIRROR_GIT_TOKEN", env)


if __name__ == "__main__":
    unittest.main()
