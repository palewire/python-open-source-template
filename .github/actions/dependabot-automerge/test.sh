#!/usr/bin/env bash
# Run run.sh against a fake gh and check when it turns auto-merge on or off and
# when it starts a deploy.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

cat >"$tmp/gh" <<'EOF'
#!/usr/bin/env bash
echo "$*" >>"$LOG"
case "$*" in
  *pulls/7/commits*) printf 'dependabot[bot]\ttrue\n' ;;
  *rules/branches*) ;;
  *branches/main*) printf '%b\n' "$CHECK" ;;
  *autoMergeRequest*) echo "$WAS_ON" ;;
  *mergedBy*) printf '%b\n' "$PULL" ;;
  *"--json state"*) echo "${STATE:-OPEN}" ;;
  *commits/main*) echo def ;;
  "run list"*) echo "$RUNS" ;;
  "workflow run"*) exit "${DISPATCH_EXIT:-0}" ;;
esac
EOF
chmod +x "$tmp/gh"

export PATH="$tmp:$PATH" LOG="$tmp/log" REPO=o/r NUMBER=7 BASE=main HEAD_SHA=abc
export METADATA='[{"dependencyName":"a","updateType":"version-update:semver-patch","prevVersion":"1.0.0","newVersion":"1.0.1"}]'

# Arguments: the required check, whether auto-merge was on, the expected command.
expect() {
  : >"$LOG"
  CHECK=$1 WAS_ON=$2 bash "$here/run.sh" >/dev/null
  got=$(grep '^pr merge' "$LOG" || true)
  if [ "$got" != "$3" ]; then
    echo "check=$1 was_on=$2: expected '$3', got '$got'" >&2
    exit 1
  fi
}

expect 'ci-ok\ncopilot-reviewed' false "pr merge 7 --repo o/r --auto --squash --match-head-commit abc"
expect Build true "pr merge 7 --repo o/r --disable-auto"
expect Build false ""
# Arguments: what gh says about the pull request (state, head, base, who merged
# it and the merge commit), how many deploy runs the branch tip has, the expected exit code
# and the expected deploy command.
expect_deploy() {
  : >"$LOG"
  got=0
  PULL=$1 RUNS=$2 CHECK='ci-ok\ncopilot-reviewed' WAS_ON=true WAIT_TRIES=1 WAIT_SECONDS=0 \
    DEPLOY_WORKFLOWS=build.yaml DEFAULT_BRANCH=main bash "$here/run.sh" >/dev/null || got=$?
  ran=$(grep '^workflow run' "$LOG" || true)
  if [ "$got" != "$3" ] || [ "$ran" != "$4" ]; then
    echo "pull=$1 runs=$2: expected exit $3 and '$4', got $got and '$ran'" >&2
    exit 1
  fi
}

merged='MERGED\tabc\tmain\tapp/github-actions\tdef'
started="workflow run build.yaml --repo o/r --ref main"
expect_deploy "$merged" 0 0 "$started"
expect_deploy "$merged" 1 0 ""
expect_deploy 'MERGED\tabc\tmain\tpalewire\tdef' 0 0 ""
expect_deploy 'OPEN\tabc\tmain\t-\t-' 0 1 ""
expect_deploy 'MERGED\tabc\told\tapp/github-actions\tdef' 0 0 ""
expect_deploy 'CLOSED\tabc\tmain\t-\t-' 0 0 ""
expect_deploy 'MERGED\tnewer\tmain\tapp/github-actions\tdef' 0 0 ""
DISPATCH_EXIT=1 expect_deploy "$merged" 0 1 "$started"
echo "Auto-merge script: 11 cases passed."
