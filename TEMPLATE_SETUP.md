# Instantiating This Template

Complete this checklist before the first release.

## Package

- [ ] Replace placeholder metadata in `pyproject.toml`.
- [ ] Create `src/<package_name>/` and enable setuptools package discovery.
- [ ] Set coverage source, ty include path, and the Click entry point if needed.
- [ ] Add `py.typed` when the package exposes typed public APIs.

## Documentation

- [ ] In `docs/conf.py`, replace the distribution name and set `html_baseurl`
      to `https://palewi.re/docs/<name>/`. Set the `Documentation` URL in
      `pyproject.toml` to match. Here and below, `<name>` is the repository name.
- [ ] Fill in `docs/index.md`: the title, the repository's one-line
      description, examples or screenshots, getting started and the links.
      Leave out status disclaimers. Then delete `linkcheck_ignore` from
      `docs/conf.py`.
- [ ] If the strict build cannot link a type from another library, add the
      library to `intersphinx_mapping`, or silence it with
      `nitpick_ignore_regex` in `docs/conf.py`.
- [ ] Keep `README.md` short and link it to the documentation site. Details
      belong in `docs/`.
- [ ] Turn on the API reference once the package exists: put its import name in
      `docs/api.md`, remove `"api.md"` from `exclude_patterns` in
      `docs/conf.py`, then add `api` to the toctree and the links list in
      `docs/index.md`. It finds new modules on its own.
- [ ] The default page layout has no sidebar. Set `palewire_navigation` to
      `"sidebar"` if the site grows to many pages.
- [ ] Run `make docs-check`.

## Publishing the documentation

The `Documentation` workflow uploads the site to
`s3://palewire-docs/<name>/` after each push to `main`, once these steps are
done. In the commands, replace `OWNER/REPO` with the repository.

- [ ] Look up how GitHub names this repository when it signs in to AWS. It
      differs between repositories, so do not copy it from another one:

      ```sh
      gh api repos/OWNER/REPO/actions/oidc/customization/sub
      ```

      Add `:environment:docs-production` to the end of the `sub_claim_prefix`
      value. The result is the "subject" used in the next step.

- [ ] In AWS IAM, create a role just for this repository. Its trust policy lets
      only this repository's `docs-production` environment use it (the AWS
      account needs GitHub's `token.actions.githubusercontent.com` identity
      provider):

      ```json
      {
        "Version": "2012-10-17",
        "Statement": [
          {
            "Effect": "Allow",
            "Principal": {
              "Federated": "arn:aws:iam::<account-id>:oidc-provider/token.actions.githubusercontent.com"
            },
            "Action": "sts:AssumeRoleWithWebIdentity",
            "Condition": {
              "StringEquals": {
                "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
                "token.actions.githubusercontent.com:sub": "<subject>"
              }
            }
          }
        ]
      }
      ```

      Its permissions reach only `palewire-docs/<name>/*`:

      ```json
      {
        "Version": "2012-10-17",
        "Statement": [
          {
            "Effect": "Allow",
            "Action": "s3:ListBucket",
            "Resource": "arn:aws:s3:::palewire-docs",
            "Condition": { "StringLike": { "s3:prefix": "<name>/*" } }
          },
          {
            "Effect": "Allow",
            "Action": ["s3:PutObject", "s3:PutObjectAcl", "s3:DeleteObject"],
            "Resource": "arn:aws:s3:::palewire-docs/<name>/*"
          }
        ]
      }
      ```

- [ ] Create the `docs-production` environment and limit it to `main`:

      ```sh
      gh api -X PUT repos/OWNER/REPO/environments/docs-production -F "deployment_branch_policy[protected_branches]=false" -F "deployment_branch_policy[custom_branch_policies]=true"
      ```

      ```sh
      gh api -X POST repos/OWNER/REPO/environments/docs-production/deployment-branch-policies -f name=main -f type=branch
      ```

- [ ] Add the two secrets to that environment. `DOCS_AWS_BUCKET` is
      `palewire-docs`. `DOCS_AWS_BASE_PATH` is the repository name alone, with
      no `/docs` in front and no slashes:

      ```sh
      gh secret set DOCS_AWS_BUCKET --repo OWNER/REPO --env docs-production --body palewire-docs
      ```

      ```sh
      gh secret set DOCS_AWS_BASE_PATH --repo OWNER/REPO --env docs-production --body "<name>"
      ```

- [ ] Add the repository variables: the bucket's region and the role's ARN,
      then the switch that turns publishing on.

      ```sh
      gh variable set DOCS_AWS_REGION --repo OWNER/REPO --body "<region>"
      ```

      ```sh
      gh variable set DOCS_AWS_ROLE_ARN --repo OWNER/REPO --body "<role-arn>"
      ```

      ```sh
      gh variable set DOCS_DEPLOY_ENABLED --repo OWNER/REPO --body true
      ```

- [ ] Publish the documentation:

      ```sh
      gh workflow run docs.yaml --repo OWNER/REPO --ref main
      ```

- [ ] Once that run succeeds, ask for the site's address:

      ```sh
      make docs-route
      ```

      This opens a pull request in `palewire/palewi.re` that adds `<name>` to
      `workers/reverse-proxy/sites.json`. Do not add the route in Cloudflare by
      hand: the next deploy may remove it. Running the command again is safe.

- [ ] Get the owner's approval, then merge that pull request. Merging deploys
      the route. Then open `https://palewi.re/docs/<name>/`.

      The command and the `palewi.re` checks expect a page at that address. If
      the site only has nested pages, make the pull request by hand instead: add
      `<name>` to `sites.json`, and name one page in `CHECK_PAGES` in that
      repository's `scripts/verify_docs_sites.py`.

## Context7

The root `context7.json` uses the current schema, indexes `docs/` and the
root-level README, and excludes the template's operational files. It omits
project metadata, branch names, versions, and usage rules so Context7 can infer
safe defaults without template-specific placeholders. Adjust its paths if the
project's user documentation lives elsewhere.

- [ ] Publish useful documentation, then [submit the public repository to
      Context7](https://context7.com/add-library).
- [ ] Claim ownership from the library's Context7 admin page. Add the generated
      `url` and `public_key` values to `context7.json`, push them to the default
      branch, and complete the claim.
- [ ] After claiming, use **Apply for Verification** on the admin page and
      provide the requested project and documentation details if the automatic
      quality check does not approve it.
- [ ] Rely on Context7's usage-based automatic refreshes, refresh manually after
      important releases, or enable `.github/workflows/context7-refresh.yml`.
      Once enabled with a `CONTEXT7_API_KEY` repository secret and the
      `CONTEXT7_REFRESH_ENABLED=true` repository variable, it refreshes after
      each default-branch push so moving documentation files or folders in
      `context7.json` does not silently disable automated refreshes.

## Continuous Integration

- [ ] Set the `PACKAGE_IMPORT_NAME` repository variable to the package import
      name. This enables wheel-import and coverage checks in CI.
- [ ] Configure required checks and review rules for the default branch.
- [ ] To let routine Dependabot updates merge by themselves, require both the `ci-ok`
      and `copilot-reviewed` checks on the default branch and turn on "Allow auto-merge" and "Allow
      squash merging". Leave a job out of `ci-ok`'s `needs` list and it will not
      block a merge.
- [ ] If your site deploys on push, list its workflows under `deploy-workflows` in
      `dependabot-automerge.yaml`. An automatic merge starts no push workflows, so
      each one also needs `workflow_dispatch`, limited to `main`.
- [ ] To hold every merge for a Copilot review, require the `copilot-reviewed`
      check, turn on "Require conversation resolution before merging", and add a
      ruleset that requests Copilot code review on each push. Copilot cannot
      read lock files, so lock-only changes pass at once with no review.
- [ ] Delete `.github/actions/copilot-reviewed/`, which the workflow reads from
      the template.
- [ ] Delete `.github/actions/dependabot-automerge/` and
      `tests/test_dependabot_automerge.py`. The workflow uses the template's copy
      of the rules, so a local copy would only go stale.
- [ ] Uncomment and edit `.github/CODEOWNERS` with your maintainers. A
      CODEOWNERS file only requests reviews. To make them required, turn on
      "Require review from Code Owners" under Settings > Branches (or in a
      ruleset). A read-only check of another project found it was not enabled
      and nobody had noticed.

## Release

- [ ] Review `RELEASING.md` and verify the PyPI publication configuration.
- [ ] Confirm `CHANGELOG.md` and issue/PR templates match the project workflow.
