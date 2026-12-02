#!/usr/bin/env python3
"""从当前模板的提交生成独立产品。默认预览。"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import unicodedata

sys.dont_write_bytecode = True
from template_support import Problem, git, git_environment, json_bytes, load_receipt, repo_name, require_git_root, safe_path, verify_origin


def committed_files(source, requested_version=None):
    if (source / ".project-init.json").exists():
        raise Problem("请从模板源调用初始化脚本。")
    require_git_root(source)
    commit = git(source, "rev-parse", "--verify", "HEAD")
    tracked = {}
    for entry in git(source, "ls-tree", "-rz", "HEAD").strip("\0").split("\0"):
        header, _, name = entry.partition("\t")
        mode, kind, _ = header.split()
        tracked[name] = (mode, kind)

    def read(name):
        path = safe_path(source, name)
        mode, kind = tracked.get(name, ("", ""))
        if kind != "blob" or mode not in {"100644", "100755"} or not path.is_file():
            raise Problem(f"白名单文件须为已提交的普通文件：{name}")
        result = subprocess.run(
            ["git", "--no-replace-objects", "-C", str(source), "show", f"{commit}:{name}"],
            capture_output=True, check=True, env=git_environment(), timeout=30,
        )
        if result.stdout != path.read_bytes():
            raise Problem(f"请使用干净、已固化的模板候选：{name}")
        if bool(path.stat().st_mode & stat.S_IXUSR) != (mode == "100755"):
            raise Problem(f"模板文件的执行位不符：{name}")
        return result.stdout, int(mode[-3:], 8)

    core_names = read("TEMPLATE-CORE-FILES")[0].decode().splitlines()
    if "TEMPLATE-CORE-FILES" not in core_names or len(core_names) != len(set(core_names)):
        raise Problem("Core 白名单不完整或有重复路径。")
    macos = "TEMPLATE-MACOS-FILES" in tracked
    stack_names = read("TEMPLATE-MACOS-FILES")[0].decode().splitlines() if macos else []
    names = core_names + stack_names
    if len(names) != len(set(names)) or (macos and not {
        "TEMPLATE-MACOS-FILES", "TEMPLATE-FILES", "TEMPLATE-VERSION", "scripts/init_macos.py"
    } <= set(stack_names)):
        raise Problem("Stack 白名单不完整或有重复路径。")
    files = {name: read(name) for name in names}
    version = requested_version or git(source, "describe", "--tags", "--always")
    if requested_version:
        if not re.fullmatch(r"v[0-9][A-Za-z0-9._-]*", version):
            raise Problem("模板版本须为实际版本标签。")
        if git(source, "rev-parse", "--verify", f"refs/tags/{version}^{{commit}}") != commit:
            raise Problem("当前模板提交与指定版本不同。请使用对应的独立检出。")
    state = {"commit": commit, "version": version, "profile": "macos" if macos else "common",
             "roots": git(source, "rev-list", "--max-parents=0", commit).splitlines()}
    if macos:
        core = dict(line.split("=", 1) for line in files["TEMPLATE-VERSION"][0].decode().splitlines())
        if files["TEMPLATE-FILES"][0].decode().splitlines() != core_names:
            raise Problem("继承文件清单与 Core 白名单不一致。")
        state["core"] = {key: core[key] for key in ("commit", "version")}
    return files, state


def display_name(value):
    if not value or value.strip() != value or len(value) > 100 or any(
        unicodedata.category(char).startswith("C") for char in value
    ):
        raise Problem("显示名称须为 1 至 100 个字符，且不含控制字符或首尾空格。")
    return value


def atomic_new(path, body, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    tmp = Path(handle.name)
    try:
        with handle:
            handle.write(body)
            os.fchmod(handle.fileno(), mode)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(tmp, path)
        except FileExistsError:
            check_file(path, body, mode)
    finally:
        tmp.unlink(missing_ok=True)


def check_file(path, body, mode):
    if not path.exists():
        return False
    if (not path.is_file() or path.is_symlink() or path.read_bytes() != body
            or bool(path.stat().st_mode & stat.S_IXUSR) != bool(mode & stat.S_IXUSR)):
        raise Problem(f"保留现有文件，初始化冲突：{path}")
    return True


def git_state(target, repository, started, source):
    config = target / ".git"
    if not config.exists() and not config.is_symlink():
        for scope in ("--global", "--system"):
            inherited = git(target if target.exists() else target.parent if target.parent.exists() else Path.cwd(),
                            "config", scope, "--get", "core.hooksPath", absent=True)
            if inherited and inherited != ".githooks":
                raise Problem(f"{scope} 配置已有其他 core.hooksPath，请先整合。")
        return False, False, False
    require_git_root(target)
    history = set(git(target, "rev-list", "--all").splitlines())
    forbidden = {source["commit"], *source["roots"]}
    if "core" in source:
        forbidden.add(source["core"]["commit"])
    if history & forbidden or (history and not started):
        raise Problem("目标已有历史。请选择新的独立产品检出。")
    if not history and git(target, "symbolic-ref", "--short", "HEAD") != "main":
        raise Problem("未提交的目标仓库须从 main 开始。")
    hook_path = git(target, "config", "--get", "core.hooksPath", absent=True)
    hooks = config / "hooks"
    if hook_path not in {"", ".githooks"} or hooks.is_symlink() or (hooks.is_dir() and any(
        not entry.name.endswith(".sample") for entry in hooks.iterdir()
    )):
        raise Problem("发现旧 Hook。请先安全整合。")
    has_hook = git(target, "config", "--local", "--get", "core.hooksPath", absent=True) == ".githooks"
    has_origin = verify_origin(target, repository, required=False) if repository else False
    return True, has_hook, has_origin


def plan(source, target, args):
    if target == source or source in target.parents or target in source.parents:
        raise Problem("目标目录须独立于模板源。")
    if target.exists() and not target.is_dir():
        raise Problem("产品目标不是目录。")
    files, origin = committed_files(source, args.template_version)
    if args.profile and args.profile != origin["profile"]:
        raise Problem("选择的模板类型与当前检出不同。")
    name = display_name(args.name)
    slug = args.slug
    if not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", slug) or len(slug) > 48:
        raise Problem("slug 须为小写英文、数字及连接号，最长 48。")
    options = {"name": name, "slug": slug, "mode": args.mode,
               "repo": repo_name(args.repo) if args.repo is not None else None}
    marker = ".project-init.json"
    if safe_path(target, marker).exists():
        recorded = load_receipt(target)["project"].get("visibility")
    else:
        recorded = None
    visibility = args.visibility or recorded
    if visibility:
        options["visibility"] = visibility
    mac_flags = (args.app_module, args.bundle_id, args.min_macos, args.version, args.name_zh)
    if origin["profile"] == "macos":
        from init_macos import generate
        options.update(generate(files, options, args))
    elif any(value is not None for value in mac_flags):
        raise Problem("macOS 参数须从 macOS 模板使用。")

    readme = "README.md"
    previous = files[readme][0]
    first, separator, rest = previous.partition(b"\n")
    if first != "# AI Coding 项目模板".encode() or not separator:
        raise Problem("缺少约定的 README 标题占位符。")
    title = re.sub(r"([\\`*_{}\[\]<>#!|])", r"\\\1", name)
    files[readme] = (f"# {title}\n".encode() + rest, 0o644)
    if args.mode == "gsd":
        files["docs/GSD-START.md"] = (
            "# GSD 启动\n\n按 [GSD 指南](GSD.md)从空状态启动。先确定本项目的需求、范围和验收。\n".encode(), 0o644
        )

    sentinels = {"schema": 1, "source": origin, "project": options,
                 "files": {name: hashlib.sha256(body).hexdigest() for name, (body, _) in files.items()}}
    files = {marker: (json_bytes(sentinels), 0o644), **files}
    started = check_file(safe_path(target, marker), *files[marker])
    state = git_state(target, options["repo"], started, origin)
    local_visibility = git(target, "config", "--local", "--get-all", "template.visibility",
                           absent=True) if state[0] else ""
    if local_visibility and local_visibility != (visibility or "private"):
        raise Problem("本地公开审计配置与所选可见性不同，请核对目标。")
    visibility_ready = not visibility or local_visibility == visibility
    pending = [(name, body, mode) for name, (body, mode) in files.items()
               if not check_file(safe_path(target, name), body, mode)]
    return sentinels, (*state, visibility_ready), pending


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--repo")
    parser.add_argument("--profile", choices=("common", "macos"))
    parser.add_argument("--template-version", help="校验当前检出对应的模板版本标签")
    parser.add_argument("--visibility", choices=("private", "public"), help="记录新产品预期可见性")
    parser.add_argument("--mode", choices=("lightweight", "gsd"), default="lightweight")
    for flag in ("--app-module", "--bundle-id", "--min-macos", "--version", "--name-zh"):
        parser.add_argument(flag)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    selected = args.target.expanduser()
    try:
        if selected.is_symlink():
            raise Problem("产品目标不能是符号链接。")
        target = selected.resolve()
        receipt, state, pending = plan(source, target, args)
        created = []
        if args.apply:
            target.mkdir(parents=True, exist_ok=True)
            for name, body, bits in pending:
                atomic_new(safe_path(target, name), body, bits)
                created.append(name)
            ready, hook, origin = git_state(target, receipt["project"]["repo"], True, receipt["source"])
            if not ready:
                git(target, "init", "--template=", "--initial-branch=main")
            if not hook:
                git(target, "config", "--local", "core.hooksPath", ".githooks")
            if not state[3]:
                git(target, "config", "--local", "template.visibility", receipt["project"]["visibility"])
            if args.repo and not origin:
                git(target, "remote", "add", "origin", f"https://github.com/{args.repo}.git")
            _, state, pending = plan(source, target, args)
        verified = not pending and state[0] and state[1] and state[3] and (not args.repo or state[2])
        if (args.apply or args.verify) and not verified:
            raise Problem("初始化尚未完成。请用相同参数重跑。")
        print(json_bytes({"target": str(target), "source": receipt["source"], "project": receipt["project"],
                          "create": [item[0] for item in pending], "created": created, "git_ready": state[0],
                          "hook_ready": state[1], "origin_ready": state[2],
                          "visibility_ready": state[3], "verified": verified}).decode(), end="")
        return 0
    except (Problem, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"初始化停止：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
