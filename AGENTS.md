# Agent Guide

This repository is a template for an open-source Python package. It provides
tooling, documentation, tests, and release automation, but intentionally does
not define a library package or its behavior.

## Repository Structure

- `pyproject.toml`: Package metadata and tool configuration.
- `tests/`: Tests for the library once it is added.
- `docs/`: Sphinx documentation source.
- `.github/workflows/`: Continuous integration, documentation, and release workflows.
- `Makefile`: Common development and verification commands.

Choose the library's package name, location, public API, and implementation
when adapting this template. Update the placeholder metadata and tool settings
in `pyproject.toml` at the same time.

## Project Setup

Before the first release, replace all placeholder package metadata in
`pyproject.toml`: name, description, author, keywords, URLs, license, and
development-status classifier. Set the status to match the package's actual
release maturity.

Use a `src/<package_name>/` layout for a new library. Enable the commented
setuptools package-discovery configuration, then set the coverage source and ty
include path to that package. If the project provides a Click CLI, uncomment
and update the example in `[project.scripts]`.

Keep only publishable, user-facing optional features in
`[project.optional-dependencies]`. Development, test, documentation, and
notebook tools belong in `[dependency-groups]`.

Keep tests serial until the independent test suite is large enough for parallel
workers to reduce wall-clock time. At that point, change CI to use
`make test-parallel`; use `make test-serial` when debugging shared-state tests.
Complete `TEMPLATE_SETUP.md` before the first release. Set
`PACKAGE_IMPORT_NAME` to enable CI package import and coverage checks.

### Bootstrap is safe to re-run

`make bootstrap` is safe to run again at any time: it keeps existing
`.env.worktree` settings and installs only what the lock file lists. Every step
it runs today is required, so a failure stops it. If you add an optional step
(browsers, language servers), run it last, print a clear note when it fails, and
carry on.

### Missing `.env` file

If your shell sets `UV_ENV_FILE=.env` but a fresh worktree has no `.env`, plain
`uv run` stops with "No environment file found". The `make` targets handle this:
they add `--no-env-file` only when the file uv would read is missing, so a file
you chose, such as `UV_ENV_FILE=.env.local`, is still used when it exists. For
other commands, use `make run ARGS="..."`. Never create or copy a `.env` just to
silence the error.

## Documentation

Document the package's public behavior in the Sphinx source under `docs/`.
Update it with every user-facing API or behavior change, and build it with
`make docs-check`. The same repository's documentation workflow builds the
site on pushes and pull requests, checks links weekly, and deploys only its
reviewed build artifact. To publish, follow "Publishing the documentation" in
`TEMPLATE_SETUP.md`. Keep `README.md` short and link it to the site.

To put a new site live at `https://palewi.re/docs/<name>/`, read and follow the
[add-docs-site skill](https://github.com/palewire/palewi.re/blob/main/.github/skills/add-docs-site/SKILL.md)
in `palewire/palewi.re`. Never add the route in Cloudflare by hand.

When instantiating the template, replace the distribution placeholder in
`docs/conf.py`, set `html_baseurl` to the production documentation URL, and
turn on the starter API reference in `docs/api.md`.
The `palewire` extension derives the canonical theme URL from `html_baseurl`
and provides the `wide` layout and `minimal` navigation presets; adjust those
settings only when the project needs a different presentation. For a brand-new,
simpler documentation project, `uvx sphinx-palewire-theme init` is an optional
shortcut, not a replacement for this template's richer configuration. Add
host-specific linkcheck exclusions only for documented, reproducibly unstable
URLs.

## Development Workflow

Install dependencies with:

```sh
make bootstrap
```

The bootstrap uses Git metadata to identify the primary checkout. In a linked
worktree, it can share the primary checkout's ignored `.env` and creates an
ignored `.env.worktree` with a stable `WORKTREE_ID`. Applications must
explicitly load dotenv files; when they do, `.env.worktree` should load after
`.env`.

Use these commands while making changes:

```sh
make check   # Fast, non-mutating lint, format, and type checks
make verify  # Full local CI suite: checks, tests, build, and docs
make test-serial  # Debug tests without parallel workers
make test-parallel  # Use for a large, independent test suite
```

Use `make fix` or `make format` only when changes to source files are
intended. `make hooks` may also modify files.

### Lint and type suppressions

`make check` includes `make suppression-check`. It lists every `# noqa`,
`# ty: ignore[...]` and `# type: ignore` comment in the Python files and
compares the list with `scripts/suppression_baseline.json`. It fails when a
suppression is new, or when the baseline lists one that is gone. It never
writes the baseline.

Never add a suppression just to make a check pass. Fix the code first. If a
suppression is truly needed, name the rule and write the reason after it, for
example `# noqa: S603 - fixed argument list`.

To remove entries after cleaning up, run
`uv run python scripts/check_suppression_inventory.py --write-baseline`.
To approve a new suppression, first get a reviewer to agree. Then run
`uv run python scripts/check_suppression_inventory.py --write-baseline --allow-growth`
and commit the baseline in the same pull request, so the diff shows the new
entry.

### Agent skills

Skills are short instruction files that an assistant loads for a particular
job. They live in `.github/skills/<name>/SKILL.md`, and this template ships
two examples: `code-review` and `work-safely`. Run `make link-skills` (also part
of `make bootstrap`) to link `.claude/skills` to that folder so Claude Code
finds them. It is safe to re-run, and it refuses to replace a real
`.claude/skills` folder.

To add a skill, create `.github/skills/<name>/SKILL.md` that starts with a
front matter block holding `name` (the same as the folder name) and
`description` (what it does and when to use it), then plain-language steps.
`tests/test_skills.py` checks this layout, and the Validate agent skills
workflow runs `gh skill publish .github/skills --dry-run`, which publishes
nothing.

## Generated files

This template has no command-line tool yet, so it has no generated file of this
kind. Once a project adds one, a generated file that lists every command and
its help text is very useful to agents. Name the make target that regenerates
it, never edit it by hand, and add a test that regenerates the file and fails
when the result differs, so it stays fresh. Add a worked example in `docs/` the
first time the template gains a command-line tool.

## Worktrees and Parallel Agents

Start new work from the remote copy of `main`. Fetch first, then branch from
`origin/main`, then set up the new worktree:

```sh
git fetch origin main
git worktree add -b my-branch ../my-repo-my-branch origin/main
cd ../my-repo-my-branch
make bootstrap
```

Never branch from local `main`. It goes stale quickly in any repository where
bots or several people merge all day, and a branch cut from it carries old code.

- Edit only the current checkout. Never modify the primary checkout or sibling
  worktrees.
- Avoid broad clean, reset, or delete operations. Do not stop services that may
  be shared with another checkout or agent.
- Do not run `git stash`, `git reset`, `git clean`, or `git checkout -- .` in a
  checkout that another session may be using. The stash list is shared by every
  worktree of a repository, so one agent stashing and popping can briefly
  remove everyone else's uncommitted edits. To set work aside, make a temporary
  WIP commit on your own branch.
- Edit files with the editor tools, not `sed -i`. On macOS, `sed -i` leaves
  backup files such as `file.py-E`. They show up as stray untracked files and
  can break packaging tests. For find-and-replace in a shell, use a tool such
  as `sd`, or a short Python script.
- Give each agent its own worktree.
- When you split work between agents, give each one a list of files it may
  change. Tell it to leave everything else alone, and to stop and report, not
  fix, anything outside its list.
- Agents that share one checkout must not commit. The coordinating session
  runs the checks and makes the commits. Agents that each have their own
  worktree commit on their own branch but do not push. The coordinating session
  brings the branches together (rebase them one on another, or cherry-pick),
  runs `make check` and the full tests on the combined result, and only then
  pushes.
- Coordinate ownership of conflict-prone files such as lockfiles, schemas,
  migrations, snapshots, and generated artifacts.
- Serialize or stack changes that update state which cannot be merged safely.
- Never hand-edit files declared as generated; use their generator.
- `pytest-xdist` runs tests in parallel, but it does not isolate external
  resources across worktrees. Give each worktree separate ports, databases,
  caches, containers, and similar resources when tests use them.

### Finish and clean up

After a pull request merges, remove its worktree and local branch.
`make prune-worktrees` lists what is safe to remove; add `ARGS=--apply` to
remove those, one question at a time. Keep only a handful of worktrees open at
once (about five), because each is a full copy with its own installed packages.
Never delete a worktree that has uncommitted or unpushed work.

After adding a library package, verify its wheel can be installed and imported:

```sh
make package-check PACKAGE=your_package_name
make coverage PACKAGE=your_package_name
```

## Changelog

For user-facing behavior, compatibility, or security changes, add a concise
entry under the appropriate `Unreleased` category in `CHANGELOG.md`. Do not
add entries for internal-only changes. Maintainers move entries into versioned
release sections.

## Releases

Follow `RELEASING.md` for the full checklist. The routine order is: merge the
approved release PR, confirm the exact version tag resolves to its merge
commit, obtain explicit approval for the tag-triggered package publication,
then create a public GitHub Release from that existing tag with concise
changelog-based notes. Verify that the release is neither a draft nor a
prerelease and that its tag still resolves to the expected commit. Agents may
prepare release notes and validate a release, but must not create tags,
releases, documentation deployments, or package publications without explicit
human approval.

## Change Guidelines

- Keep production code, tests, package configuration, and documentation aligned.
- Add tests for new library behavior under `tests/`.
- Write Google-style docstrings for every function, including private ones.
  Ruff checks the style and requires `Returns` and `Raises` sections when the
  code returns or raises. Also list every argument under `Args` and add an
  `Examples` section. Ruff cannot require `Examples`, but pytest runs them as
  doctests, so write them to pass (mark ones that cannot run with
  `# doctest: +SKIP`).
- Use the configured Ruff and ty checks; do not introduce duplicate tooling
  without a project need.
- Copy `.env.example` to `.env` or use `make bootstrap` in a linked worktree.
  Do not commit generated build output, virtual environments, `.env` files,
  `.env.worktree`, or credentials.

## Working on Notebooks with an Assistant

Notebooks live in `notebooks/`. An assistant can read, edit, and run cells in
an open JupyterLab notebook while the person watches the changes appear in
their browser tab. This relies on `jupyter-collaboration`, which is in the
`notebooks` dependency group. Each notebook is paired with a `.py` twin by
Jupytext (see `notebooks/jupytext.toml`) so reviewers get a readable diff.

Set this up once per person. The token is a secret: never commit it, and never
launch JupyterLab with an empty token.

```sh
make notebooks   # prints a generated JUPYTER_TOKEN and launches JupyterLab
claude mcp add jupyter -e JUPYTER_URL=http://localhost:8888 \
  -e JUPYTER_TOKEN="<token printed above>" -- uvx jupyter-mcp-server@latest
```

Working rules:

- Open the notebook in a JupyterLab tab before the assistant edits it.
- Edit a notebook only through the Jupyter tools. Never write to the `.ipynb`
  file directly: an open notebook is a live document, and a direct write can
  silently overwrite unsaved edits.
- Read or review code in the `.py` twin. After editing a twin, run
  `uv run --group notebooks jupytext --sync <notebook>.ipynb`.
- Saving in JupyterLab (Ctrl+S) writes the file and the twin to disk and makes
  the change visible to git.
- Restarting JupyterLab ends the running session and loses variables. Run the
  cells again from the top.
- Altair charts render only in JupyterLab; GitHub's preview shows a text
  placeholder. Also save a PNG of any chart that matters. Saving PNGs needs
  `vl-convert-python` 1.9.0 or newer.

### Keeping Notebooks Reproducible

- Keep notebooks thin. Move stable logic into the package and import it, so it
  can be tested and reused. Use notebooks for exploration, orchestration, and
  explanation.
- Before committing, restart the kernel and run all cells from the top to
  confirm the notebook still works in order.
- Seed random number generators so reruns give the same results.
- Install packages through the `notebooks` dependency group and `uv.lock`, not
  with `%pip install` or `!pip install` inside a cell.
- Load data and credentials from paths and environment variables. Never
  hard-code API keys or tokens in a cell, and never print them in output.

## Dependabot standard

Every palewire repository follows the same `.github/dependabot.yml` rules:

- One update entry for each package ecosystem the repository really uses,
  including manifests in subfolders. Use `uv` where `uv.lock` exists and `pip`
  for `Pipfile`, requirements files or `setup.py`. Add `npm` (pnpm too),
  `github-actions`, `docker` and others as needed.
- Schedule: weekly (Monday 06:00 UTC) if the repository has
  `.github/workflows/dependabot-automerge.yaml`, otherwise monthly.
- `cooldown` of 7 days.
- One group per ecosystem with `patterns: ["*"]` and `update-types: [minor, patch]`.
  Major updates are not grouped, so each gets its own pull request.
- An `ignore` rule needs a YAML comment that says why. Drop it when the reason is gone.
- Frozen repositories (CAL-ACCESS and California Civic Data) get security
  alerts only: `open-pull-requests-limit: 0` on every entry. Their existing
  ignores stay, because those projects are deliberately pinned.
- Maintenance-only sites, changed only when something needs fixing
  (`fivethirtyeightindex.com` and `moneyinpolitics.wtf`), get the same
  security-only settings. The `moneyinpolitics.wtf` dictionary still takes
  contributions.
- Notes-only or data-only repositories with no dependencies get no file.
- Leave out `target-branch` when it is the default branch.

`scripts/dependabot_standard.py` writes the expected file and reports drift:

```sh
uv run python -m scripts.dependabot_standard generate REPO   # print the expected file
uv run python -m scripts.dependabot_standard check           # all repos, exit 1 on drift
```
