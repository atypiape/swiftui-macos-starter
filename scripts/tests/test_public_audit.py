import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


AUDIT = Path(__file__).resolve().parents[1] / "audit-project.py"
HIDDEN = "fixture@" + "private.test"


class PublicAuditTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "tag.gpgsign", "false")
        self.git("commit", "-q", "--allow-empty", "-m", "Root")

    def git(self, *args, env=None):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True,
                                       env={**self.env, **(env or {})}).strip()

    def audit(self, *args, env=None):
        result = subprocess.run([sys.executable, "-B", str(AUDIT), "--root", str(self.root), *args],
                                text=True, capture_output=True, env={**self.env, **(env or {})})
        self.assertNotIn(HIDDEN, result.stdout + result.stderr)
        return result.returncode, json.loads(result.stdout)

    def test_scans_a_pr_merge_ref_and_non_tip_author_committer_and_coauthor(self):
        self.git("switch", "-q", "-c", "test/head")
        self.git("commit", "-q", "--allow-empty", "-m", "Title", "-m",
                 f"Co-authored-by: Fixture <{HIDDEN}>",
                 env={"GIT_AUTHOR_EMAIL": HIDDEN, "GIT_COMMITTER_EMAIL": HIDDEN})
        bad = self.git("rev-parse", "HEAD")
        self.git("commit", "-q", "--allow-empty", "-m", "Sanitized tip")
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "test/head", "-m", "Test merge preview")
        self.git("update-ref", "refs/pull/7/merge", self.git("rev-parse", "HEAD"))
        self.git("update-ref", "refs/pull/7/head", self.git("rev-parse", "test/head"))
        status, report = self.audit("--identities-only", "--ref", "refs/pull/7/merge")
        self.assertEqual(status, 1)
        self.assertTrue({"author-email", "committer-email", "co-authored-by-email"} <=
                        {item["rule"] for item in report["issues"] if item["path"] == bad})

    def test_reports_taggers_and_effective_identity_separately(self):
        self.git("tag", "-am", "Good tag", "good")
        self.git("tag", "-am", "Unsafe tag", "bad", env={"GIT_COMMITTER_EMAIL": HIDDEN})
        self.assertEqual(self.audit("--identities-only", "--ref", "refs/tags/good")[0], 0)
        _, report = self.audit("--public", "--history", "--effective-identity",
                               env={"GIT_AUTHOR_EMAIL": HIDDEN})
        self.assertIn({"scope": "history", "path": self.git("rev-parse", "refs/tags/bad"),
                       "rule": "tagger-email"}, report["issues"])
        self.assertIn({"scope": "local-config", "path": "author", "rule": "author-email"}, report["issues"])

    def test_redacts_log_and_staged_filename(self):
        file = self.root / HIDDEN
        file.write_text("fixture")
        self.git("add", "--", file.name)
        with TemporaryDirectory() as evidence:
            log = Path(evidence) / "job.log"
            local_log = "/private/var/" + "folders/ab/fixture-specific/T/build.log"
            log.write_text(f"Author <{HIDDEN}>\nBuild log: {local_log}\n")
            status, report = self.audit("--public", "--history", "--evidence", str(log))
        self.assertEqual(status, 1)
        self.assertIn({"scope": "index", "path": "[已隐藏路径]", "rule": "email"}, report["issues"])
        self.assertIn({"scope": "evidence", "path": "证据 1/job.log", "rule": "email"}, report["issues"])
        self.assertIn({"scope": "evidence", "path": "证据 1/job.log", "rule": "personal-path"},
                      report["issues"])
