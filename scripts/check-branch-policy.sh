#!/bin/bash
set -euo pipefail
export LC_ALL=C

fail() {
  printf '::error::%s\n' "$1"
  exit 1
}

case "$PR_HEAD" in
  codex/*) fail "codex/ branches are local-only and cannot open pull requests." ;;
esac

case "$PR_BASE" in
  dev)
    case "$PR_HEAD" in
      feat/?*|fix/?*|docs/?*|refactor/?*|perf/?*|test/?*|chore/?*|hotfix/?*) exit 0 ;;
      *) fail "PRs into dev must come from a feat/, fix/, docs/, refactor/, perf/, test/, chore/, or hotfix/ branch." ;;
    esac
    ;;
  main)
    [[ "$PR_HEAD_REPOSITORY" == "$GITHUB_REPOSITORY" ]] ||
      fail "PRs into main must come from this repository."
    case "$PR_HEAD" in
      dev) exit 0 ;;
      hotfix/?*) ;;
      *) fail "PRs into main must come from dev or from a hotfix/ branch based on main." ;;
    esac
    ;;
  *) fail "Unexpected PR target." ;;
esac

[[ "$PR_HEAD_SHA" =~ ^[0-9a-f]{40}$ ]] || fail "Invalid PR head commit."

# Read only the target repository and keep credentials out of its URL, argv and config.
graph=$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/branch-policy.XXXXXXXX")
trap 'rm -rf -- "$graph"' EXIT
git -C "$graph" init --bare --quiet

if [[ -n "${BRANCH_POLICY_TOKEN:-}" ]]; then
  [[ "$GITHUB_SERVER_URL" == https://github.com ]] ||
    fail "Unexpected host for GitHub authentication."
  encoded=$(printf 'x-access-token:%s' "$BRANCH_POLICY_TOKEN" | base64 | tr -d '\r\n')
  unset BRANCH_POLICY_TOKEN
  export GIT_CONFIG_COUNT=1
  export GIT_CONFIG_KEY_0="http.https://github.com/.extraheader"
  export GIT_CONFIG_VALUE_0="AUTHORIZATION: basic $encoded"
fi
GIT_TERMINAL_PROMPT=0 git -C "$graph" fetch --quiet --no-tags --filter=tree:0 \
  "$GITHUB_SERVER_URL/$GITHUB_REPOSITORY.git" \
  'refs/heads/main:refs/policy/main' \
  'refs/heads/dev:refs/policy/dev' \
  "$PR_HEAD_SHA:refs/policy/head"
unset GIT_CONFIG_COUNT GIT_CONFIG_KEY_0 GIT_CONFIG_VALUE_0 encoded

git -C "$graph" merge-base --is-ancestor refs/policy/main refs/policy/head ||
  fail "A hotfix/ PR into main must include the current main tip."

# Excluding dev must not remove any commits beyond those already in main.
hotfix_commits=$(git -C "$graph" rev-list --count refs/policy/main..refs/policy/head)
hotfix_without_dev=$(git -C "$graph" rev-list --count refs/policy/head --not refs/policy/main refs/policy/dev)
[[ "$hotfix_commits" == "$hotfix_without_dev" ]] ||
  fail "A hotfix/ PR into main cannot include commits unique to dev."
