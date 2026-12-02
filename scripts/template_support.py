"""Shared, local-only template operations."""
import json
import os
import re
import subprocess
from pathlib import Path, PurePosixPath


class Problem(RuntimeError):
    pass


def git_environment():
    overrides = {"GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                 "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"}
    return {**{key: value for key, value in os.environ.items() if key not in overrides},
            "GIT_OPTIONAL_LOCKS": "0"}


def git(root, *args, absent=False):
    result = subprocess.run(
        ["git", "--no-replace-objects", "-C", str(root), *args],
        capture_output=True, env=git_environment(),
        timeout=30,
    )
    if absent and result.returncode == 1:
        return ""
    if result.returncode:
        raise Problem(f"Git 操作失败：{args[0]}。请检查产品工作树和配置。")
    return result.stdout.decode("utf-8").rstrip("\n")


PUBLIC_EMAIL = re.compile(
    rb"(?:(?:[0-9]+\+)?[A-Za-z0-9][A-Za-z0-9-]*(?:\[bot\])?@users\.noreply\.github\.com"
    rb"|noreply@github\.com|[A-Za-z0-9._+-]+@example\.invalid)", re.IGNORECASE
)
IDENT_EMAIL = re.compile(rb"<([^<>\s]+)> [0-9]+ [+-][0-9]{4}$")

COAUTHOR = re.compile(rb"^\s*Co-authored-by\s*:", re.IGNORECASE)


def public_coauthors(message):
    for line in message.splitlines():
        if COAUTHOR.match(line):
            match = re.search(rb"<([^<>\s]+)>\s*$", line)
            if not match or not PUBLIC_EMAIL.fullmatch(match[1]):
                return False
    return True


def public_api_commit(commit):
    if not isinstance(commit, dict) or not isinstance(commit.get("message"), str):
        return False
    for role in ("author", "committer"):
        identity = commit.get(role)
        email = identity.get("email") if isinstance(identity, dict) else None
        if not isinstance(email, str) or not PUBLIC_EMAIL.fullmatch(email.encode()):
            return False
    return public_coauthors(commit["message"].encode())


def public_git_identity(value):
    match = IDENT_EMAIL.search(value)
    return bool(match and PUBLIC_EMAIL.fullmatch(match[1]))


def github_noreply(actor):
    login, number = actor.get("login"), actor.get("id")
    if (actor.get("type") != "User" or type(number) is not int or number < 1
            or not isinstance(login, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", login)
            or actor.get("email") is not None or "email" not in actor):
        raise Problem("无法确认 GitHub API noreply 身份。请核对登录与邮箱隐私。")
    return f"{number}+{login}@users.noreply.github.com"


def repo_name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", value):
        raise Problem("仓库须为 GitHub 返回的 OWNER/REPO 全名。")
    if value.split("/")[1] in {".", ".."}:
        raise Problem("仓库名称无效。")
    return value


def verify_origin(root, repo, required=True):
    remotes = git(root, "remote").splitlines()
    if "origin" not in remotes:
        if required:
            raise Problem("产品没有 origin，请先核对并配置目标。")
        return False
    prefixes = ("https://github.com/", "git@github.com:", "ssh://git@github.com/",
                "ssh://git@ssh.github.com:443/")
    expected = {prefix + repo.lower() for prefix in prefixes}
    for flags in ((), ("--push",)):
        values = git(root, "remote", "get-url", *flags, "--all", "origin").splitlines()
        actual = [url.rstrip("/").lower().removesuffix(".git") for url in values]
        if len(actual) != 1 or actual[0] not in expected:
            raise Problem("origin 的获取或推送地址与目标仓库不符。")
    return True


def require_git_root(root):
    config = root / ".git"
    if config.is_symlink() or not config.is_dir():
        raise Problem("请选择具有独立 .git 目录的产品根目录。")
    if any((config / name).exists() or (config / name).is_symlink()
           for name in ("objects/info/alternates", "commondir")):
        raise Problem("仓库共享其他检出的 Git 对象或配置。")
    if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise Problem("当前目录是另一仓库的子目录。")


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def safe_path(root, name):
    rel = PurePosixPath(name)
    if rel.is_absolute() or str(rel) != name or not rel.parts or any(
        item in {".", "..", ".git", ".private", ".gsd", ".planning", "xcuserdata"}
        for item in rel.parts
    ):
        raise Problem(f"路径不在候选范围：{name}")
    path = root
    for part in rel.parts:
        path = path / part
        if path.is_symlink():
            raise Problem(f"初始化路径包含符号链接：{name}")
        if path != root / rel and path.exists() and not path.is_dir():
            raise Problem(f"父路径不是目录：{name}")
    return path


def load_receipt(root):
    path = safe_path(root, ".project-init.json")
    try:
        data = json.loads(path.read_bytes())
    except FileNotFoundError as exc:
        raise Problem("缺少产品初始化记录。请在独立目标运行本地初始化。") from exc
    if not isinstance(data, dict) or data.get("schema") != 1 or not isinstance(data.get("source"), dict):
        raise Problem("产品初始化记录格式无效。")
    return data
