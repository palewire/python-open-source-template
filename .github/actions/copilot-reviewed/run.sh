#!/usr/bin/env bash
# Pass only once Copilot has reviewed the latest commit of a pull request, or at
# once when it changes nothing but lock files, which Copilot cannot read.
# Needs: GH_TOKEN, REPO, NUMBER and HEAD_SHA.
# A review saying Copilot hit an error or a usage limit does not count. One
# saying there were no files it could review does, as with lock file changes.
set -euo pipefail

reviewed() {
  local count
  count=$(gh api --paginate "repos/$REPO/pulls/$NUMBER/reviews" --jq \
    ".[] | select(.user.login == \"copilot-pull-request-reviewer[bot]\" and .commit_id == \"$HEAD_SHA\")
      | select((.body // \"\") | test(\"^Copilot (encountered an error|was unable to review)\"; \"i\") | not) | .id")
  [ -n "$count" ]
}

# True only when the whole list of changed files was read and every file in it is
# a lock file that Copilot leaves out of reviews:
# https://docs.github.com/en/copilot/reference/review-excluded-files
# Anything unreadable or unexpected means a review is still needed.
only_lock_files() {
  local files pull head changed path
  files=$(gh api --paginate "repos/$REPO/pulls/$NUMBER/files" \
    --jq '.[] | [.filename, .previous_filename // empty] | @tsv') || return 1
  pull=$(gh api "repos/$REPO/pulls/$NUMBER" --jq '[.head.sha, .changed_files] | @tsv') || return 1
  IFS=$'\t' read -r head changed <<<"$pull"
  # One line per file. GitHub stops listing at 3,000 files, so count them.
  [ -n "$files" ] && [ "$head" = "$HEAD_SHA" ] && [ "$(wc -l <<<"$files")" -eq "$changed" ] || return 1
  # A renamed file has two names on its line, and both must be lock files.
  while IFS= read -r path; do
    case ${path##*/} in
      *.lock | go.sum | package-lock.json | Package.resolved) ;;
      *) return 1 ;;
    esac
  done < <(tr '\t' '\n' <<<"$files")
}

if only_lock_files; then
  echo "Only lock files changed. Copilot cannot read them, so no review is needed."
  exit 0
fi

if ! reviewed; then
  gh api -X POST "repos/$REPO/pulls/$NUMBER/requested_reviewers" \
    -f 'reviewers[]=copilot-pull-request-reviewer[bot]' >/dev/null ||
    echo "Could not ask for a review from here. Waiting for one anyway."
fi

for ((i = 0; i < ${WAIT_TRIES:-40}; i++)); do
  if reviewed; then
    echo "Copilot has reviewed $HEAD_SHA."
    exit 0
  fi
  sleep "${WAIT_SECONDS:-30}"
done
echo "No Copilot review of $HEAD_SHA. Request one, then re-run this check." >&2
exit 1
