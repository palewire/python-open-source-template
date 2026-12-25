#!/usr/bin/env bash
# Run run.sh against a fake gh and check when it turns auto-merge on or off.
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
  "pr view"*) echo "$WAS_ON" ;;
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
echo "Auto-merge script: 3 cases passed."
