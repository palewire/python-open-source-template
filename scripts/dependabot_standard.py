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
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import click
import yaml

from scripts.worktree_prune import run_command

OWNER = "palewire"
AUTOMERGE_WORKFLOW = ".github/workflows/dependabot-automerge.yaml"
DEPENDABOT_PATH = ".github/dependabot.yml"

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


class IgnoreBlocks:
    """Pull ``ignore`` blocks, with their comments, out of an existing file.

    Ignore rules are deliberate, so the generator copies them as they are.
    """

    @staticmethod
    def split_entries(text: str) -> list[list[str]]:
        """Split a file into the lines of each ``updates`` entry.

        Args:
            text: Contents of a dependabot.yml file.

        Returns:
            One list of lines per entry. Lines before the first entry are dropped.
        """
        entries: list[list[str]] = []
        for line in text.splitlines():
            if line.startswith("  - package-ecosystem:"):
                entries.append([])
            if entries:
                entries[-1].append(line)
        return entries

    @classmethod
    def extract(cls, text: str) -> dict[tuple[str, str], list[str]]:
        """Find the ignore block of each entry.

        Args:
            text: Contents of a dependabot.yml file.

        Returns:
            Map from (ecosystem, directory) to the lines of the block,
            including comment lines directly above ``ignore:``.
        """
        result: dict[tuple[str, str], list[str]] = {}
        for lines in cls.split_entries(text):
            data = yaml.safe_load("\n".join(lines))
            if not data or not data[0].get("ignore"):
                continue
            key = (data[0]["package-ecosystem"], data[0].get("directory", "/"))
            start = next(i for i, line in enumerate(lines) if line.strip() == "ignore:")
            first = start
            while first > 0 and lines[first - 1].strip().startswith("#"):
                first -= 1
            end = start + 1
            while end < len(lines) and (
                not lines[end].strip() or lines[end].startswith("      ")
            ):
                end += 1
            block = lines[first:end]
            while block and not block[-1].strip():
                block.pop()
            result[key] = block
        return result

    @classmethod
    def unexplained(cls, text: str) -> list[str]:
        """List ignored dependencies that have no comment directly above them.

        Args:
            text: Contents of a dependabot.yml file.

        Returns:
            Descriptions like ``pip / docutils``, one per uncommented rule.
        """
        bad: list[str] = []
        for key, block in cls.extract(text).items():
            for i, line in enumerate(block):
                if "dependency-name" not in line:
                    continue
                above = block[i - 1].strip()
                if above == "ignore:":
                    above = block[0].strip()
                if not above.startswith("#"):
                    name = line.split(":", 1)[1].strip().strip("\"'")
                    bad.append(f"{key[0]} {key[1]} {name}")
        return bad


class Generator:
    """Write the expected dependabot.yml for one repository.

    Args:
        facts: What is known about the repository.
        existing: Current file text, used to keep ignore rules. Optional.
    """

    def __init__(self, facts: RepoFacts, existing: str = "") -> None:
        """Remember the facts and any ignore rules worth keeping."""
        self.facts = facts
        self.ignores = IgnoreBlocks.extract(existing) if existing else {}
        # Entries that list several folders with ``directories`` keep that list.
        self.folders: dict[str, list[str]] = {}
        for entry in (yaml.safe_load(existing) or {}).get("updates", []):
            if entry.get("directories"):
                self.folders[entry["package-ecosystem"]] = entry["directories"]

    def render(self) -> str:
        """Build the full file text.

        Returns:
            YAML text, or an empty string when there is nothing to update.
        """
        updates = self.facts.updates()
        if not updates:
            return ""
        head = (
            "# Dependabot settings. The standard is documented in AGENTS.md\n"
            "# in palewire/python-open-source-template.\n\n"
            "version: 2\nupdates:\n"
        )
        return head + "\n".join(self._entry(u) for u in updates)

    def _entry(self, update: Update) -> str:
        """Build one update entry.

        Args:
            update: The ecosystem and folder.

        Returns:
            YAML text for the entry, ending in a newline.
        """
        f = self.facts
        lines = [
            f'  - package-ecosystem: "{update.ecosystem}"',
            f'    directory: "{update.directory}"',
            "    schedule:",
            f'      interval: "{f.interval}"',
        ]
        if f.interval == "weekly":
            lines.append('      day: "monday"')
        lines += ['      time: "06:00"', '      timezone: "Etc/UTC"']
        if f.frozen:
            lines.insert(
                2,
                "    # Frozen: this project is deliberately pinned. Security alerts only.",
            )
            lines.insert(3, "    open-pull-requests-limit: 0")
        lines += [
            "    # Wait a week before taking a new release. Security fixes do not wait.",
            "    cooldown:",
            "      default-days: 7",
            "    # Major updates are left out, so each gets its own pull request.",
            "    groups:",
            f"      {update.group}:",
            '        patterns: ["*"]',
            '        update-types: ["minor", "patch"]',
        ]
        folders = self.folders.get(update.ecosystem)
        if folders and update.directory == "/":
            lines[1:2] = ["    directories:", *[f'      - "{d}"' for d in folders]]
        block = self.ignores.get((update.ecosystem, update.directory))
        if block:
            lines += block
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
        if facts.name in EXEMPT:
            return ["has a dependabot.yml but should not"] if actual else []
        expected = Generator(facts, actual or "").render()
        if not expected:
            return []
        if actual is None:
            return ["missing .github/dependabot.yml"]
        want = {
            (u["package-ecosystem"], d): u
            for u in yaml.safe_load(expected)["updates"]
            for d in u.get("directories") or [u["directory"]]
        }
        data = yaml.safe_load(actual) or {}
        have: dict[tuple[str, str], dict[str, object]] = {}
        for u in data.get("updates", []):
            directories = u.get("directories") or [u.get("directory", "/")]
            for d in directories:
                have[(u["package-ecosystem"], d)] = u
        problems = [f"missing entry {e} {d}" for (e, d) in want if (e, d) not in have]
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
        if not facts.frozen:  # Frozen repositories are pinned on purpose.
            problems += [
                f"ignore without a comment: {x}"
                for x in IgnoreBlocks.unexplained(actual)
            ]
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
        """
        result = run_command(
            Path.cwd(),
            ["gh", "api", f"repos/{OWNER}/{name}/contents/{DEPENDABOT_PATH}?ref={branch}", "-q", ".content"],
        )  # fmt: skip
        if result.returncode != 0:
            return None
        return base64.b64decode(result.stdout).decode()


def local_facts(path: Path) -> RepoFacts:
    """Read the file list of a local checkout.

    Args:
        path: Folder of the checkout. Its name is used as the repository name.

    Returns:
        The repository facts, with ``main`` as the default branch.
    """
    out = run_command(path, ["git", "ls-files"]).stdout
    return RepoFacts(path.resolve().name, "main", out.splitlines())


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
def generate(name: str | None, path: Path | None, branch: str) -> None:
    """Print the expected dependabot.yml for NAME or a local checkout.

    Raises:
        click.UsageError: When neither NAME nor --path is given.
    """
    gh = GitHub()
    if path:
        facts = local_facts(path)
        existing = (
            (path / DEPENDABOT_PATH).read_text()
            if (path / DEPENDABOT_PATH).exists()
            else ""
        )
    elif name:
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
