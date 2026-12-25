#!/usr/bin/env bash
# Wait for a pull request to merge, then start the deploy workflows. A merge made
# by the workflow token starts no push workflows, but it may start these.
# Needs: GH_TOKEN, REPO, NUMBER, BASE, HEAD_SHA, DEFAULT_BRANCH and
# DEPLOY_WORKFLOWS. WAIT_MINUTES is optional.
set -euo pipefail

if [ "$BASE" != "$DEFAULT_BRANCH" ]; then
  echo "Deploys only run from $DEFAULT_BRANCH, and this pull request targets $BASE."
  exit 0
fi

wait_seconds=${WAIT_SECONDS:-30}
tries=${WAIT_TRIES:-$((${WAIT_MINUTES:-45} * 60 / wait_seconds))}
merged=false
for ((i = 0; i < tries; i++)); do
  # A failed look is not an answer, so try again.
  if pull=$(gh pr view "$NUMBER" --repo "$REPO" --json state,headRefOid,baseRefName,mergedBy,mergeCommit \
    --jq '[.state, .headRefOid, .baseRefName, .mergedBy.login // "-", .mergeCommit.oid // "-"] | @tsv'); then
    IFS=$'\t' read -r state head target merger commit <<<"$pull"
    if [ "$target" != "$BASE" ]; then
      echo "Now targets $target, not $BASE. Nothing to deploy from here."
      exit 0
    fi
    if [ "$head" != "$HEAD_SHA" ]; then
      echo "There is a newer commit. The run for that commit takes over."
      exit 0
    fi
    case $state in
      MERGED)
        merged=true
        break
        ;;
      CLOSED)
        echo "Closed without merging. Nothing to deploy."
        exit 0
        ;;
    esac
  fi
  sleep "$wait_seconds"
done

if [ "$merged" != true ]; then
  echo "::error::Not merged yet, so nothing was deployed. If it merges later, run these workflows by hand: $DEPLOY_WORKFLOWS"
  exit 1
fi

# Anyone else's merge starts the push workflows itself.
if [ "$merger" != "app/github-actions" ]; then
  echo "Merged by $merger. The push starts the deploys."
  exit 0
fi

# A started workflow runs the branch's newest commit, which may be past this
# pull request's merge commit, so look for runs of that one.
tip=$(gh api "repos/$REPO/commits/$BASE" --jq .sha)
failed=0
for workflow in $DEPLOY_WORKFLOWS; do
  runs=$(gh run list --repo "$REPO" --workflow "$workflow" --branch "$BASE" \
    --commit "$tip" --json event,conclusion \
    --jq '[.[] | select(.event == "push" or .event == "workflow_dispatch")
      | select(.conclusion != "failure" and .conclusion != "cancelled")] | length')
  if [ "$runs" != 0 ]; then
    echo "$workflow already has a run for $tip, which includes $commit."
  elif gh workflow run "$workflow" --repo "$REPO" --ref "$BASE"; then
    echo "Started $workflow."
  else
    echo "::error::Could not start $workflow. Run it by hand."
    failed=1
  fi
done
exit "$failed"
