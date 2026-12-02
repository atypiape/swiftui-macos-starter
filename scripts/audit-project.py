#!/usr/bin/env python3
"""审计候选文件、暂存区和可选的 Git 历史。"""
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

sys.dont_write_bytecode = True
from template_support import (PUBLIC_EMAIL, Problem, git, git_environment, load_receipt,
                              public_coauthors, public_git_identity, require_git_root)


PATTERNS = (
    ("token", rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|xox[baprs]-[A-Za-z0-9-]{15,}|AIza[A-Za-z0-9_-]{35})\b"),
    ("private-key", rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"),
    ("personal-path", rb"/(?:Users|Volumes|home)/[^/\s$<({]+/"
                      rb"|/(?:private/)?var/folders/[A-Za-z0-9_+-]+/[A-Za-z0-9_+-]+/"),
    ("private-endpoint", rb"https?://[A-Za-z0-9.-]+\.(?:internal|lan)(?:[:/]|\s|$)"),
    ("design-link", rb"https://(?:www\.)?figma\.com/(?:design|file|proto)/[A-Za-z0-9]+"),
)
CHECKS = tuple((name, re.compile(pattern)) for name, pattern in PATTERNS)
PRIVATE_PARTS = {".private", ".gsd", ".planning", "xcuserdata", "__pycache__",
                 "DerivedData", ".build", ".DS_Store", "AGENTS.local.md"}
PRIVATE_SUFFIXES = {".key", ".pem", ".p8", ".p12", ".mobileprovision", ".keystore", ".jks", ".dmg", ".xcresult"}


def prohibited(name):
    path = PurePosixPath(name)
    return (bool(PRIVATE_PARTS.intersection(path.parts)) or path.suffix.lower() in PRIVATE_SUFFIXES
            or (path.name.startswith(".env") and not path.name.endswith(".example"))
            or path.name.lower() in {"google-services.json", "googleservice-info.plist"})


def binary_git(root, *args):
    result = subprocess.run(["git", "--no-replace-objects", "-C", str(root), *args],
                            capture_output=True, env=git_environment(), timeout=60)
    if result.returncode:
        raise Problem(f"无法审计 Git 对象：{args[0]}。")
    return result.stdout


# 限定完整邮箱格式，避免将源码中的 Swift @ 属性或 Git 引用误判为邮箱。
EMAIL = re.compile(rb"(?<![\w.+-])[\w.+-]+(?:\[bot\])?@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
EXAMPLE = re.compile(rb"[\w.+-]+@example\.(?:com|org|net)", re.IGNORECASE)


def sensitive_values(content, public):
    for rule, pattern in CHECKS:
        if pattern.search(content):
            yield rule
    if public and any(not PUBLIC_EMAIL.fullmatch(match[0]) and not EXAMPLE.fullmatch(match[0])
                      and match[0] not in {b"git@github.com", b"git@ssh.github.com"}
                      for match in EMAIL.finditer(content)):
        yield "email"


def public_location(name):
    return "[已隐藏路径]" if any(sensitive_values(name.encode(), True)) else name


def audit_objects(root, refs, public, findings, scan_tree=None):
    if git(root, "rev-parse", "--is-shallow-repository") != "false":
        raise Problem("浅克隆无法审计完整可达历史。")
    roots = [git(root, "rev-parse", "--verify", "--end-of-options", ref) for ref in refs]
    if not roots:
        roots = git(root, "for-each-ref", "--format=%(objectname)").splitlines()
    if public:
        pending = set(roots)
        tags = set()
        while pending:
            oid = pending.pop()
            if oid in tags or git(root, "cat-file", "-t", oid) != "tag":
                continue
            tags.add(oid)
            headers, _, message = binary_git(root, "cat-file", "tag", oid).partition(b"\n\n")
            taggers = [line for line in headers.splitlines() if line.startswith(b"tagger ")]
            if len(taggers) != 1 or not public_git_identity(taggers[0]):
                findings.add(("history", oid, "tagger-email"))
            for rule in sensitive_values(message, True):
                findings.add(("history", oid, rule))
            pending.add(headers.splitlines()[0].split()[1].decode("ascii"))

    if not refs:
        head = git(root, "rev-parse", "--verify", "-q", "HEAD", absent=True)
        if head:
            roots.append(head)
    revisions = git(root, "rev-list", *roots, "--").splitlines() if roots else []
    seen = set()
    for oid in revisions:
        if public:
            headers, _, message = binary_git(root, "cat-file", "commit", oid).partition(b"\n\n")
            for role in ("author", "committer"):
                lines = [line for line in headers.splitlines() if line.startswith(role.encode() + b" ")]
                if len(lines) != 1 or not public_git_identity(lines[0]):
                    findings.add(("history", oid, role + "-email"))
            if not public_coauthors(message):
                findings.add(("history", oid, "co-authored-by-email"))
            for rule in sensitive_values(message, True):
                findings.add(("history", oid, rule))
        if scan_tree is None:
            continue
        for row in git(root, "ls-tree", "-rz", oid).strip("\0").split("\0"):
            if not row:
                continue
            header, name = row.split("\t", 1)
            mode, _, digest = header.split()
            if (digest, name) in seen:
                continue
            seen.add((digest, name))
            if mode not in {"100644", "100755"}:
                findings.add(("history", public_location(name), "non-regular-entry"))
            else:
                scan_tree("history", name, binary_git(root, "cat-file", "blob", digest))
    return revisions


def findings(root, history, public=False, refs=(), identities_only=False, effective=False, evidence=()):
    if identities_only:
        if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root:
            raise Problem("请选择产品工作树根目录。")
    else:
        require_git_root(root)
    alerts = set()
    numbers = {"worktree": 0, "index": 0, "history": 0, "commits": 0, "evidence": 0}

    def scan(where, name, content):
        numbers[where] += 1
        location = public_location(name)
        if where != "evidence" and prohibited(name):
            alerts.add((where, location, "private-file"))
        for rule in sensitive_values(content + b"\n" + name.encode(), public):
            alerts.add((where, location, rule))

    if effective:
        for role in ("author", "committer"):
            result = git(root, "var", f"GIT_{role.upper()}_IDENT")
            if not public_git_identity(result.encode()):
                alerts.add(("local-config", role, role + "-email"))

    if not identities_only:
        index = git(root, "ls-files", "--stage", "-z").strip("\0")
        for row in filter(None, index.split("\0")):
            details, name = row.split("\t", 1)
            mode, sha, stage = details.split()
            if mode not in {"100644", "100755"} or stage != "0":
                alerts.add(("index", public_location(name), "non-regular-entry"))
            else:
                scan("index", name, binary_git(root, "cat-file", "blob", sha))

        names = git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z").strip("\0")
        for name in sorted(set(filter(None, names.split("\0")))):
            path = root / name
            if path.is_symlink() or any((root / parent).is_symlink()
                                       for parent in PurePosixPath(name).parents if str(parent) != "."):
                alerts.add(("worktree", public_location(name), "symlink"))
            elif path.is_file():
                scan("worktree", name, path.read_bytes())

        if (root / ".project-init.json").exists():
            source = load_receipt(root)["source"]
            histories = {source["commit"], *source["roots"]}
            if "core" in source:
                histories.add(source["core"]["commit"])
            if histories & set(git(root, "rev-list", "--all").splitlines()):
                alerts.add(("history", ".project-init.json", "template-history"))

    if history or identities_only:
        revisions = audit_objects(root, refs, public, alerts, scan if not identities_only else None)
        numbers["commits"] = len(revisions)

    for index, path in enumerate(evidence, start=1):
        if path.is_symlink() or not path.exists():
            raise Problem("日志或已解包制品须为已存在的普通文件或目录。")
        for entry in sorted(path.rglob("*")) if path.is_dir() else [path]:
            location = f"证据 {index}/" + (entry.relative_to(path).as_posix() if path.is_dir() else entry.name)
            if entry.is_symlink():
                # 审计符号链接的公开目标，避免读取制品目录以外的文件。
                scan("evidence", location, str(entry.readlink()).encode())
            elif entry.is_file():
                scan("evidence", location, entry.read_bytes())
    return {"scanned": numbers, "issues": [dict(scope=scope, path=path, rule=rule)
                                          for scope, path, rule in sorted(alerts)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--history", action="store_true")
    parser.add_argument("--public", action="store_true", help="核验邮箱、提交与标签身份")
    parser.add_argument("--ref", action="append", default=[], help="审计指定本地引用及其全部可达历史，可重复")
    parser.add_argument("--identities-only", action="store_true", help="只检查历史身份和提交消息")
    parser.add_argument("--effective-identity", action="store_true", help="检查当前 Git 作者和提交者")
    parser.add_argument("--evidence", type=Path, action="append", default=[], help="检查日志或已解包制品")
    args = parser.parse_args()
    if args.identities_only and not args.ref:
        parser.error("--identities-only 须指定 --ref")
    try:
        result = findings(args.root.resolve(), args.history or bool(args.ref),
                          args.public or args.identities_only, args.ref,
                          args.identities_only, args.effective_identity, args.evidence)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return int(bool(result["issues"]))
    except Problem as exc:
        print(f"审计停止：{exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        print("审计停止：无法可靠读取 Git 对象、配置或文件。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
