#!/bin/bash
set -euo pipefail
umask 077
root="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
language=system
appearance=system
scene=all
page=
output="$root/.private/screenshots"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --help)
      printf '用法：%s [--language system|en|zh-Hans] [--appearance system|light|dark]\n' "$0"
      printf '  [--scene all|main|settings|about|menu|gallery|gallery-plain] [--page forms|controls|states|dialogs|collections] [--output 目录]\n'
      exit 0 ;;
    --language|--appearance|--scene|--page|--output)
      [[ $# -ge 2 ]] || { printf '参数缺少值：%s\n' "$1" >&2; exit 2; }
      case "$1" in
        --language) language="$2" ;;
        --appearance) appearance="$2" ;;
        --scene) scene="$2" ;;
        --page) page="$2" ;;
        --output) output="$2" ;;
      esac
      shift 2 ;;
    *) printf '未知参数：%s\n' "$1" >&2; exit 2 ;;
  esac
done
case "$language" in system|en|zh-Hans) ;; *) printf '语言参数无效。\n' >&2; exit 2 ;; esac
case "$appearance" in system|light|dark) ;; *) printf '外观参数无效。\n' >&2; exit 2 ;; esac
case "$page" in ''|forms|controls|states|dialogs|collections) ;; *) printf 'Gallery 页面无效。\n' >&2; exit 2 ;; esac
case "$scene" in
  all) scenes=(main settings about menu gallery gallery-plain) ;;
  main|settings|about|menu|gallery|gallery-plain) scenes=("$scene") ;;
  *) printf '窗口参数无效。\n' >&2; exit 2 ;;
esac

app="$("$root/scripts/build-debug.sh")"
executable="$app/Contents/MacOS/StarterApp"
mkdir -p -- "$output"
output="$(cd -- "$output" && pwd -P)"
result="$(mktemp -d "$output/$language-$appearance.XXXXXXXX")"
pid=
stop_capture() {
  if [[ -n "$pid" ]]; then
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    pid=
  fi
}
trap stop_capture EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

open_panel() {
  # Only interact with the status item owned by this isolated application process.
  /usr/bin/osascript - "$1" <<'APPLESCRIPT'
on run argv
    set targetPID to (item 1 of argv) as integer
    tell application "System Events"
        repeat 30 times
            try
                set targetApp to first application process whose unix id is targetPID
                if frontmost of targetApp and (count of windows of targetApp is greater than 0) and (count of menu bars of targetApp is greater than 1) then
                    set statusBar to menu bar 2 of targetApp
                    if count of menu bar items of statusBar is 1 then
                        delay 0.4
                        click first menu bar item of statusBar
                        return
                    end if
                end if
            end try
            delay 0.2
        end repeat
    end tell
    error "无法打开截图进程的菜单栏项目。请核对桌面会话和辅助功能权限。"
end run
APPLESCRIPT
}

for target in "${scenes[@]}"; do
  receipt="$result/$target.json"
  "$executable" -ApplePersistenceIgnoreState YES \
    --capture-scene "$target" --capture-language "$language" --capture-appearance "$appearance" \
    --capture-page "$page" --capture-receipt "$receipt" >"$result/$target.log" 2>&1 &
  pid=$!
  if [[ "$target" == menu ]]; then
    open_panel "$pid"
  fi
  for ((attempt=0; attempt<60; attempt++)); do
    [[ -s "$receipt" ]] && break
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.2
  done
  if [[ ! -s "$receipt" ]]; then
    printf '未取得 %s 的窗口编号。日志：%s\n' "$target" "$result/$target.log" >&2
    exit 1
  fi
  window="$(jq -er --arg pid "$pid" --arg scene "$target" --arg lang "$language" --arg theme "$appearance" '
    select(.pid == $pid and .scene == $scene and ($lang == "system" or .language == $lang)
      and ($theme == "system" or .appearance == $theme))
    | .window | select(test("^[1-9][0-9]*$"))
  ' "$receipt")"
  captured=false
  for ((attempt=0; attempt<12; attempt++)); do
    if /usr/sbin/screencapture -r -x -o -l "$window" "$result/$target.png" 2>>"$result/$target.log" &&
       [[ -s "$result/$target.png" ]]; then
      captured=true
      break
    fi
    sleep 0.2
  done
  if [[ "$captured" != true ]]; then
    printf '无法截取 %s 的窗口。请核对桌面会话和屏幕录制权限。\n' "$target" >&2
    exit 1
  fi
  stop_capture
done
printf '%s\n' "$result"
