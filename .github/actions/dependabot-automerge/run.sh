#!/usr/bin/env bash
# Turn GitHub's auto-merge on or off for one Dependabot pull request, then start
# the deploy workflows once it merges.
# Needs: GH_TOKEN, REPO, NUMBER, BASE, HEAD_SHA and METADATA.
# For deploys: DEPLOY_WORKFLOWS, DEFAULT_BRANCH and WAIT_MINUTES.
set -euo pipefail

COMMITS=$(gh api --paginate "repos/$REPO/pulls/$NUMBER/commits" \
  --jq '.[] | [.author.login // "unknown", .commit.verification.verified] | @tsv')
# Required checks can come from a branch protection rule or from a ruleset.
classic=$(gh api "repos/$REPO/branches/$BASE" \
  --jq '.protection.required_status_checks.contexts[]?')
rulesets=$(gh api "repos/$REPO/rules/branches/$BASE" \
  --jq '.[] | select(.type == "required_status_checks") | .parameters.required_status_checks[].context')
REQUIRED_CHECKS=$(printf '%s\n%s\n' "$classic" "$rulesets")
export COMMITS REQUIRED_CHECKS

if python3 -I "$(dirname "$0")/rules.py"; then
  # A re-run of this job can find the pull request merged already.
  if [ "$(gh pr view "$NUMBER" --repo "$REPO" --json state --jq .state)" != MERGED ]; then
    gh pr merge "$NUMBER" --repo "$REPO" --auto --squash --match-head-commit "$HEAD_SHA"
    echo "Auto-merge is on."
  fi
  if [ -n "${DEPLOY_WORKFLOWS:-}" ]; then
    bash "$(dirname "$0")/deploy.sh"
  fi
else
  enabled=$(gh pr view "$NUMBER" --repo "$REPO" --json autoMergeRequest --jq '.autoMergeRequest != null')
  if [ "$enabled" = "true" ]; then
    gh pr merge "$NUMBER" --repo "$REPO" --disable-auto
    echo "Auto-merge is off."
  fi
fi
