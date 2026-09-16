# Instantiating This Template

Complete this checklist before the first release.

## Package

- [ ] Replace placeholder metadata in `pyproject.toml`.
- [ ] Create `src/<package_name>/` and enable setuptools package discovery.
- [ ] Set coverage source, ty include path, and the Click entry point if needed.
- [ ] Add `py.typed` when the package exposes typed public APIs.

## Documentation

- [ ] Replace the distribution placeholder and set `html_baseurl` to the
      production documentation URL in `docs/conf.py`. The `palewire` extension
      derives the canonical theme URL from it and provides the `wide` layout and
      `sidebar` navigation presets, which you can adjust for the project.
- [ ] Add an autosummary-based API reference for public modules.
- [ ] Configure S3 deployment through the protected `docs-production`
      environment, AWS OIDC variables, and `DOCS_DEPLOY_ENABLED=true`.

## Context7

The root `context7.json` intentionally specifies only the current schema.
Context7 can then infer project metadata, follow the default branch, scan the
whole repository, and apply its built-in exclusions without template-specific
placeholders.

- [ ] Publish useful documentation, then [submit the public repository to
      Context7](https://context7.com/add-library).
- [ ] Claim ownership from the library's Context7 admin page. Add the generated
      `url` and `public_key` values to `context7.json`, push them to the default
      branch, and complete the claim.
- [ ] After claiming, use **Apply for Verification** on the admin page and
      provide the requested project and documentation details if the automatic
      quality check does not approve it.
- [ ] Rely on Context7's usage-based automatic refreshes, refresh manually after
      important releases, or enable `.github/workflows/context7-refresh.yml` by
      setting a `CONTEXT7_API_KEY` repository secret and the
      `CONTEXT7_REFRESH_ENABLED=true` repository variable.

## Continuous Integration

- [ ] Set the `PACKAGE_IMPORT_NAME` repository variable to the package import
      name. This enables wheel-import and coverage checks in CI.
- [ ] Configure required checks and review rules for the default branch.
- [ ] To let routine Dependabot updates merge by themselves, require both the `ci-ok`
      and `copilot-reviewed` checks on the default branch and turn on "Allow auto-merge" and "Allow
      squash merging". Leave a job out of `ci-ok`'s `needs` list and it will not
      block a merge.
- [ ] To hold every merge for a Copilot review, require the `copilot-reviewed`
      check, turn on "Require conversation resolution before merging", and add a
      ruleset that requests Copilot code review on each push. Copilot cannot
      read lock files, so lock-only changes pass with no real review.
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
