#!/usr/bin/env bash
# Run run.sh against a fake gh that returns a chosen set of reviews.
set -euo pipefail

# The fake gh needs jq. GitHub's runners have it, so CI never skips.
if ! command -v jq >/dev/null; then
  if [ -n "${CI:-}" ]; then
    echo "jq is required to test the Copilot review check." >&2
    exit 1
  fi
  echo "Copilot review check: skipped, because jq is not installed."
  exit 0
fi

here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

cat >"$tmp/gh" <<'EOF'
#!/usr/bin/env bash
echo "$*" >>"$LOG"
case "$*" in
  *-X\ POST*) exit 0 ;;
  *) jq -r "${@: -1}" <<<"$REVIEWS" ;;
esac
EOF
chmod +x "$tmp/gh"

export PATH="$tmp:$PATH" LOG="$tmp/log" REPO=o/r NUMBER=7 HEAD_SHA=abc WAIT_TRIES=1 WAIT_SECONDS=0

review() {
  printf '[{"id":1,"commit_id":"%s","body":"%s","user":{"login":"%s"}}]' "$1" "$2" "${3:-copilot-pull-request-reviewer[bot]}"
}

# Arguments: the reviews, and the expected exit code.
expect() {
  got=0
  REVIEWS=$1 bash "$here/run.sh" >/dev/null 2>&1 || got=$?
  if [ "$got" != "$2" ]; then
    echo "reviews=$1: expected exit $2, got $got" >&2
    exit 1
  fi
}

expect "$(review abc 'Looks fine')" 0
expect "$(review abc "Copilot wasn't able to review any files")" 0
expect "$(review old 'Looks fine')" 1
expect "$(review abc 'Looks fine' someone)" 1
expect "$(review abc 'Copilot encountered an error and was unable to review')" 1
expect "$(review abc 'Copilot was unable to review: quota limit')" 1
expect "$(review abc 'The check rejects a notice saying Copilot was unable to review')" 0
expect "[]" 1
echo "Copilot review check: 8 cases passed."
