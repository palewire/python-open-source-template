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
  *pulls/7/files*) [ "$FILES" != unreadable ] && jq -r "${@: -1}" <<<"$FILES" ;;
  *pulls/7/reviews*) jq -r "${@: -1}" <<<"$REVIEWS" ;;
  *) jq -r "${@: -1}" <<<"$PULL" ;;
esac
EOF
chmod +x "$tmp/gh"

export PATH="$tmp:$PATH" LOG="$tmp/log" REPO=o/r NUMBER=7 HEAD_SHA=abc WAIT_TRIES=1 WAIT_SECONDS=0
export FILES='[{"filename":"src/a.py"}]' PULL='{"head":{"sha":"abc"},"changed_files":1}'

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
# Arguments: the changed files (one JSON list per page), how many files GitHub
# says changed, the expected exit code and, optionally, the head commit. No
# review exists, so only the lock file rule can pass.
expect_files() {
  got=0
  FILES=$1 PULL="{\"head\":{\"sha\":\"${4:-abc}\"},\"changed_files\":$2}" REVIEWS='[]' \
    bash "$here/run.sh" >/dev/null 2>&1 || got=$?
  if [ "$got" != "$3" ]; then
    echo "files=$1 count=$2 head=${4:-abc}: expected exit $3, got $got" >&2
    exit 1
  fi
}

file() {
  printf '{"filename":"%s"}' "$1"
}

expect_files "[$(file uv.lock)]" 1 0
expect_files "[$(file web/package-lock.json),$(file go.sum)]" 2 0
expect_files "[$(file uv.lock)][$(file yarn.lock)]" 2 0
expect_files "[$(file package-lock.json),$(file package.json)]" 2 1
expect_files "[$(file uv.lock)][$(file src/a.py)]" 2 1
expect_files "[$(file uv.lock.py)]" 1 1
expect_files '[{"filename":"uv.lock","previous_filename":"src/a.py"}]' 1 1
expect_files "[]" 0 1
expect_files unreadable 1 1
expect_files "[$(file uv.lock)]" 2 1
expect_files "[$(file uv.lock)]" 1 1 newer
echo "Copilot review check: 19 cases passed."
