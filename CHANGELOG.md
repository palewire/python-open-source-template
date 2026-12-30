# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- `make docs-route` opens the pull request that puts a new documentation site
  live at `palewi.re/docs/`, replacing the manual Cloudflare step.
- Release checklist step to add a newly released package to your own package
  indexes.
- Add project-neutral Context7 configuration, opt-in index refresh automation,
  and setup guidance for generated projects.
- Add a starter API reference page that finds modules automatically, a starter
  home page outline and exact documentation publishing steps in
  `TEMPLATE_SETUP.md` ([#364]).

### Changed

- Use the `minimal` page layout by default in the documentation ([#364]).

### Fixed

- Upload documentation with `aws s3 sync` in place of an action built on
  Node 16, and fetch the full history so the version number is right ([#364]).
- Make the documentation `make` targets install the `docs` dependencies, and
  make `docs-check` rebuild every page ([#364]).
- Let the Copilot review check pass a lock-file-only change on macOS, where `wc`
  pads its count with spaces.
- Fix a suppression inventory test that failed on Mac file systems, which treat
  `env` and `ENV` as the same folder name.

### Removed

### Security

## [2.4.0] - 2026-12-02

### Added

- Add `make prune-worktrees` and `scripts/worktree_prune.py`, which list the
  worktrees that are safe to remove and remove them only after confirmation. The
  tool never touches a worktree with uncommitted, untracked or unpushed work
  ([#327]).
- Add `make run ARGS="..."` for running one-off commands ([#327]).
- Add a suppression ratchet. `scripts/check_suppression_inventory.py` records
  every `# noqa` and `# ty: ignore` comment in a baseline file and fails when the
  list grows, and `make suppression-check` runs it as part of `make check`.
  Growth needs an explicit `--allow-growth` flag and a reviewer's agreement
  ([#328]).
- Add shared agent skills in `.github/skills/` with two example skills,
  `code-review` and `work-safely`, a `make link-skills` target that
  `make bootstrap` runs, a workflow that checks the skills and a test for their
  layout ([#329]).
- Add `.github/copilot-instructions.md` and path-specific test instructions
  ([#329]).
- List agent instructions, skills and the suppression baseline in the
  `CODEOWNERS` example, and note in `TEMPLATE_SETUP.md` that code-owner review
  must be switched on in GitHub settings to be required ([#329]).
- Document in `AGENTS.md` how to start new worktrees from `origin/main`, the
  rules for agents that share a checkout, how to finish and clean up worktrees,
  that `make bootstrap` is safe to re-run, and how generated files stay fresh
  ([#326], [#327]).
- Add a "Type checking with ty" section to `CONTRIBUTING.md` ([#325]).

### Changed

- Upgrade ty from 0.0.104 to 1.0.0 ([#325]).
- Run `uv` with `--no-env-file` in `make` targets only when the env file it
  would read is missing, so a fresh worktree runs `make check` without extra
  flags and a file chosen with `UV_ENV_FILE` is still used when it exists
  ([#327]).
- Declare `click` as a development dependency ([#328]).
- Update the CodeQL, `setup-uv` and OpenSSF Scorecard actions ([#312]).
- Update the `vl-convert-python` requirement to `>=1.9.0.post1` ([#313]).

## [2.3.0] - 2026-11-16

### Added

- Check docstrings with Ruff's Google-style rules, require `Returns`, `Yields`
  and `Raises` sections where the code needs them, and run docstring examples
  as tests. `AGENTS.md` documents the convention ([#310]).

### Changed

- Rename the `_notebooks/` folder to `notebooks/`, the more common convention
  ([#300]).
- Update locked dependencies, including ty, Ruff, tornado and soupsieve, and
  move the Ruff pre-commit hook to match the locked version ([#301], [#302],
  [#306]).
- Bump the uv pin in the documentation and deployment workflows and align the
  CodeQL upload pins ([#307]).

### Fixed

- Rename five ty rules in `pyproject.toml` that newer ty versions renamed, so
  `make check` no longer fails with warnings ([#306]).

## [2.2.0] - 2026-11-05

### Added

- Add JupyterLab live collaboration with an AI assistant: the `notebooks`
  dependency group now includes `jupyter-collaboration`, `jupytext` and
  `vl-convert-python`, notebooks are paired with `.py` files, `make notebooks`
  launches JupyterLab with a generated token, and `AGENTS.md` documents the
  setup and notebook reproducibility practices ([#297]).

### Changed

- Update all locked dependencies and the Ruff pre-commit hook to their latest
  releases ([#298]).

### Fixed

- Include the Jupytext configuration in the source distribution so
  `make manifest-check` passes ([#298]).

### Removed

### Security

## [2.1.1] - 2026-08-25

### Added

### Changed

- Enable the Palewire Sphinx extension defaults in the template and document
  its `html_baseurl` configuration ([#278]).

### Fixed

### Removed

### Security

## [2.1.0] - 2026-08-23

### Added

- Add a development container for a consistent, ready-to-use environment
  ([#267]).
- Add repository quality checks, including manifest validation, dependency
  checks, workflow auditing, and OpenSSF Scorecard scanning ([#268], [#269],
  [#270]).
- Add an environment file template and an idempotent `make bootstrap` command
  that safely prepares primary checkouts and Git worktrees ([#271], [#273]).

### Changed

- Replace PyPI API tokens with trusted publishing and update GitHub Actions to
  supported versions, while skipping publication until a real package is
  configured ([#261], [#262]).
- Expand Ruff and ty checks, streamline pre-commit hooks, and improve the
  default pytest configuration ([#263], [#264], [#265], [#266]).
- Document the required checks and approvals for post-merge GitHub releases
  ([#272]).

### Fixed

### Removed

### Security

[Unreleased]: https://github.com/palewire/python-open-source-template/compare/2.4.0...HEAD
[2.4.0]: https://github.com/palewire/python-open-source-template/compare/2.3.0...2.4.0
[2.3.0]: https://github.com/palewire/python-open-source-template/compare/2.2.0...2.3.0
[2.2.0]: https://github.com/palewire/python-open-source-template/compare/2.1.2...2.2.0
[2.1.1]: https://github.com/palewire/python-open-source-template/compare/2.1.0...2.1.1
[2.1.0]: https://github.com/palewire/python-open-source-template/compare/2.0.0...2.1.0
[#261]: https://github.com/palewire/python-open-source-template/pull/261
[#262]: https://github.com/palewire/python-open-source-template/pull/262
[#263]: https://github.com/palewire/python-open-source-template/pull/263
[#264]: https://github.com/palewire/python-open-source-template/pull/264
[#265]: https://github.com/palewire/python-open-source-template/pull/265
[#266]: https://github.com/palewire/python-open-source-template/pull/266
[#267]: https://github.com/palewire/python-open-source-template/pull/267
[#268]: https://github.com/palewire/python-open-source-template/pull/268
[#269]: https://github.com/palewire/python-open-source-template/pull/269
[#270]: https://github.com/palewire/python-open-source-template/pull/270
[#271]: https://github.com/palewire/python-open-source-template/pull/271
[#272]: https://github.com/palewire/python-open-source-template/pull/272
[#273]: https://github.com/palewire/python-open-source-template/pull/273
[#278]: https://github.com/palewire/python-open-source-template/pull/278
[#297]: https://github.com/palewire/python-open-source-template/pull/297
[#298]: https://github.com/palewire/python-open-source-template/pull/298
[#300]: https://github.com/palewire/python-open-source-template/pull/300
[#301]: https://github.com/palewire/python-open-source-template/pull/301
[#302]: https://github.com/palewire/python-open-source-template/pull/302
[#306]: https://github.com/palewire/python-open-source-template/pull/306
[#307]: https://github.com/palewire/python-open-source-template/pull/307
[#310]: https://github.com/palewire/python-open-source-template/pull/310
[#312]: https://github.com/palewire/python-open-source-template/pull/312
[#313]: https://github.com/palewire/python-open-source-template/pull/313
[#325]: https://github.com/palewire/python-open-source-template/pull/325
[#326]: https://github.com/palewire/python-open-source-template/pull/326
[#327]: https://github.com/palewire/python-open-source-template/pull/327
[#328]: https://github.com/palewire/python-open-source-template/pull/328
[#329]: https://github.com/palewire/python-open-source-template/pull/329
[#364]: https://github.com/palewire/python-open-source-template/issues/364
