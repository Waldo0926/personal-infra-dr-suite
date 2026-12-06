import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.mirror_github_repos import build_clone_url, git_auth_env, mirror_repo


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

    def test_git_auth_env_without_token_sets_non_interactive_prompt(self) -> None:
        with git_auth_env(token=None) as env:
            self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
            self.assertNotIn("MIRROR_GIT_TOKEN", env)


if __name__ == "__main__":
    unittest.main()
