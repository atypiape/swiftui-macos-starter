import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))


def load(name, label):
    spec = importlib.util.spec_from_file_location(label, SCRIPTS / name)
    module = importlib.util.module_from_spec(spec)
    sys.modules[label] = module
    spec.loader.exec_module(module)
    return module


class InitializationTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.source = self.root / "template"
        self.target = self.root / "产品 示例"
        self.source.mkdir()
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        whitelist = (
            ".githooks/pre-push", "AGENTS.md", "README.md", "TEMPLATE-CORE-FILES",
            "docs/GSD.md", "scripts/init-project.py", "scripts/template_support.py",
            "scripts/audit-project.py",
        )
        for name in whitelist:
            if name in {"TEMPLATE-CORE-FILES", "README.md"}:
                continue
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(SCRIPTS.parent / name, path)
        (self.source / "README.md").write_text("# AI Coding 项目模板\n\nFixture.\n")
        (self.source / "TEMPLATE-CORE-FILES").write_text("\n".join(whitelist) + "\n")
        (self.source / ".private").mkdir()
        (self.source / ".private/data.txt").write_text("out of scope")
        self.git(self.source, "init", "-q", "--initial-branch=main")
        self.git(self.source, "add", "--", *whitelist)
        self.commit(self.source, "Template fixture")

    def git(self, path, *args):
        return subprocess.check_output(["git", "-C", str(path), *args], env=self.env, text=True).strip()

    def commit(self, path, subject):
        self.git(path, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", subject)

    def invoke(self, *flags, target=None, source=None, slug="star-notes"):
        return subprocess.run([sys.executable, "-B", str((source or self.source) / "scripts/init-project.py"),
                               "--target", str(target or self.target), "--name", "星轨 Notes & 寄件",
                               "--slug", slug, *flags], text=True, env=self.env, capture_output=True)

    def test_preview_apply_verify_and_preserve_history_isolation(self):
        args = ("--mode", "gsd", "--repo", "example-owner/star-notes")
        preview = self.invoke(*args)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertFalse(self.target.exists())
        first = self.invoke(*args, "--apply")
        self.assertEqual(first.returncode, 0, first.stderr)
        report = json.loads(first.stdout)
        self.assertTrue(report["verified"])
        self.assertEqual(report["source"]["commit"], self.git(self.source, "rev-parse", "HEAD"))
        self.assertIn("星轨 Notes & 寄件", (self.target / "README.md").read_text())
        self.assertEqual(self.git(self.target, "rev-list", "--all"), "")
        self.assertEqual(self.git(self.target, "branch", "--show-current"), "main")
        self.assertEqual(self.git(self.target, "config", "--local", "core.hooksPath"), ".githooks")
        self.assertEqual(self.git(self.target, "remote", "get-url", "origin"),
                         "https://github.com/example-owner/star-notes.git")
        self.assertFalse((self.target / ".private").exists())
        self.assertFalse((self.target / ".planning").exists())
        self.assertTrue((self.target / "docs/GSD-START.md").is_file())
        mtime = (self.target / "README.md").stat().st_mtime_ns
        self.assertEqual(self.invoke(*args, "--apply").returncode, 0)
        self.assertEqual(self.invoke(*args, "--verify").returncode, 0)
        self.assertEqual((self.target / "README.md").stat().st_mtime_ns, mtime)
        second_target = self.root / "not-a-template"
        self.assertNotEqual(self.invoke(target=second_target, source=self.target).returncode, 0)
        self.assertFalse(second_target.exists())

    def test_pinned_version_visibility_and_profile_from_another_directory(self):
        self.git(self.source, "tag", "v1.0.0")
        flags = ("--template-version", "v1.0.0", "--profile", "common", "--visibility", "public")
        wrong_stack = self.invoke("--profile", "macos")
        self.assertNotEqual(wrong_stack.returncode, 0)
        self.assertIn("模板类型", wrong_stack.stderr)
        args = [sys.executable, "-B", str(self.source / "scripts/init-project.py"),
                "--target", str(self.target), "--name", "Fixture", "--slug", "fixture", *flags]
        result = subprocess.run([*args, "--apply"], cwd=self.root, env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["verified"])
        self.assertEqual(self.git(self.target, "config", "--local", "template.visibility"), "public")
        self.assertEqual(subprocess.run([*args, "--verify"], cwd=self.root, env=self.env,
                                        capture_output=True).returncode, 0)
        self.git(self.source, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "Advance template", "--allow-empty")
        self.assertNotEqual(self.invoke(*flags, target=self.root / "wrong-version").returncode, 0)

    def test_conflicts_are_reported_before_writes_and_preserved(self):
        self.target.mkdir()
        file = self.target / "README.md"
        file.write_text("user edit\n")
        self.assertNotEqual(self.invoke("--apply").returncode, 0)
        self.assertEqual(file.read_text(), "user edit\n")
        self.assertEqual(list(self.target.iterdir()), [file])
        self.assertNotEqual(self.invoke("--apply", target=self.source).returncode, 0)
        self.assertNotEqual(self.invoke("--apply", slug="unsafe/slug").returncode, 0)

    def test_legacy_hook_and_wrong_remote_abort(self):
        self.target.mkdir()
        self.git(self.target, "init", "-q", "--initial-branch=main")
        self.git(self.target, "config", "core.hooksPath", "custom-hooks")
        failed = self.invoke("--apply")
        self.assertIn("旧 Hook", failed.stderr)
        self.assertFalse((self.target / "README.md").exists())
        self.git(self.target, "config", "--unset", "core.hooksPath")
        self.git(self.target, "remote", "add", "origin", "https://github.com/example-owner/wrong.git")
        failed = self.invoke("--repo", "example-owner/star-notes", "--apply")
        self.assertIn("origin", failed.stderr)
        self.assertFalse((self.target / "README.md").exists())

    def test_recovers_an_interrupted_apply_and_detects_manual_edit(self):
        # Execute the real CLI with exactly one deterministic filesystem failure.
        module_path = self.source / "scripts/init-project.py"
        injection = """
import os, runpy, sys
scope = runpy.run_path(sys.argv.pop(1))
original = os.link
def broken(src, dst):
    if dst.name == 'AGENTS.md':
        raise OSError('fixture interruption')
    return original(src, dst)
os.link = broken
sys.exit(scope['main']())
"""
        env = {**self.env, "PYTHONPATH": str(module_path.parent)}
        failed = subprocess.run([sys.executable, "-B", "-c", injection, str(module_path), "--target",
                                 str(self.target), "--name", "星轨 Notes & 寄件", "--slug", "star-notes",
                                 "--apply"], env=env, capture_output=True, text=True)
        self.assertIn("fixture interruption", failed.stderr)
        self.assertTrue((self.target / ".project-init.json").exists())
        self.assertFalse((self.target / ".git").exists())
        self.assertEqual(self.invoke("--apply").returncode, 0)
        file = self.target / "README.md"
        file.write_text("手工继续编辑\n")
        self.assertNotEqual(self.invoke("--apply").returncode, 0)
        self.assertEqual(file.read_text(), "手工继续编辑\n")

    def test_audit_reports_history_and_does_not_echo_credential(self):
        self.assertEqual(self.invoke("--apply").returncode, 0)
        self.git(self.target, "add", ".")
        self.commit(self.target, "Native root")
        secret = "ghp_" + "a" * 40
        path = self.target / "sample.txt"
        path.write_text(secret)
        self.git(self.target, "add", "sample.txt")
        self.commit(self.target, "Fixture history")
        path.unlink()
        self.git(self.target, "add", "-u")
        self.commit(self.target, "Remove fixture")
        result = subprocess.run([sys.executable, "-B", str(self.target / "scripts/audit-project.py"),
                                 "--root", str(self.target), "--history"], capture_output=True,
                                text=True, env=self.env)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(secret, result.stdout + result.stderr)
        self.assertIn({"scope": "history", "path": "sample.txt", "rule": "token"},
                      json.loads(result.stdout)["issues"])
