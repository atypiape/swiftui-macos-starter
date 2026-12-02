#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
if [[ "${1:-}" == --stack-only ]]; then
  shift
else
  bash scripts/test.sh
fi
if [[ $# -ne 0 ]]; then
  printf '用法：%s [--stack-only]\n' "$0" >&2
  exit 2
fi
for script in scripts/build-debug.sh scripts/run.sh scripts/capture-screenshots.sh scripts/package-release.sh; do
  bash -n "$script"
done
plutil -lint StarterApp.xcodeproj/project.pbxproj
xmllint --noout StarterApp.xcodeproj/xcshareddata/xcschemes/StarterApp.xcscheme
xcodebuild -version
mkdir -p .private/build
result="$(mktemp -d "$PWD/.private/build/test-result.XXXXXXXX")"
xcodebuild -quiet -project StarterApp.xcodeproj -scheme StarterApp \
  -configuration Debug -destination "platform=macOS,arch=$(uname -m)" \
  -derivedDataPath .private/build/xctest -parallel-testing-enabled NO \
  -resultBundlePath "$result/StarterApp.xcresult" test
dmg="$(scripts/package-release.sh)"
(cd -- "$(dirname -- "$dmg")" && shasum -a 256 -c "$(basename -- "$dmg").sha256")
if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
  printf 'dmg=%s\n' "$dmg" >> "$GITHUB_OUTPUT"
fi
printf 'XCTest 结果：%s\nDMG：%s\n' "$result/StarterApp.xcresult" "$dmg"
