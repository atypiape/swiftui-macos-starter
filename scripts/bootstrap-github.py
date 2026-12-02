#!/usr/bin/env python3
"""预览、应用或复核已存在产品仓库的 GitHub 配置。"""
import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True
from template_support import Problem, load_receipt, repo_name, require_git_root, verify_origin


SHA = re.compile(r"[0-9a-f]{40}")
PROJECT_QUERY = """query($owner:String!, $number:Int!) {
  HOLDER(login:$owner) { projectV2(number:$number) {
    id closed
    repositories(first:100) { totalCount nodes { id } }
    field(name:"Status") { ... on ProjectV2SingleSelectField { options { name } } }
  }}
}"""
PROJECT_LINK = """mutation($project:ID!, $repository:ID!) {
  linkProjectV2ToRepository(input:{projectId:$project,repositoryId:$repository}) {
    repository { id }
  }
}"""


class APIProblem(Problem):
    def __init__(self, status, method, endpoint):
        self.status = status
        super().__init__(f"GitHub {method} {endpoint.split('?')[0]} 失败（{status}）。"
                         "请核对权限、套餐、分支前置条件或冲突。")


class GitHub:
    def request(self, method, endpoint, body=None, *, pages=False):
        args = ["gh", "api", "--hostname", "github.com", "--method", method,
                "-H", "Accept: application/vnd.github+json", endpoint]
        if pages:
            args += ["--paginate", "--slurp"]
        if body is not None:
            args += ["--input", "-"]
        result = subprocess.run(args, input=json.dumps(body) if body is not None else None,
                                capture_output=True, text=True, timeout=60)
        if result.returncode:
            found = re.search(r"\bHTTP (\d{3})\b", result.stderr)
            raise APIProblem(int(found[1]) if found else "无法确认", method, endpoint)
        data = json.loads(result.stdout) if result.stdout.strip() else None
        if endpoint == "graphql" and (not data or data.get("errors")):
            raise Problem("Projects API 无法访问。请核对范围和看板权限。")
        return data

    def graphql(self, query, variables):
        return self.request("POST", "graphql", {"query": query, "variables": variables})["data"]


@dataclass(frozen=True)
class Operation:
    label: str
    method: str
    endpoint: str
    body: dict

    def apply(self, api, prefix):
        if self.endpoint == "graphql":
            api.graphql(self.body["query"], self.body["variables"])
        else:
            api.request(self.method, prefix + self.endpoint, self.body)


def pull_rule(methods):
    return {"type": "pull_request", "parameters": {
        "allowed_merge_methods": methods, "dismiss_stale_reviews_on_push": False,
        "require_code_owner_review": False, "require_last_push_approval": False,
        "required_approving_review_count": 0, "required_review_thread_resolution": False,
    }}


def ruleset(name, branches, rules):
    return {"name": name, "target": "branch", "enforcement": "active", "bypass_actors": [],
            "conditions": {"ref_name": {"include": [f"refs/heads/{b}" for b in branches], "exclude": []}},
            "rules": rules}


def rules_signature(item):
    values = item["conditions"]["ref_name"]
    definitions = {}
    for rule in item["rules"]:
        key = rule["type"]
        if key in definitions:
            raise Problem("规则集含重复规则。")
        value = dict(rule.get("parameters") or {})
        if key == "pull_request":
            # GitHub returns this protection as true when the creation request omits it.
            value.setdefault("require_extra_approval_for_unattributed_changes", True)
            for optional in ("required_reviewers", "required_reviewers_groups", "allowed_reviewers"):
                if value.get(optional) == []:
                    value.pop(optional)
            value["allowed_merge_methods"] = sorted(value["allowed_merge_methods"])
        if key == "required_status_checks":
            value.setdefault("do_not_enforce_on_create", False)
            value["required_status_checks"] = sorted(
                value["required_status_checks"], key=lambda check: check["context"]
            )
        definitions[key] = value
    return (item.get("target"), item.get("enforcement"), item.get("bypass_actors"),
            sorted(values["include"]), sorted(values["exclude"]), definitions)


class Bootstrap:
    def __init__(self, api, args, config, project):
        self.api, self.args, self.config, self.product = api, args, config, project
        self.prefix = f"repos/{args.repo}"
        self.pending = []
        self.notes = []
        self.edits = []

    def get(self, path="", *, missing=False, pages=False):
        try:
            data = self.api.request("GET", self.prefix + path, pages=pages)
        except APIProblem as exc:
            if not missing or exc.status != 404:
                raise
            return None
        if pages:
            return [entry for page in data for entry in page]
        return data

    def add(self, label, method, endpoint, body):
        self.edits.append(Operation(label, method, endpoint, body))

    def check_visibility(self, actor, repository):
        expected = self.args.visibility
        actual = repository.get("visibility")
        if actual != expected or repository.get("private") is not (expected == "private"):
            raise Problem(f"目标实际可见性为 {actual or '未知'}，预期为 {expected}。请核对目标仓库。")

        owner = repository["owner"]
        if expected == "private":
            if owner["type"] == "Organization":
                profile = self.api.request("GET", f"orgs/{owner['login']}")
            else:
                profile = actor if actor.get("login") == owner["login"] else {}
            plan = (profile.get("plan") or {}).get("name")
            capabilities = self.config["visibility"]
            if not plan:
                raise Problem("无法回读 Private 仓库所有者的套餐。请使用可读取套餐的授权身份。")
            if plan not in capabilities["private_plans"]:
                raise Problem(f"Private 仓库套餐 {plan} 缺少所需的 Rulesets 或发布环境能力。")
            if self.args.release_reviewer and plan not in capabilities["private_reviewer_plans"]:
                raise Problem(f"Private 仓库套餐 {plan} 不支持发布环境 Required Reviewers。")

        # 单个环境的 404 也可能表示功能不可访问。先验证列表接口。
        environments = self.get("/environments?per_page=1")
        if not isinstance(environments.get("environments"), list):
            raise Problem("无法回读发布环境能力。")

    def initialize_refs(self):
        tips = {}
        for branch in ("main", "dev"):
            result = self.get(f"/git/ref/heads/{branch}", missing=True)
            if result:
                tips[branch] = result["object"]["sha"]
        if len(tips) == 2:
            main, dev = tips["main"], tips["dev"]
            if main != dev:
                common = self.get(f"/compare/{main}...{dev}").get("merge_base_commit")
                if not common or not common.get("sha"):
                    raise Problem("远端 main 和 dev 缺少可验证的共同祖先。")
            return tips
        seed = next(iter(tips.values()), self.args.seed)
        if self.args.seed and seed != self.args.seed:
            raise Problem("指定的种子提交与已有分支不符。")
        if not seed:
            raise Problem("仓库缺少初始提交。需先经授权建立一个远端种子提交。")
        if not SHA.fullmatch(seed) or self.get(f"/git/commits/{seed}")["sha"] != seed:
            raise Problem("无法验证远端种子提交。")
        for branch in ("main", "dev"):
            if branch not in tips:
                self.add(f"branch:{branch}", "POST", "/git/refs",
                         {"ref": f"refs/heads/{branch}", "sha": seed})
        return tips

    def base_settings(self, repository):
        desired = {**self.config["repository"], "default_branch": "main"}
        if self.args.project:
            desired["has_projects"] = True
        updates = {key: value for key, value in desired.items() if repository[key] != value}
        if updates:
            self.add("repository", "PATCH", "", updates)
        actions = self.get("/actions/permissions")
        if not actions["enabled"]:
            self.add("actions", "PUT", "/actions/permissions",
                     {"enabled": True, "allowed_actions": actions["allowed_actions"]})
        workflow = self.get("/actions/permissions/workflow")
        permissions = self.config["workflow_permissions"]
        if any(workflow[key] != value for key, value in permissions.items()):
            self.add("workflow-permissions", "PUT", "/actions/permissions/workflow", permissions)
        labels = {row["name"]: row for row in self.get("/labels?per_page=100", pages=True)}
        for label in self.config["labels"]:
            current = labels.get(label["name"])
            if current is None:
                self.add(f"label:{label['name']}", "POST", "/labels", label)
            elif (current["color"].lower() != label["color"].lower()
                  or current.get("description") != label["description"]):
                raise Problem(f"已有标签定义冲突：{label['name']}。请先审查。")

    def evidence(self, branch, tip, checks):
        evidence = getattr(self.args, f"evidence_{branch}")
        if not evidence or not tip:
            self.pending.append(f"{branch}：需要已有成功检查的对应试验 PR。")
            return False
        pr = self.get(f"/pulls/{evidence}")
        if (pr["state"] != "open" or pr.get("draft") or pr["base"]["ref"] != branch
                or pr["base"]["sha"] != tip or pr["base"]["repo"]["full_name"] != self.args.repo
                or not SHA.fullmatch(pr.get("merge_commit_sha") or "")):
            raise Problem(f"{branch} 的试验 PR 未绑定当前基线或拟合入提交。")
        merge = pr["merge_commit_sha"]
        head = pr["head"]["sha"]
        if not SHA.fullmatch(head):
            raise Problem("试验 PR 缺少源 SHA。")
        cutoff = datetime.now(timezone.utc) - timedelta(days=7)
        workflows = {f"branch-policy ({branch})": "branch-policy.yml",
                     "Repository checks": "ci.yml", "macOS build and test": "ci-macos.yml"}
        prefixes = tuple(f"[PR #{evidence}] [{kind} {merge}] " for kind in ("validate", "metadata"))
        passed = set()
        for check in checks:
            workflow = workflows[check]
            endpoint = f"/actions/workflows/{workflow}/runs?event=pull_request&head_sha={head}&per_page=100"
            pages = self.api.request("GET", self.prefix + endpoint, pages=True)
            candidates = [run for page in pages for run in page["workflow_runs"]
                          if run["head_sha"] == head and run["event"] == "pull_request"
                          and run["display_title"].startswith(prefixes)]
            run = max(candidates, key=lambda item: item["run_number"], default=None)
            if (not run or run["status"] != "completed" or run["conclusion"] != "success"
                    or datetime.fromisoformat(run["updated_at"].replace("Z", "+00:00")) < cutoff):
                continue
            jobs = self.get(f"/actions/runs/{run['id']}/jobs?filter=latest&per_page=100")["jobs"]
            check_prefix = f"https://api.github.com/{self.prefix}/check-runs/"
            for job in jobs:
                url = job.get("check_run_url") or ""
                if (job["name"] != check or job["head_sha"] != head or job["status"] != "completed"
                        or job["conclusion"] != "success" or not url.startswith(check_prefix)
                        or not url.removeprefix(check_prefix).isdigit()):
                    continue
                check_run = self.get("/check-runs/" + url.removeprefix(check_prefix))
                if (check_run["app"]["id"] == self.config["actions_app_id"]
                        and check_run["status"] == "completed" and check_run["conclusion"] == "success"
                        and check_run["name"] == check):
                    passed.add(check)
                    break
        missing = sorted(set(checks) - passed)
        if missing:
            self.pending.append(f"{branch}：拟合入提交缺少成功检查 {', '.join(missing)}。")
        return not missing

    def protection(self, tips):
        existing = self.get("/rulesets?includes_parents=true&per_page=100", pages=True)

        def missing(expected):
            matched = [rule for rule in existing if rule["name"] == expected["name"]]
            if not matched:
                return True
            if len(matched) != 1 or matched[0].get("source_type") != "Repository":
                raise Problem(f"存在同名或上级保护规则：{expected['name']}。")
            actual = self.get(f"/rulesets/{matched[0]['id']}")
            if rules_signature(actual) != rules_signature(expected):
                raise Problem(f"已有保护规则与配置不同：{expected['name']}。保留原规则，需人工复核。")
            return False

        common = ruleset("Protect main and dev", ("main", "dev"),
                         [{"type": "deletion"}, {"type": "non_fast_forward"},
                          pull_rule(["merge", "squash"])])
        create_common = missing(common)
        branch_actions = []
        ready = True
        for branch, contract in self.config["branches"].items():
            checks = [f"branch-policy ({branch})", *self.config["required_checks"][self.args.profile]]
            required = {"type": "required_status_checks", "parameters": {
                "strict_required_status_checks_policy": contract["strict"],
                "required_status_checks": [{"context": name, "integration_id": self.config["actions_app_id"]}
                                           for name in checks],
            }}
            expected = ruleset(f"Require checks on {branch}", (branch,),
                               [pull_rule(contract["methods"]), required])
            if missing(expected):
                evidence = self.evidence(branch, tips.get(branch), checks)
                ready = evidence and ready
                branch_actions.append((expected["name"], expected))
        if ready:
            if create_common and len(tips) == 2:
                self.add(common["name"], "POST", "/rulesets", common)
            for name, expected in branch_actions:
                self.add(name, "POST", "/rulesets", expected)
        if create_common and len(tips) != 2:
            self.pending.append("先建立 main 和 dev 后再启用保护。")

    def release(self, repository):
        policy = self.config["release"]
        path = f"/environments/{policy['environment']}"
        current = self.get(path, missing=True)
        branches = {"protected_branches": False, "custom_branch_policies": True}
        requested = self.args.release_reviewer
        review = {"reviewers": [{"type": "User", "id": requested}],
                  "prevent_self_review": repository["owner"]["type"] != "User"} if requested else {}
        if current is None:
            self.add("release-environment", "PUT", path, {"deployment_branch_policy": branches, **review})
            restrictions = []
        else:
            if current["deployment_branch_policy"] != branches:
                raise Problem("已有 release 环境的发布分支规则不同。请人工处理。")
            rules = current.get("protection_rules", [])
            if requested:
                reviewers = [rule for rule in rules if rule["type"] == "required_reviewers"]
                if not any(any(entry["type"] == "User" and entry["reviewer"]["id"] == requested
                               for entry in rule["reviewers"]) for rule in reviewers):
                    raise Problem("release 已存在但审核人不同。请人工审查。")
                if review["prevent_self_review"] and not any(
                        rule.get("prevent_self_review") for rule in reviewers):
                    raise Problem("组织 release 环境尚允许自审。请管理员核对。")
            restrictions = self.get(path + "/deployment-branch-policies?per_page=100")["branch_policies"]
        if any(item["name"] != policy["ref"] or item["type"] != "branch" for item in restrictions):
            raise Problem("release 环境已有其他可部署引用。保留现状，需人工审核。")
        if not restrictions:
            self.add("release-branch", "POST", path + "/deployment-branch-policies",
                     {"name": policy["ref"], "type": "branch"})

    def optional(self, repository):
        flags = {name: bool(getattr(self.args, f"enable_{name}"))
                 for name in ("slack", "copilot", "queue", "autopublish")}
        flags["gsd"] = self.product["mode"] == "gsd"
        flags["project"] = self.args.project
        flags["release_authorization"] = self.config["release"]["authorization"]
        name = "TEMPLATE_OPTIONAL"
        existing = self.get(f"/actions/variables/{name}", missing=True)
        if existing is None:
            self.add("optional-contract", "POST", "/actions/variables",
                     {"name": name, "value": json.dumps(flags, sort_keys=True)})
        elif json.loads(existing["value"]) != flags:
            raise Problem("TEMPLATE_OPTIONAL 与请求不同。请先审查现有启用状态。")
        if not self.args.project:
            return
        owner = repository["owner"]
        holder = "organization" if owner["type"] == "Organization" else "user"
        variables = {"owner": owner["login"], "number": self.args.project}
        data = self.api.graphql(PROJECT_QUERY.replace("HOLDER", holder), variables)
        board = (data.get(holder) or {}).get("projectV2")
        if not board or board["closed"]:
            raise Problem("无法访问目标组织或个人名下的开放 Projects 看板。")
        links = board["repositories"]
        linked = {repo["id"] for repo in links["nodes"]}
        if repository["node_id"] not in linked:
            if links["totalCount"] > len(linked):
                raise Problem("看板仓库清单不完整，无法安全判断关联。")
            self.add("project-link", "POST", "graphql", {"query": PROJECT_LINK, "variables": {
                "project": board["id"], "repository": repository["node_id"],
            }})
        states = {item["name"] for item in (board.get("field") or {}).get("options", [])}
        extra = [name for name in self.config["project_status"] if name not in states]
        if extra:
            self.notes.append(f"Projects 建议状态：{', '.join(extra)}。保留已有字段和值。")

    def read(self):
        actor = self.api.request("GET", "user")
        repository = self.get()
        if repository["full_name"] != self.args.repo or repository.get("is_template") or repository.get("archived"):
            raise Problem("GitHub 返回错误仓库、模板仓库或归档仓库。")
        if actor["type"] != "User" or not repository.get("permissions", {}).get("admin"):
            raise Problem("当前身份缺少目标仓库的管理权限。")
        self.check_visibility(actor, repository)
        tips = self.initialize_refs()
        self.base_settings(repository)
        self.release(repository)
        self.optional(repository)
        self.protection(tips)
        return self


def execute(api, args, config, project):
    initial = Bootstrap(api, args, config, project).read()
    applied = []
    if args.apply:
        for action in initial.edits:
            action.apply(api, initial.prefix)
            applied.append(action.label)
        result = Bootstrap(api, args, config, project).read()
    else:
        result = initial
    report = {"repo": args.repo, "profile": args.profile, "visibility": args.visibility,
              "changes": [op.label for op in result.edits],
              "applied": applied, "pending": result.pending, "notes": result.notes,
              "verified": not (result.edits or result.pending)}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--profile", choices=("common", "macos"))
    parser.add_argument("--visibility", choices=("public", "private"), help="预期仓库可见性，默认 private")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--seed")
    for field in ("project", "evidence-main", "evidence-dev", "release-reviewer"):
        parser.add_argument("--" + field, type=int)
    for feature in ("slack", "copilot", "queue", "autopublish"):
        parser.add_argument("--enable-" + feature, action="store_true")
    modes = parser.add_mutually_exclusive_group()
    for mode in ("plan", "apply", "verify"):
        modes.add_argument("--" + mode, action="store_true")
    args = parser.parse_args()
    try:
        root = args.root.resolve()
        require_git_root(root)
        receipt = load_receipt(root)
        project = receipt["project"]
        args.repo = repo_name(args.repo)
        if project["repo"] not in {None, args.repo}:
            raise Problem("指定仓库与产品初始化记录不同。")
        args.profile = args.profile or receipt["source"]["profile"]
        if args.profile != receipt["source"]["profile"]:
            raise Problem("profile 与产品类型不同。")
        verify_origin(root, args.repo)
        if args.seed and not SHA.fullmatch(args.seed):
            raise Problem("种子须为完整的小写 Git 提交 SHA。")
        if any(value is not None and value <= 0 for value in (
                args.project, args.evidence_main, args.evidence_dev, args.release_reviewer)):
            raise Problem("Projects、PR 和审核人编号须为正整数。")
        config = json.loads((Path(__file__).resolve().parents[1] / ".github/bootstrap.json").read_text())
        expected_visibility = project.get("visibility")
        args.visibility = args.visibility or expected_visibility or config["visibility"]["default"]
        if expected_visibility and args.visibility != expected_visibility:
            raise Problem("预期可见性与初始化记录不同，请确认产品公开范围。")
        if args.apply and args.visibility == "public":
            result = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("audit-project.py")),
                                     "--root", str(root), "--history", "--public", "--effective-identity"],
                                    capture_output=True, timeout=120)
            if result.returncode:
                raise Problem("公开配置预检未通过。请先在本地运行公开历史与有效身份审计。")
        report = execute(GitHub(), args, config, project)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return int((args.apply or args.verify) and not report["verified"])
    except (Problem, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"配置停止：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
