#!/usr/bin/env bash
# Pass only once Copilot has reviewed the latest commit of a pull request.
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
