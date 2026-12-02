from copy import deepcopy
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("bootstrap_github", SCRIPTS / "bootstrap-github.py")
bootstrap = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = bootstrap
spec.loader.exec_module(bootstrap)

POLICY = json.loads((SCRIPTS.parent / ".github/bootstrap.json").read_text())
REPO = "example-owner/star-notes"
SEED = "a" * 40


class Fake:
    def __init__(self):
        self.repo = dict(POLICY["repository"], full_name=REPO, private=True, visibility="private",
                         permissions={"admin": True}, is_template=False, default_branch="initial",
                         has_projects=False, owner={"type": "User", "login": "example-owner"}, node_id="target")
        self.actor = {"type": "User", "login": "example-owner", "plan": {"name": "pro"}}
        self.repo["has_issues"] = False
        self.tips = {"main": SEED}
        self.labels = []
        self.rules = {}
        self.env = None
        self.environments_unavailable = False
        self.restrictions = []
        self.variable = None
        self.actions = {"enabled": False, "allowed_actions": "selected"}
        self.workflow = {"default_workflow_permissions": "write", "can_approve_pull_request_reviews": True}
        self.mutations = []
        self.links = []
        self.check_overrides = {}
        self.fail_after = None
        self.skip = None

    def request(self, method, endpoint, body=None, *, pages=False):
        if endpoint == "user":
            return deepcopy(self.actor)
        self._repo(endpoint)
        path = endpoint[len("repos/" + REPO):]
        if method != "GET":
            self.mutations.append((method, path))
            if self.skip == (method, path):
                return
            self.write(method, path, body)
            if self.fail_after == (method, path):
                raise bootstrap.APIProblem(503, method, endpoint)
            return
        try:
            answer = self.read(path)
        except KeyError:
            raise bootstrap.APIProblem(404, method, endpoint) from None
        if answer is None:
            raise bootstrap.APIProblem(404, method, endpoint)
        return deepcopy([answer] if pages else answer)

    def _repo(self, endpoint):
        assert endpoint.startswith(f"repos/{REPO}"), endpoint

    def read(self, path):
        static = {
            "": self.repo, "/actions/permissions": self.actions,
            "/actions/permissions/workflow": self.workflow, "/labels?per_page=100": self.labels,
            "/rulesets?includes_parents=true&per_page=100": list(self.rules.values()),
            "/environments?per_page=1": (None if self.environments_unavailable
                                         else {"environments": [self.env] if self.env else []}),
            "/environments/release": self.env,
            "/environments/release/deployment-branch-policies?per_page=100": {"branch_policies": self.restrictions},
            "/actions/variables/TEMPLATE_OPTIONAL": self.variable,
        }
        if path in static:
            return static[path]
        if path.startswith("/git/ref/heads/"):
            return {"object": {"sha": self.tips[path.split("/")[-1]]}}
        if path == f"/git/commits/{SEED}":
            return {"sha": SEED}
        if path == "/pulls/1" or path == "/pulls/2":
            branch = "main" if path.endswith("1") else "dev"
            sha = "b" * 40 if branch == "main" else "c" * 40
            head = "d" * 40 if branch == "main" else "e" * 40
            return {"state": "open", "draft": False, "merge_commit_sha": sha, "head": {"sha": head},
                    "base": {"ref": branch, "sha": self.tips[branch], "repo": {"full_name": REPO}}}
        if path.startswith("/actions/workflows/"):
            file = path.split("/")[3]
            number = {"branch-policy.yml": 1, "ci.yml": 2, "ci-macos.yml": 3}[file]
            target = 1 if "head_sha=" + "d"*40 in path else 2
            sha = "b"*40 if target == 1 else "c"*40
            head = "d"*40 if target == 1 else "e"*40
            return {"workflow_runs": [dict(id=target*10+number, run_number=1, head_sha=head,
                event="pull_request", display_title=f"[PR #{target}] [validate {sha}] fixture",
                status="completed", conclusion="success", updated_at=datetime.now(timezone.utc).isoformat())]}
        if path.startswith("/actions/runs/"):
            identity = int(path.split("/")[3])
            check, head = self.identify_job(identity)
            return {"jobs": [dict(name=check, head_sha=head, status="completed", conclusion="success",
                                  check_run_url=f"https://api.github.com/repos/{REPO}/check-runs/{identity}")]}
        if path.startswith("/check-runs/"):
            check, _ = self.identify_job(int(path.split("/")[-1]))
            return {**dict(name=check, app={"id": 15368}, status="completed", conclusion="success"),
                    **self.check_overrides}
        if path.startswith("/rulesets/"):
            return next(rule for rule in self.rules.values() if rule["id"] == int(path.split("/")[-1]))
        raise KeyError(path)

    @staticmethod
    def identify_job(identity):
        name = ({1: "branch-policy (main)" if identity < 20 else "branch-policy (dev)",
                 2: "Repository checks", 3: "macOS build and test"})[identity % 10]
        return name, "d"*40 if identity < 20 else "e"*40

    def write(self, method, path, body):
        if path == "/git/refs":
            self.tips[body["ref"].split("/")[-1]] = body["sha"]
        elif path == "":
            self.repo.update(body)
        elif path == "/actions/permissions":
            self.actions.update(body)
        elif path == "/actions/permissions/workflow":
            self.workflow.update(body)
        elif path == "/labels":
            self.labels.append(body)
        elif path == "/rulesets":
            created = {**deepcopy(body), "id": len(self.rules) + 1, "source_type": "Repository"}
            for rule in created["rules"]:
                if rule["type"] == "pull_request":
                    rule["parameters"]["require_extra_approval_for_unattributed_changes"] = True
            self.rules[body["name"]] = created
        elif path == "/environments/release":
            rules = []
            if "reviewers" in body:
                rules.append({"type": "required_reviewers", "prevent_self_review": body["prevent_self_review"],
                              "reviewers": [{"type": item["type"], "reviewer": {"id": item["id"]}}
                                            for item in body["reviewers"]]})
            self.env = {"deployment_branch_policy": body["deployment_branch_policy"], "protection_rules": rules}
        elif path == "/environments/release/deployment-branch-policies":
            self.restrictions.append(body)
        elif path == "/actions/variables":
            self.variable = body
        else:
            raise AssertionError((method, path))

    def graphql(self, query, variables):
        if query.startswith("mutation"):
            self.mutations.append(("POST", "graphql"))
            self.links.append({"id": variables["repository"]})
            return {}
        return {"user": {"projectV2": {
            "id": "board", "closed": False,
            "repositories": {"totalCount": len(self.links), "nodes": self.links},
            "field": {"options": [{"name": name} for name in POLICY["project_status"]]},
        }}}


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        self.api = Fake()
        self.args = SimpleNamespace(repo=REPO, seed=None, profile="macos", apply=False,
                                    visibility=POLICY["visibility"]["default"],
                                    project=None, evidence_main=None, evidence_dev=None,
                                    release_reviewer=None, enable_slack=False, enable_copilot=False,
                                    enable_queue=False, enable_autopublish=False)
        self.product = {"mode": "lightweight"}

    def run_stage(self):
        return bootstrap.execute(self.api, self.args, POLICY, self.product)

    def test_plan_has_no_writes_then_idempotent_phased_apply(self):
        result = self.run_stage()
        self.assertEqual(self.api.mutations, [])
        self.assertEqual(result["changes"][0], "branch:dev")
        self.args.apply = True
        result = self.run_stage()
        self.assertIn("branch:dev", result["applied"])
        self.assertEqual(self.api.tips, {"main": SEED, "dev": SEED})
        self.assertFalse(result["verified"])
        self.assertFalse(self.api.rules)

        self.args.evidence_main, self.args.evidence_dev = 1, 2
        result = self.run_stage()
        self.assertTrue(result["verified"])
        self.assertEqual(len(self.api.rules), 3)
        self.assertEqual([rule["name"] for rule in self.api.restrictions], ["main"])
        check_rules = self.api.rules["Require checks on dev"]["rules"][1]["parameters"]
        self.assertTrue(check_rules["strict_required_status_checks_policy"])
        self.assertEqual(len(check_rules["required_status_checks"]), 3)
        self.assertTrue(self.run_stage()["verified"])
        self.assertEqual(self.run_stage()["applied"], [])

    def test_wrong_repository_permission_and_existing_label_conflict_do_not_mutate(self):
        self.args.apply = True
        for values in ({"full_name": "elsewhere/star-notes"}, {"permissions":{"admin": False}},
                       {"private": False}, {"is_template": True}):
            original = self.api.repo.copy()
            self.api.repo.update(values)
            with self.subTest(values=values), self.assertRaises(bootstrap.Problem):
                self.run_stage()
            self.api.repo = original
        self.api.labels = [{"name": "task:ready", "color": "ffffff", "description": "custom"}]
        with self.assertRaisesRegex(bootstrap.Problem, "标签"):
            self.run_stage()
        self.assertEqual(self.api.mutations, [])

    def test_public_is_explicit_and_keeps_full_policy_on_free(self):
        self.args.visibility = "public"
        self.api.actor["plan"] = {"name": "free"}
        self.api.repo.update(private=False, visibility="public")
        self.args.release_reviewer = 123
        self.assertEqual(self.run_stage()["visibility"], "public")
        self.assertEqual(self.api.mutations, [])
        self.args.apply = True
        self.run_stage()
        self.args.evidence_main, self.args.evidence_dev = 1, 2
        self.assertTrue(self.run_stage()["verified"])
        self.assertEqual(len(self.api.rules), 3)
        self.assertFalse(self.api.repo["private"])
        self.assertEqual(self.api.env["protection_rules"][0]["reviewers"][0]["reviewer"]["id"], 123)

    def test_private_plan_and_reviewer_capability_fail_before_writes(self):
        self.args.apply = True
        for plan, reviewer, message in ((None, None, "无法回读"), ("free", None, "缺少"),
                                        ("pro", 123, "Required Reviewers")):
            self.api.actor["plan"] = {"name": plan} if plan else None
            self.args.release_reviewer = reviewer
            with self.subTest(plan=plan), self.assertRaisesRegex(bootstrap.Problem, message):
                self.run_stage()
            self.assertEqual(self.api.mutations, [])

    def test_capability_probe_rejects_unavailable_environment_before_writes(self):
        self.args.apply = True
        self.args.visibility = "public"
        self.api.repo.update(private=False, visibility="public")
        self.api.environments_unavailable = True
        with self.assertRaisesRegex(bootstrap.Problem, "environments"):
            self.run_stage()
        self.assertEqual(self.api.mutations, [])

    def test_ruleset_readback_does_not_mask_weaker_attribution_rule(self):
        self.args.apply = True
        self.args.evidence_main, self.args.evidence_dev = 1, 2
        self.api.tips["dev"] = SEED
        self.assertTrue(self.run_stage()["verified"])
        rule = self.api.rules["Protect main and dev"]["rules"][2]["parameters"]
        rule["require_extra_approval_for_unattributed_changes"] = False
        count = len(self.api.mutations)
        with self.assertRaisesRegex(bootstrap.Problem, "已有保护规则与配置不同"):
            self.run_stage()
        self.assertEqual(len(self.api.mutations), count)

    def test_malformed_protection_and_untrusted_checks_fail_closed(self):
        self.args.apply = True
        self.args.evidence_main, self.args.evidence_dev = 1, 2
        self.api.tips["dev"] = SEED
        self.api.check_overrides = {"app": {"id": 9}}
        self.assertFalse(self.run_stage()["verified"])
        self.assertFalse(self.api.rules)
        self.api.check_overrides = {}
        self.assertTrue(self.run_stage()["verified"])
        self.api.rules["Require checks on dev"]["bypass_actors"] = [{"actor_id": 9}]
        count = len(self.api.mutations)
        with self.assertRaisesRegex(bootstrap.Problem, "保护规则"):
            self.run_stage()
        self.assertEqual(len(self.api.mutations), count)

    def test_optional_project_and_flags_are_declarative_and_rechecked(self):
        self.args.project = 3
        self.args.enable_slack = True
        self.product["mode"] = "gsd"
        self.assertIn("project-link", self.run_stage()["changes"])
        self.assertEqual(self.api.links, [])
        self.args.apply = True
        self.run_stage()
        self.assertEqual(self.api.links, [{"id": "target"}])
        flags = json.loads(self.api.variable["value"])
        self.assertEqual({k: flags[k] for k in ("slack", "gsd", "queue", "autopublish")},
                         {"slack": True, "gsd": True, "queue": False, "autopublish": False})
        self.args.enable_slack = False
        with self.assertRaisesRegex(bootstrap.Problem, "TEMPLATE_OPTIONAL"):
            self.run_stage()

    def test_retries_only_after_reconciling_and_detects_missing_readback(self):
        self.args.apply = True
        self.api.fail_after = ("POST", "/git/refs")
        with self.assertRaisesRegex(bootstrap.Problem, "503"):
            self.run_stage()
        self.api.fail_after = None
        self.api.skip = ("PUT", "/actions/permissions/workflow")
        result = self.run_stage()
        self.assertIn("workflow-permissions", result["changes"])
        self.assertEqual(self.api.mutations.count(("POST", "/git/refs")), 1)
        self.assertFalse(result["verified"])

    def test_empty_remote_needs_explicit_seed_and_never_pushes(self):
        self.api.tips.clear()
        self.args.apply = True
        with self.assertRaisesRegex(bootstrap.Problem, "种子提交"):
            self.run_stage()
        self.assertEqual(self.api.mutations, [])
        self.args.seed = SEED
        result = self.run_stage()
        self.assertEqual(result["applied"][:2], ["branch:main", "branch:dev"])
