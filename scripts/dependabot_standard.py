"""Generate and check Dependabot settings against palewire's standard.

The standard is written down in ``AGENTS.md``. In short:

* One update entry for every package ecosystem a repository really uses,
  including manifests in subfolders.
* Weekly (Monday 06:00 UTC) when the repository has the auto-merge workflow,
  otherwise monthly.
* A seven day cooldown, and one group per ecosystem for minor and patch
  updates. Major updates are left out of the group, so each gets its own pull
  request.
* Every ``ignore`` rule carries a comment that says why.
* Frozen repositories (CAL-ACCESS and California Civic Data) get security
  alerts only: ``open-pull-requests-limit: 0`` on every entry.

Run it with ``uv run python -m scripts.dependabot_standard``::

    generate NAME          # print the expected file for one palewire repository
    generate --path DIR    # the same, for a local checkout
    check                  # report drift on every repository, exit 1 if any
"""

from __future__ import annotations

import base64
import fnmatch
import json
import re
import sys
import time
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path, PurePosixPath
from typing import Any

import click
import yaml

from scripts.worktree_prune import run_command

OWNER = "palewire"
AUTOMERGE_WORKFLOW = ".github/workflows/dependabot-automerge.yaml"
DEPENDABOT_PATH = ".github/dependabot.yml"
DEPENDABOT_PATHS = (DEPENDABOT_PATH, ".github/dependabot.yaml")

#: Repositories that are only notes or data and get no Dependabot file.
EXEMPT = frozenset({
    "palewire",
    "obsidian-vault",
    "tax-decisions",
    "palewi.re-archive",
    "kip",
})

#: Name patterns for frozen repositories: security alerts only.
FROZEN_PATTERNS = (
    "django-calaccess-*",
    "calaccess*",
    "californiacivicdata*",
    "california-civic-data*",
)

#: Folders whose contents are never real project manifests.
SKIPPED_PARTS = frozenset({
    "node_modules",
    ".venv",
    "venv",
    "site-packages",
    ".git",
    "fixture",
    "fixtures",
})

#: Versions every Python entry skips, with the reason written into the file.
#: These releases make the lock file pull in very old packages (Sphinx 0.13 to
#: 5.2, beautifulsoup4 4.6) for some Python versions. Approved 2026-12-28.
STANDARD_IGNORES = (
    (
        "docutils",
        ">=0.23, <0.24",
        "docutils 0.23 makes the lock file pull in a very old Sphinx.",
    ),
    (
        "soupsieve",
        ">=4, <5",
        "soupsieve 4 makes the lock file pull in a very old beautifulsoup4.",
    ),
)
PYTHON_ECOSYSTEMS = ("uv", "pip")

PYTHON_PIP_FILES = (
    "Pipfile",
    "Pipfile.lock",
    "setup.py",
    "setup.cfg",
    "pyproject.toml",
    "poetry.lock",
)

ORDER = [
    "uv",
    "pip",
    "npm",
    "bundler",
    "cargo",
    "gomod",
    "composer",
    "docker",
    "docker-compose",
    "github-actions",
]


@dataclass(frozen=True, order=True)
class Update:
    """One Dependabot update entry.

    Attributes:
        ecosystem: Dependabot package ecosystem, such as ``uv`` or ``npm``.
        directory: Folder holding the manifest, starting with ``/``.
    """

    ecosystem: str
    directory: str

    @property
    def group(self) -> str:
        """Name of the single group for this entry.

        Returns:
            ``python-dependencies`` for uv and pip, ``github-actions`` for
            Actions, otherwise ``<ecosystem>-dependencies``.

        Examples:
            >>> Update("uv", "/").group
            'python-dependencies'
        """
        if self.ecosystem in ("uv", "pip"):
            return "python-dependencies"
        if self.ecosystem == "github-actions":
            return "github-actions"
        return f"{self.ecosystem}-dependencies"


@dataclass
class RepoFacts:
    """What the standard needs to know about one repository.

    Attributes:
        name: Repository name without the owner.
        default_branch: Name of the default branch.
        files: Every file path in the repository, relative to its root.
    """

    name: str
    default_branch: str
    files: list[str] = field(default_factory=list)

    @property
    def automerges(self) -> bool:
        """Whether the repository has the Dependabot auto-merge workflow.

        Returns:
            True when the workflow file exists.
        """
        return AUTOMERGE_WORKFLOW in self.files

    @property
    def frozen(self) -> bool:
        """Whether the repository is frozen (security alerts only).

        Returns:
            True when the name matches one of ``FROZEN_PATTERNS``.

        Examples:
            >>> RepoFacts("django-calaccess-raw-data", "main").frozen
            True
        """
        return any(fnmatch.fnmatch(self.name.lower(), p) for p in FROZEN_PATTERNS)

    @property
    def interval(self) -> str:
        """Schedule interval: weekly with auto-merge, otherwise monthly.

        Returns:
            ``weekly`` or ``monthly``.
        """
        return "weekly" if self.automerges else "monthly"

    def updates(self) -> list[Update]:
        """Find every ecosystem and folder the repository uses.

        Returns:
            Sorted update entries, with GitHub Actions last.

        Examples:
            >>> RepoFacts("x", "main", ["uv.lock", "package.json"]).updates()
            [Update(ecosystem='uv', directory='/'), Update(ecosystem='npm', directory='/')]
        """
        found: set[Update] = set()
        by_dir: dict[str, set[str]] = {}
        for path in self.files:
            p = PurePosixPath(path)
            if SKIPPED_PARTS & set(p.parts):
                continue
            folder = "/" + str(p.parent) if str(p.parent) != "." else "/"
            by_dir.setdefault(folder, set()).add(p.name)
            if str(p).startswith(".github/workflows/") and p.suffix in (
                ".yml",
                ".yaml",
            ):
                found.add(Update("github-actions", "/"))
        for folder, names in by_dir.items():
            found |= self._folder_updates(folder, names)
        return sorted(found, key=lambda u: (ORDER.index(u.ecosystem), u.directory))

    @staticmethod
    def _folder_updates(folder: str, names: set[str]) -> set[Update]:
        """Work out the updates for the files in one folder.

        Args:
            folder: Folder path starting with ``/``.
            names: File names in that folder.

        Returns:
            The update entries for that folder.
        """
        out: set[Update] = set()
        if names & {"action.yml", "action.yaml"}:
            out.add(Update("github-actions", folder))
        if "uv.lock" in names:
            out.add(Update("uv", folder))
        elif names & set(PYTHON_PIP_FILES) or any(
            n.startswith("requirements") and n.endswith(".txt") for n in names
        ):
            out.add(Update("pip", folder))
        simple = {
            "package.json": "npm",
            "Gemfile": "bundler",
            "Cargo.toml": "cargo",
            "go.mod": "gomod",
            "composer.json": "composer",
        }
        for filename, ecosystem in simple.items():
            if filename in names:
                out.add(Update(ecosystem, folder))
        if any(n == "Dockerfile" or n.startswith("Dockerfile.") for n in names):
            out.add(Update("docker", folder))
        if any(
            n.startswith(("docker-compose", "compose."))
            and n.endswith((".yml", ".yaml"))
            for n in names
        ):
            out.add(Update("docker-compose", folder))
        return out


class ExistingFile:
    """A dependabot.yml that is already in a repository.

    Reads the file with a YAML parser, so layout and key order do not matter.
    The comments are read from the text, because a parser drops them.

    Attributes:
        entries: The ``updates`` entries, each a dict.
        error: A plain-language problem with the file, or None if it parses.
        version: The value of the top-level ``version`` key.
    """

    def __init__(self, text: str) -> None:
        """Parse the text.

        Args:
            text: Contents of a dependabot.yml file.
        """
        self.text = text
        self.entries: list[dict[str, Any]] = []
        self.error: str | None = None
        self.version: object = None
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError as err:
            self.error = f"invalid YAML: {str(err).splitlines()[0]}"
            return
        if data is None:
            data = {}
        if not isinstance(data, dict):
            self.error = "the file is not a YAML mapping"
            return
        self.version = data.get("version")
        updates = data.get("updates")
        if updates is None:
            updates = []
        if not isinstance(updates, list) or not all(
            isinstance(u, dict) and "package-ecosystem" in u for u in updates
        ):
            self.error = "updates must be a list of entries with package-ecosystem"
            return
        self.entries = updates

    @staticmethod
    def folders(entry: dict[str, Any]) -> list[str]:
        """List the folders one entry covers.

        Args:
            entry: One ``updates`` entry.

        Returns:
            The ``directories`` list, or the single ``directory`` (default ``/``).

        Examples:
            >>> ExistingFile.folders({"directory": "/web"})
            ['/web']
        """
        return list(entry.get("directories") or [entry.get("directory", "/")])

    def _chunks(self) -> list[list[str]]:
        """Split the text into the lines of each entry, whatever the layout.

        Returns:
            One list of lines per ``updates`` entry, in file order.
        """
        lines = self.text.splitlines()
        start = next(
            (
                i
                for i, line in enumerate(lines)
                if re.match(r"updates:\s*(#.*)?$", line)
            ),
            None,
        )
        if start is None:
            return []
        dashes = [
            i
            for i in range(start + 1, len(lines))
            if lines[i].strip().startswith("- ") or lines[i].strip() == "-"
        ]
        if not dashes:
            return []
        indent = len(lines[dashes[0]]) - len(lines[dashes[0]].lstrip())
        starts = [i for i in dashes if len(lines[i]) - len(lines[i].lstrip()) == indent]
        starts.append(len(lines))
        return [lines[a:b] for a, b in pairwise(starts)]

    @staticmethod
    def _comments(chunk: list[str], count: int) -> list[list[str]]:
        """Find the comments that sit above each ignore rule of one entry.

        Args:
            chunk: The lines of one entry.
            count: How many ignore rules the parser found.

        Returns:
            One list of comment texts per rule. Comments above ``ignore:`` or
            after it on the same line count for the first rule.
        """
        found: list[list[str]] = []
        pending: list[str] = []
        seen = False
        for line in chunk:
            stripped = line.strip()
            match = re.match(r"(?:-\s+)?ignore:\s*(#\s*(.*))?$", stripped)
            if match and not seen:
                seen = True
                if match.group(2):
                    pending.append(match.group(2))
            elif stripped.startswith("#"):
                pending.append(stripped.lstrip("# "))
            elif seen and "dependency-name" in stripped:
                inline = re.search(r"\s#\s*(.*)$", stripped)
                found.append([*pending, inline.group(1)] if inline else pending)
                pending = []
            elif not seen:
                pending = []
        found += [[] for _ in range(count - len(found))]
        return found[:count]

    def ignore_rules(
        self,
    ) -> dict[tuple[str, str], list[tuple[dict[str, Any], list[str]]]]:
        """Collect ignore rules with their comments.

        Returns:
            Map from (ecosystem, folder) to a list of (rule, comment lines).
        """
        chunks = self._chunks()
        result: dict[tuple[str, str], list[tuple[dict[str, Any], list[str]]]] = {}
        for i, entry in enumerate(self.entries):
            rules = entry.get("ignore") or []
            if not rules:
                continue
            chunk = chunks[i] if len(chunks) == len(self.entries) else []
            comments = self._comments(chunk, len(rules))
            pairs = list(zip(rules, comments, strict=True))
            for folder in self.folders(entry):
                result[(entry["package-ecosystem"], folder)] = pairs
        return result

    def unexplained(self) -> list[str]:
        """List ignored dependencies that have no comment.

        Returns:
            Descriptions like ``uv / docutils``, one per uncommented rule.
        """
        bad: list[str] = []
        for (ecosystem, folder), pairs in self.ignore_rules().items():
            bad += [
                f"{ecosystem} {folder} {rule.get('dependency-name')}"
                for rule, comments in pairs
                if not comments
            ]
        return bad


class Generator:
    """Write the expected dependabot.yml for one repository.

    Args:
        facts: What is known about the repository.
        existing: Current file text, used to keep ignore rules and folder
            lists. Text that does not parse is ignored.
    """

    def __init__(self, facts: RepoFacts, existing: str = "") -> None:
        """Remember the facts and any ignore rules worth keeping."""
        self.facts = facts
        parsed = ExistingFile(existing) if existing else None
        if parsed is None or parsed.error:
            parsed = ExistingFile("")
        self.ignores = parsed.ignore_rules()
        # A target branch other than the default is a deliberate choice.
        self.targets: dict[tuple[str, str], str] = {}
        for entry in parsed.entries:
            target = entry.get("target-branch")
            if target and target != facts.default_branch:
                for folder in ExistingFile.folders(entry):
                    self.targets[(entry["package-ecosystem"], folder)] = target

    def render(self) -> str:
        """Build the full file text.

        Returns:
            YAML text, or an empty string when nothing should be updated
            (an exempt repository, or one with no manifests).
        """
        if self.facts.name in EXEMPT:
            return ""
        entries = self.facts.updates()
        if not entries:
            return ""
        head = (
            "# Dependabot settings. The standard is documented in AGENTS.md of\n"
            "# palewire/python-open-source-template (see issue #358).\n\n"
            "version: 2\nupdates:\n"
        )
        return head + "\n".join(self._entry(u.ecosystem, u.directory) for u in entries)

    def missing_standard_rules(
        self, ecosystem: str, folder: str
    ) -> list[tuple[dict[str, Any], list[str]]]:
        """List the standard ignore rules an entry does not have yet.

        A repository's own rule replaces a standard one only when it covers the
        same versions: it blocks every version of the package, or it lists the
        standard range. Otherwise both rules are written. Frozen repositories
        get none, so their security updates are never held back.

        Args:
            ecosystem: Dependabot package ecosystem.
            folder: The folder it covers.

        Returns:
            Pairs of rule and comment lines, in the same shape as existing rules.

        Examples:
            >>> facts = RepoFacts("x", "main", ["uv.lock"])
            >>> len(Generator(facts).missing_standard_rules("uv", "/"))
            2
        """
        if self.facts.frozen or ecosystem not in PYTHON_ECOSYSTEMS:
            return []
        own = [rule for rule, _ in self.ignores.get((ecosystem, folder)) or []]

        def covered(name: str, versions: str) -> bool:
            """Say whether an existing rule already blocks the standard range.

            Args:
                name: Package the standard rule is for.
                versions: Range the standard rule blocks.

            Returns:
                True when one of the repository's own rules blocks that range.

            Examples:
                >>> covered("docutils", ">=0.23, <0.24")  # doctest: +SKIP
            """
            return any(
                rule.get("dependency-name") == name
                and (
                    versions in (rule.get("versions") or [])
                    or not (rule.get("versions") or rule.get("update-types"))
                )
                for rule in own
            )

        return [
            ({"dependency-name": name, "versions": [versions]}, [reason])
            for name, versions, reason in STANDARD_IGNORES
            if not covered(name, versions)
        ]

    def _entry(self, ecosystem: str, folder: str) -> str:
        """Build one update entry.

        Args:
            ecosystem: Dependabot package ecosystem.
            folder: The folder it covers.

        Returns:
            YAML text for the entry, ending in a newline.
        """
        f = self.facts
        lines = [
            f'  - package-ecosystem: "{ecosystem}"',
            f'    directory: "{folder}"',
        ]
        target = self.targets.get((ecosystem, folder))
        if target:
            lines.append(f"    target-branch: {json.dumps(target)}")
        if f.frozen:
            lines += [
                "    # Frozen: this project is deliberately pinned. Security alerts only.",
                "    open-pull-requests-limit: 0",
            ]
        lines += ["    schedule:", f'      interval: "{f.interval}"']
        if f.interval == "weekly":
            lines.append('      day: "monday"')
        lines += ['      time: "06:00"', '      timezone: "Etc/UTC"']
        lines += [
            "    # Wait a week before taking a new release. Security fixes do not wait.",
            "    cooldown:",
            "      default-days: 7",
            "    # Major updates are left out, so each gets its own pull request.",
            "    groups:",
            f"      {Update(ecosystem, folder).group}:",
            '        patterns: ["*"]',
            '        update-types: ["minor", "patch"]',
        ]
        rules = list(self.ignores.get((ecosystem, folder)) or [])
        rules += self.missing_standard_rules(ecosystem, folder)
        if rules:
            lines.append("    ignore:")
            for rule, comments in rules:
                lines += [f"      # {c}" for c in comments]
                items = [("dependency-name", rule.get("dependency-name"))]
                items += [(k, v) for k, v in rule.items() if k != "dependency-name"]
                for n, (key, value) in enumerate(items):
                    lines.append(
                        f"      {'- ' if n == 0 else '  '}{key}: {json.dumps(value)}"
                    )
        return "\n".join(lines) + "\n"


class Checker:
    """Compare an actual dependabot.yml with the standard."""

    @staticmethod
    def drift(facts: RepoFacts, actual: str | None) -> list[str]:
        """List the ways a repository's file differs from the standard.

        Args:
            facts: What is known about the repository.
            actual: Current file text, or None when the file is missing.

        Returns:
            Plain-language problems. Empty when the repository follows the standard.

        Examples:
            >>> Checker.drift(RepoFacts("x", "main", []), None)
            []
        """
        parsed = ExistingFile(actual) if actual is not None else None
        if parsed is not None and parsed.error:
            return [parsed.error]
        expected = Generator(facts, actual or "").render()
        if not expected:
            if actual is None:
                return []
            return ["has a dependabot.yml but there is nothing to update"]
        if parsed is None:
            return ["missing .github/dependabot.yml"]
        want = {
            (u["package-ecosystem"], d): u
            for u in yaml.safe_load(expected)["updates"]
            for d in ExistingFile.folders(u)
        }
        problems: list[str] = []
        if parsed.version != 2:
            problems.append("version should be 2")
        have: dict[tuple[str, str], dict[str, Any]] = {}
        for u in parsed.entries:
            for d in ExistingFile.folders(u):
                key = (u["package-ecosystem"], d)
                if key in have:
                    problems.append(f"duplicate entry {key[0]} {key[1]}")
                have[key] = u
        problems += [f"missing entry {e} {d}" for (e, d) in want if (e, d) not in have]
        problems += [
            f"entry {e} {d} has no manifest" for (e, d) in have if (e, d) not in want
        ]
        for key, w in want.items():
            h = have.get(key)
            if not h:
                continue
            for setting in ("schedule", "cooldown", "groups"):
                if h.get(setting) != w.get(setting):
                    problems.append(f"{key[0]} {key[1]}: {setting} differs")
            limit = 0 if facts.frozen else None
            if h.get("open-pull-requests-limit") != limit:
                problems.append(
                    f"{key[0]} {key[1]}: open-pull-requests-limit should be {limit}"
                )
            if h.get("target-branch") == facts.default_branch:
                problems.append(f"{key[0]} {key[1]}: target-branch is the default")
        generator = Generator(facts, actual or "")
        for ecosystem, folder in want:
            if (ecosystem, folder) in have:
                problems += [
                    f"{ecosystem} {folder}: missing the standard ignore rule for "
                    f"{rule['dependency-name']}"
                    for rule, _ in generator.missing_standard_rules(ecosystem, folder)
                ]
        if not facts.frozen:  # Frozen repositories are pinned on purpose.
            problems += [f"ignore without a comment: {x}" for x in parsed.unexplained()]
        return problems


class GitHub:
    """Read repositories through the ``gh`` command line."""

    @staticmethod
    def _gh(*args: str) -> str:
        """Run ``gh`` and return its output.

        Args:
            *args: Arguments after ``gh``.

        Returns:
            Standard output text.

        Raises:
            click.ClickException: When the command fails.
        """
        result = run_command(Path.cwd(), ["gh", *args])
        if result.returncode != 0:
            raise click.ClickException(f"gh {' '.join(args)}: {result.stderr.strip()}")
        return result.stdout

    def repos(self) -> list[tuple[str, str]]:
        """List palewire's non-archived, non-fork repositories.

        Returns:
            (name, default branch) pairs.
        """
        out = self._gh(
            "repo", "list", OWNER, "--source", "--no-archived", "-L", "500",
            "--json", "name,defaultBranchRef",
        )  # fmt: skip
        return sorted(
            (r["name"], r["defaultBranchRef"]["name"]) for r in json.loads(out)
        )

    def default_branch(self, name: str) -> str:
        """Look up a repository's default branch.

        Args:
            name: Repository name.

        Returns:
            The default branch name.
        """
        return self._gh("api", f"repos/{OWNER}/{name}", "-q", ".default_branch").strip()

    def facts(self, name: str, branch: str) -> RepoFacts:
        """Read the file list of one repository.

        Args:
            name: Repository name.
            branch: Default branch.

        Returns:
            The repository facts.
        """
        out = self._gh(
            "api", f"repos/{OWNER}/{name}/git/trees/{branch}?recursive=1",
            "-q", '.tree[]|select(.type=="blob")|.path',
        )  # fmt: skip
        return RepoFacts(name, branch, out.split("\n") if out else [])

    def dependabot(self, name: str, branch: str) -> str | None:
        """Read the current dependabot.yml.

        Args:
            name: Repository name.
            branch: Default branch.

        Returns:
            File text, or None when the file does not exist.

        Raises:
            click.ClickException: When GitHub fails for any reason but a 404.
        """
        for file_path in DEPENDABOT_PATHS:
            result = run_command(
                Path.cwd(),
                ["gh", "api", f"repos/{OWNER}/{name}/contents/{file_path}?ref={branch}", "-q", ".content"],
            )  # fmt: skip
            if result.returncode == 0:
                return base64.b64decode(result.stdout).decode()
            if "404" not in result.stderr:
                raise click.ClickException(f"{name}: {result.stderr.strip()}")
        return None


def local_facts(path: Path) -> RepoFacts:
    """Read the file list of a local checkout.

    Args:
        path: Folder of the checkout. Its name is used as the repository name.

    Returns:
        The repository facts, with ``main`` as the default branch.

    Raises:
        click.ClickException: When the folder is not a git checkout.
    """
    result = run_command(path, ["git", "ls-files"])
    if result.returncode != 0:
        raise click.ClickException(
            f"{path} is not a git checkout: {result.stderr.strip()}"
        )
    return RepoFacts(path.resolve().name, "main", result.stdout.splitlines())


@click.group()
def cli() -> None:
    """Generate and check Dependabot settings."""


@cli.command()
@click.argument("name", required=False)
@click.option(
    "--path",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Local checkout.",
)
@click.option(
    "--branch", default="main", show_default=True, help="Default branch, for NAME."
)
def generate(name: str | None, path: Path | None, branch: str | None) -> None:
    """Print the expected dependabot.yml for NAME or a local checkout.

    Raises:
        click.UsageError: When neither NAME nor --path is given.
    """
    gh = GitHub()
    if path:
        facts = local_facts(path)
        found = next((path / p for p in DEPENDABOT_PATHS if (path / p).exists()), None)
        existing = found.read_text() if found else ""
    elif name:
        branch = branch or gh.default_branch(name)
        facts = gh.facts(name, branch)
        existing = gh.dependabot(name, branch) or ""
    else:
        raise click.UsageError("Give a repository name or --path.")
    click.echo(Generator(facts, existing).render(), nl=False)


@cli.command()
@click.option("--repo", "only", multiple=True, help="Limit to these repositories.")
@click.option(
    "--pause", default=0.3, show_default=True, help="Seconds between repositories."
)
def check(only: tuple[str, ...], pause: float) -> None:
    """Report drift on every repository. Exits 1 if any repository drifts."""
    gh = GitHub()
    drifted = 0
    repos = [(n, b) for n, b in gh.repos() if not only or n in only]
    for name, branch in repos:
        problems = Checker.drift(gh.facts(name, branch), gh.dependabot(name, branch))
        if problems:
            drifted += 1
            click.echo(f"{name}:")
            for p in problems:
                click.echo(f"  - {p}")
        time.sleep(pause)
    click.echo(f"{len(repos)} repositories checked, {drifted} drifting.")
    sys.exit(1 if drifted else 0)


if __name__ == "__main__":
    cli()
