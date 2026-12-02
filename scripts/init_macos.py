"""macOS 资产转换。Core 不依赖 Xcode。"""
import json
import re
import unicodedata

from template_support import Problem, json_bytes


SCRIPTS = {"scripts/build-debug.sh", "scripts/run.sh", "scripts/verify.sh",
           "scripts/capture-screenshots.sh", "scripts/package-release.sh"}
FRAMEWORKS = {"AppKit", "SwiftUI", "XCTest", "Foundation", "Observation", "ServiceManagement", "Swift"}
TITLES = {
    "app.title": ("{}", "{}"),
    "app.about": ("About {}", "关于{}"),
    "app.settings": ("{} Settings", "{}设置"),
    "app.menu": ("{} Menu", "{}菜单"),
}


def changed(text, pattern, value, label):
    updated, count = re.subn(pattern, lambda _: value, text)
    if not count:
        raise Problem(f"缺少约定的 macOS 占位符：{label}")
    return updated


def generate(files, options, args):
    module = ("".join(word[0].upper() + word[1:] for word in options["slug"].split("-"))
              if args.app_module is None else args.app_module)
    if (not re.fullmatch(r"[A-Z][A-Za-z0-9]{0,47}", module) or module in FRAMEWORKS
            or module.endswith("Tests")):
        raise Problem("app-module 须为 48 字符以内、首字母大写的非框架标识符，且不能以 Tests 结尾。")
    bundle = f"com.example.{options['slug']}" if args.bundle_id is None else args.bundle_id
    if len(bundle) > 120 or not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*(?:\.[A-Za-z0-9][A-Za-z0-9-]*){2,}", bundle):
        raise Problem("bundle-id 须为合法的反向域名标识符。")
    minimum = "15.0" if args.min_macos is None else args.min_macos
    if not re.fullmatch(r"[1-9]\d?\.\d{1,2}", minimum) or int(minimum.split(".")[0]) < 15:
        raise Problem("min-macos 须为 15.0 或以上的主、次版本号。")
    version = "0.1.0" if args.version is None else args.version
    if not re.fullmatch(r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}", version):
        raise Problem("version 须为 X.Y.Z。")
    name = options["name"]
    chinese = name if args.name_zh is None else args.name_zh
    if (not chinese or chinese.strip() != chinese or len(chinese) > 100
            or any(unicodedata.category(char).startswith("C") for char in chinese)):
        raise Problem("中文显示名须为 1 至 100 个字符，且不含控制字符或首尾空格。")

    localization = json.loads(files["StarterApp/Localizable.xcstrings"][0])
    for key, (english_label, chinese_label) in TITLES.items():
        target = localization["strings"][key]["localizations"]
        target["en"]["stringUnit"]["value"] = english_label.format(name)
        target["zh-Hans"]["stringUnit"]["value"] = chinese_label.format(chinese)
    files["StarterApp/Localizable.xcstrings"] = (json_bytes(localization), 0o644)
    info = json.loads(files["StarterApp/InfoPlist.xcstrings"][0])
    display = info["strings"]["CFBundleDisplayName"]["localizations"]
    display["en"]["stringUnit"]["value"], display["zh-Hans"]["stringUnit"]["value"] = name, chinese
    files["StarterApp/InfoPlist.xcstrings"] = (json_bytes(info), 0o644)

    original = list(files.items())
    replacements = {}
    for path, (body, mode) in original:
        stack_path = path.startswith(("StarterApp/", "StarterAppTests/", "StarterApp.xcodeproj/"))
        selected = stack_path or path.startswith("docs/macos/") or path in SCRIPTS or path in {
            ".github/workflows/ci-macos.yml", "Config/App.xcconfig"
        }
        if not selected:
            continue
        new_path = path.replace("StarterApp", module) if stack_path else path
        if not path.endswith((".png", ".xcstrings")):
            text = body.decode("utf-8")
            text = re.sub(r"com\.example\.StarterApp|StarterApp",
                          lambda part: module if part[0] == "StarterApp" else bundle, text)
            if path == "StarterApp.xcodeproj/project.pbxproj":
                text = changed(text, r'INFOPLIST_KEY_CFBundleDisplayName = "Starter App";',
                               f'INFOPLIST_KEY_CFBundleDisplayName = {json.dumps(name, ensure_ascii=False)};',
                               path)
            if path == "Config/App.xcconfig":
                text = changed(text, r"(?m)^MACOSX_DEPLOYMENT_TARGET = 15\.0$",
                               f"MACOSX_DEPLOYMENT_TARGET = {minimum}", path)
                text = changed(text, r"(?m)^MARKETING_VERSION = 0\.1\.0$", f"MARKETING_VERSION = {version}", path)
            body = text.encode("utf-8")
        if new_path in replacements or (new_path in files and new_path != path):
            raise Problem(f"macOS 初始化路径冲突：{new_path}")
        del files[path]
        replacements[new_path] = (body, mode)
    files.update(replacements)
    return {"app_module": module, "bundle_id": bundle, "min_macos": minimum,
            "version": version, "name_zh": chinese}
