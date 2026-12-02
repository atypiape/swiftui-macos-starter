import os
from pathlib import Path
from shutil import copy2
import subprocess
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[2]


class BranchGraph(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.remote = self.root / "remote.git"
        self.local = self.root / "local"
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        self.git(self.root, "init", "-q", "--bare", str(self.remote))
        self.git(self.root, "init", "-q", "-b", "main", str(self.local))
        self.git(self.local, "config", "user.name", "Fixture")
        self.git(self.local, "config", "user.email", "fixture@example.invalid")
        self.commit("Base")
        self.git(self.local, "branch", "dev")
        self.git(self.local, "remote", "add", "origin", self.remote.as_uri())
        self.git(self.local, "push", "-q", "origin", "main", "dev")

    def git(self, folder, *args, check=True):
        result = subprocess.run(["git", "-C", str(folder), *args], check=check,
                                env=self.env, capture_output=True, text=True)
        return result if not check else result.stdout.strip()

    def commit(self, title):
        self.git(self.local, "commit", "-q", "--allow-empty", "-m", title)
        return self.git(self.local, "rev-parse", "HEAD")

    def switch(self, branch, start="dev"):
        self.git(self.local, "switch", "-q", "-c", branch, start)


class PushHookTests(BranchGraph):
    def setUp(self):
        super().setUp()
        hooks = self.local / ".githooks"
        hooks.mkdir()
        copy2(ROOT / ".githooks/pre-push", hooks)
        self.git(self.local, "config", "core.hooksPath", ".githooks")

    def push(self, ref):
        return self.git(self.local, "push", "--porcelain", "origin", ref, check=False)

    def denied(self, ref, reason):
        result = self.push(ref)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(reason, result.stderr)

    def test_allows_named_branch_and_head_refspec(self):
        self.switch("docs/example")
        self.commit("Docs")
        result = self.push("HEAD:refs/heads/docs/example")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git(self.remote, "rev-parse", "docs/example"),
                         self.git(self.local, "rev-parse", "HEAD"))

    def test_protected_refs_and_non_workflow_refspec_are_rejected(self):
        self.switch("docs/example")
        self.commit("Docs")
        for ref in ("HEAD:refs/heads/main", "HEAD:refs/heads/dev", "HEAD:refs/heads/codex/local",
                    ":refs/heads/dev", ":refs/heads/main"):
            with self.subTest(ref=ref):
                self.denied(ref, "禁止直接更新")
        self.denied("HEAD:refs/heads/example", "工作分支名称")
        self.denied("main:refs/heads/docs/from-main", "禁止从")

    def test_codex_history_is_rejected_after_rename_and_allowed_after_squash(self):
        self.switch("codex/local")
        (self.local / "task.txt").write_text("fixture\n")
        self.git(self.local, "add", "task.txt")
        self.commit("Local change")
        self.denied("HEAD:refs/heads/docs/copied", "禁止从")
        self.git(self.local, "branch", "-m", "docs/renamed")
        self.denied("HEAD:refs/heads/docs/renamed", "改名或复制")
        self.switch("docs/contains-original")
        self.git(self.local, "merge", "--ff-only", "docs/renamed")
        self.denied("HEAD:refs/heads/docs/contains-original", "原始提交")
        self.switch("docs/sanitized")
        self.git(self.local, "merge", "--squash", "docs/renamed")
        self.commit("Sanitized")
        result = self.push("HEAD:refs/heads/docs/sanitized")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_public_hook_rejects_annotated_tagger_before_push(self):
        scripts = self.local / "scripts"
        scripts.mkdir()
        for name in ("audit-project.py", "template_support.py"):
            copy2(ROOT / "scripts" / name, scripts)
        self.git(self.local, "config", "template.visibility", "public")
        unsafe = "fixture@" + "private.test"
        self.git(self.local, "-c", f"user.email={unsafe}", "tag", "-am", "Fixture", "v1.0.0", "main")
        self.denied("refs/tags/v1.0.0", "公开推送身份审计失败")
        self.assertEqual(self.git(self.remote, "tag", "--list"), "")
        self.git(self.local, "tag", "-am", "Fixture", "v1.0.1", "main")
        result = self.push("refs/tags/v1.0.1")
        self.assertEqual(result.returncode, 0, result.stderr)
        live = self.git(self.remote, "rev-parse", "refs/tags/v1.0.1")
        self.git(self.local, "tag", "-fam", "Duplicate", "v1.0.1", "main")
        self.denied("+refs/tags/v1.0.1", "禁止重写远端标签")
        self.assertEqual(self.git(self.remote, "rev-parse", "refs/tags/v1.0.1"), live)

    def test_tags_must_point_to_published_history(self):
        self.switch("docs/example")
        self.commit("Unpublished")
        self.git(self.local, "tag", "v0.1.0")
        self.denied("refs/tags/v0.1.0", "已包含的提交")
        self.git(self.local, "tag", "v0.0.1", "main")
        result = self.push("refs/tags/v0.0.1")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_non_fast_forward_and_detached_source(self):
        self.switch("fix/example")
        self.commit("Published work")
        result = self.push("HEAD:refs/heads/fix/example")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.git(self.local, "reset", "--hard", "dev")
        self.denied("+HEAD:refs/heads/fix/example", "非快进")
        self.git(self.local, "switch", "-q", "--detach", "dev")
        self.denied("HEAD:refs/heads/fix/detached", "分离的 HEAD")


class BranchPolicyTests(BranchGraph):
    def policy(self, base, branch, head, repo="example/remote"):
        return subprocess.run(
            ["bash", str(ROOT / "scripts/check-branch-policy.sh")],
            env={**self.env, "PR_BASE": base, "PR_HEAD": branch, "PR_HEAD_SHA": head,
                 "PR_HEAD_REPOSITORY": repo, "GITHUB_REPOSITORY": "example/remote",
                 "GITHUB_SERVER_URL": self.root.as_uri(), "BRANCH_POLICY_TOKEN": "",
                 "RUNNER_TEMP": str(self.root)},
            capture_output=True, text=True,
        )

    def test_allowed_and_denied_pr_sources(self):
        for base, branch, repo, allowed in (
            ("dev", "feat/example", "example/fork", True),
            ("dev", "codex/example", "example/remote", False),
            ("dev", "feat/", "example/remote", False),
            ("main", "dev", "example/remote", True),
            ("main", "dev", "example/fork", False),
            ("main", "feat/example", "example/remote", False),
            ("main", "hotfix/example", "example/fork", False),
        ):
            with self.subTest(base=base, branch=branch, repo=repo):
                result = self.policy(base, branch, "0" * 40, repo)
                self.assertEqual(result.returncode == 0, allowed, result.stderr)

    def test_hotfix_must_include_main_and_exclude_dev_commits(self):
        remotes = self.root / "example"
        remotes.mkdir()
        (remotes / "remote.git").symlink_to(self.remote, target_is_directory=True)
        self.git(self.remote, "config", "uploadpack.allowFilter", "true")
        self.git(self.local, "switch", "-q", "main")
        self.commit("main advances")
        self.git(self.local, "switch", "-q", "dev")
        self.commit("dev only")
        self.switch("hotfix/old")
        old = self.commit("Invalid")
        self.switch("hotfix/clean", "main")
        clean = self.commit("Good")
        self.switch("hotfix/mixed", "main")
        self.git(self.local, "merge", "-q", "--no-edit", "dev")
        mixed = self.git(self.local, "rev-parse", "HEAD")
        self.git(self.local, "push", "-q", "origin", "main", "dev",
                 "hotfix/old", "hotfix/clean", "hotfix/mixed")
        accepted = self.policy("main", "hotfix/clean", clean)
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        for branch, head, reason in (
            ("hotfix/old", old, "include the current main tip"),
            ("hotfix/mixed", mixed, "commits unique to dev"),
        ):
            result = self.policy("main", branch, head)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(reason, result.stdout)
