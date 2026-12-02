# Contributing

Clone the repository. Move into the directory on your terminal.

Prepare the checkout and install dependencies for development.

```sh
make bootstrap
```

The command can be run in either the primary checkout or a linked worktree.
See the [README](README.md) for its environment-file behavior.

Install pre-commit to run a battery of automatic quick fixes against your work.

```sh
uv run pre-commit install
```

Run the fast, non-mutating checks.

```sh
make check
```

Run the complete local verification suite before opening a pull request.

```sh
make verify
```

Before releasing, customize the package metadata in `pyproject.toml` and follow
the [release checklist](RELEASING.md).

## Type checking with ty

The template pins ty 1.0.0 in `uv.lock`. The pre-commit hook runs the copy
installed by uv, so the lockfile is the only place the version lives. Run the
check with `make type-check`. Version 1.0 is stricter than the 0.0.x releases,
so a project that grows from this template may meet these reports:

- Rule names in `[tool.ty.rules]` must exist. ty warns about a name it does not
  know, so fix the spelling or delete the line.
- Remove any `# ty: ignore[...]` comment that is no longer needed. The
  `unused-ignore-comment` rule reports them.
- A function decorated with `@contextmanager` should be annotated as
  returning `Generator[...]` from `collections.abc`, not `Iterator[...]`.
- A subclass should not change the type of a variable it inherits from its
  parent class.
- A `dict[str, object]` of extra keyword arguments passed on with `**` to a typed
  call is rejected. Annotate it as `dict[str, Any]` instead.
- The `ty_extensions` helpers `is_subtype_of` and `TypeOf` no longer exist.
  Write plain typed function calls in tests instead.

## Notebooks

Notebooks live in `notebooks/` and are paired with `.py` files by Jupytext.
Run `make notebooks` to launch JupyterLab with live collaboration enabled. See
`AGENTS.md` for how to connect an AI assistant to an open notebook.

## Documentation

The repository includes a ready-to-serve documentation site managed by Python's [Sphinx](https://www.sphinx-doc.org/en/master/) framework.

The configuration is stored in the `docs` directory. The default settings in `docs/conf.py` include several common Sphinx extensions. The documentation is written in [Markdown](https://en.wikipedia.org/wiki/Markdown) files stored within the directory. If you plan to publish documentation, you should started by editing `docs/index.md` and go from there. You can learn more about the options to available in the [MyST](https://myst-parser.readthedocs.io/en/latest/intro.html) guide to writing Markdown in Sphinx.

To build the documentation as a bundle of HTML files, run the following command:

```zsh
make build-docs
```

You can launch a preview site with the following command:

```zsh
make serve-docs
```

The documentation site is automatically built by a [GitHub Actions workflow](https://github.com/palewire/python-open-source-template/blob/main/.github/workflows/docs.yaml) that runs on every push and pull request. It checks links weekly. Protect the `docs-production` environment, configure its AWS OIDC role, and set `DOCS_DEPLOY_ENABLED` to `true` to publish the reviewed artifact from the main branch.

## Releasing

Follow [RELEASING.md](RELEASING.md), including its post-merge GitHub Release
follow-up. The continuous deployment workflow publishes the package when the
exact version tag is pushed.
