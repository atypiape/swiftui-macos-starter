#!/bin/bash
set -euo pipefail

repo_root="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
output_root="$repo_root/.private/build/release"
output_dir=
mount_point=
version_pattern='^[0-9]+(\.[0-9]+){0,2}$'
requested_version=
signing=adhoc
if [[ "${1:-}" == --developer-id ]]; then
  signing=developer-id
  shift
  : "${STARTER_SIGN_IDENTITY:?请设置 Developer ID Application 证书名称}"
  : "${STARTER_NOTARY_PROFILE:?请设置 notarytool 钥匙串配置名}"
fi

if [[ "$#" -gt 1 ]]; then
  printf '用法：%s [--developer-id] [版本号]\n示例：%s v0.1.1\n' "$0" "$0" >&2
  exit 2
fi

if [[ "$#" -eq 1 ]]; then
  requested_version="${1#v}"
  if [[ ! "$requested_version" =~ $version_pattern ]]; then
    printf '版本号须为一至三段数字，可带 v 前缀（例如 v0.1.1）。\n' >&2
    exit 2
  fi
fi

requested_build="${STARTER_BUILD_NUMBER:-}"
set --
if [[ -n "$requested_build" ]]; then
  [[ "$requested_build" =~ ^[1-9][0-9]*$ ]] || { printf '构建号必须为正整数。\n' >&2; exit 2; }
  set -- "CURRENT_PROJECT_VERSION=$requested_build"
fi
if [[ -n "$requested_version" ]]; then
  set -- "$@" "MARKETING_VERSION=$requested_version"
fi

if ! xcodebuild -version >/dev/null; then
  printf '请安装完整的 Xcode，并将它设为当前开发工具。\n' >&2
  exit 1
fi

mkdir -p "$output_root"
work_dir="$(mktemp -d "$output_root/.package.XXXXXXXX")"

run_hdiutil() {
  local operation="$1" output status
  printf '正在执行 hdiutil %s…\n' "$operation" >&2
  # Capture normal output without hiding the diagnostics on failure.
  output="$(hdiutil "$@" 2>&1)" || {
    status=$?
    printf 'hdiutil %s 失败（退出码 %d）。\n' "$operation" "$status" >&2
    if [[ -n "$output" ]]; then
      printf '%s\n' "$output" >&2
    fi
    return "$status"
  }
}

cleanup() {
  local status=$?
  # 挂载期间收到信号也先卸载。未挂载时，验证目录和临时目录在同一个设备上。
  if [[ -n "$mount_point" && "$(stat -f '%d' "$mount_point")" != "$(stat -f '%d' "$work_dir")" ]] &&
    ! run_hdiutil detach "$mount_point"; then
    printf '无法卸载验证用 DMG，已保留临时目录：%s\n' "$work_dir" >&2
    exit 1
  fi
  rm -R -- "$work_dir"
  if [[ "$status" -ne 0 && -n "$output_dir" ]]; then
    rm -R -- "$output_dir"
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

printf '正在构建 StarterApp Release（Apple Silicon 和 Intel）…\n' >&2
xcodebuild -quiet \
  -project "$repo_root/StarterApp.xcodeproj" \
  -scheme StarterApp \
  -configuration Release \
  -destination 'generic/platform=macOS' \
  -derivedDataPath "$work_dir/DerivedData" \
  'ARCHS=arm64 x86_64' ONLY_ACTIVE_ARCH=NO 'CODE_SIGN_IDENTITY=-' \
  DEPLOYMENT_POSTPROCESSING=YES STRIP_INSTALLED_PRODUCT=YES STRIP_STYLE=debugging STRIP_SWIFT_SYMBOLS=NO \
  "$@" build >&2

app="$work_dir/DerivedData/Build/Products/Release/StarterApp.app"
version="$(/usr/libexec/PlistBuddy -c 'Print CFBundleShortVersionString' "$app/Contents/Info.plist")"
build="$(/usr/libexec/PlistBuddy -c 'Print CFBundleVersion' "$app/Contents/Info.plist")"
if [[ ! "$version" =~ $version_pattern ]]; then
  printf 'App 的版本号无效（%s）。\n' "$version" >&2
  exit 1
fi
if [[ ! "$build" =~ ^[1-9][0-9]*$ || ( -n "$requested_build" && "$build" != "$requested_build" ) ||
      ( -n "$requested_version" && "$version" != "$requested_version" ) ]]; then
  printf 'App 的版本号或构建号与预期不符（实际为 %s，构建 %s）。\n' "$version" "$build" >&2
  exit 1
fi

verify_packaged_app() {
  local packaged_app="$1" executable architectures arch signature status
  codesign --verify --deep --strict --all-architectures "$packaged_app" || return 1

  executable="Contents/MacOS/StarterApp"
  if LC_ALL=C grep -aE 'UI Gallery|--capture-scene|DebugCapture|GalleryView' "$packaged_app/$executable" >/dev/null ||
     [[ -n "$(find "$packaged_app/Contents" -iname '*gallery*' -print -quit)" ]]; then
    printf 'Release 包含 Debug Gallery 或截图入口。\n' >&2
    return 1
  fi
  if [[ -e "$packaged_app/Contents/Helpers" ]]; then
    printf '模板 Release 包内出现额外的 helper。\n' >&2
    return 1
  fi
  architectures="$(lipo -archs "$packaged_app/$executable")" || return 1
  case "$architectures" in
    'arm64 x86_64'|'x86_64 arm64') ;;
    *)
      printf '%s 缺少预期的双架构支持：%s\n' "$executable" "$architectures" >&2
      return 1
      ;;
  esac
  for arch in arm64 x86_64; do
    signature="$(codesign --display --verbose=2 --arch "$arch" "$packaged_app/$executable" 2>&1)" || {
      status=$?
      printf '无法读取 %s (%s) 的签名（codesign 退出码 %d）。\n' "$executable" "$arch" "$status" >&2
      if [[ -n "$signature" ]]; then
        printf '%s\n' "$signature" >&2
      fi
      return 1
    }
    if [[ "$signing" == adhoc ]]; then
      grep -qxF 'Signature=adhoc' <<< "$signature" || return 1
    else
      grep -q '^Authority=Developer ID Application:' <<< "$signature" || return 1
    fi
  done
  # 直接扫描二进制字节，覆盖 fat Mach-O 的两个切片及字符串表。
  if ! /usr/bin/perl -e '
    my ($file, @prefixes) = @ARGV;
    open my $input, "<:raw", $file or die "Cannot read Mach-O: $!\n";
    local $/;
    my $bytes = <$input>;
    die "Empty Mach-O\n" unless defined $bytes && length $bytes;
    for my $prefix (@prefixes) {
      exit 1 if index($bytes, $prefix) >= 0;
    }
    exit($bytes =~ m{/(?:Users|Volumes|home|(?:private/)?var/(?:folders|tmp)|(?:private/)?tmp)/[^/\x00\s]} ? 1 : 0);
  ' "$packaged_app/$executable" "$repo_root/" "$work_dir/"; then
    printf '%s 未通过构建机路径检查。\n' "$executable" >&2
    return 1
  fi
  printf '已核对 %s 的双架构、签名、构建机路径及 Release 隔离。\n' "${executable##*/}" >&2
}

if [[ "$signing" == developer-id ]]; then
  codesign --force --timestamp --options runtime --sign "$STARTER_SIGN_IDENTITY" "$app" >&2
fi

stage="$work_dir/stage"
mkdir "$stage"
ditto "$app" "$stage/StarterApp.app"
ln -s /Applications "$stage/Applications"

dmg="StarterApp-v$version-macOS-universal.dmg"
run_hdiutil create -srcfolder "$stage" -volname StarterApp \
  -fs 'HFS+' -format UDZO "$work_dir/$dmg"
if [[ "$signing" == developer-id ]]; then
  xcrun notarytool submit "$work_dir/$dmg" --keychain-profile "$STARTER_NOTARY_PROFILE" --wait >&2
  xcrun stapler staple "$work_dir/$dmg" >&2
  xcrun stapler validate "$work_dir/$dmg" >&2
fi
run_hdiutil verify "$work_dir/$dmg"
mkdir "$work_dir/mount"
mount_point="$work_dir/mount"
run_hdiutil attach -readonly -nobrowse -noautoopen -mountpoint "$mount_point" "$work_dir/$dmg"
printf '正在检查 DMG 内容、签名、架构及构建机路径…\n' >&2
if [[ ! -d "$mount_point/StarterApp.app" || -L "$mount_point/StarterApp.app" ||
      ! -L "$mount_point/Applications" || "$(readlink "$mount_point/Applications")" != /Applications ]]; then
  printf 'DMG 缺少预期的应用或 Applications 安装链接。\n' >&2
  exit 1
fi
verify_packaged_app "$mount_point/StarterApp.app"
run_hdiutil detach "$mount_point"
mount_point=
printf '正在生成 DMG 的 SHA-256 校验文件…\n' >&2
(
  cd "$work_dir"
  shasum -a 256 "$dmg" > "$dmg.sha256"
)

output_dir="$(mktemp -d "$output_root/v$version-build$build.XXXXXXXX")"
mv "$work_dir/$dmg" "$work_dir/$dmg.sha256" "$output_dir/"
printf '打包完成（v%s，构建 %s）\n' "$version" "$build" >&2
printf '%s\n' "$output_dir/$dmg"
