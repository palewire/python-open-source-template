"""Decide whether a Dependabot pull request may merge without a person.

The rules, all of which must hold:

* The default branch requires the ``ci-ok`` and ``copilot-reviewed`` checks.
* Every commit is a verified commit by Dependabot.
* Every package moves by a patch or minor version.
* A package below version 1.0 moves by a patch only.

Anything missing or unreadable means no. The seven day wait is not checked here:
it is the ``cooldown`` setting in ``.github/dependabot.yml``.
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass

REQUIRED_CHECKS = ("ci-ok", "copilot-reviewed")
BOT = "dependabot[bot]"
PATCH = "version-update:semver-patch"
MINOR = "version-update:semver-minor"
VERSION = re.compile(r"v?(\d+)(\.[\w+-]+)*")


@dataclass(frozen=True)
class Update:
    """One package change in a pull request.

    Attributes:
        name: Package name.
        kind: Dependabot's update type, such as ``version-update:semver-patch``.
        old: Version before the change.
        new: Version after the change.

    Examples:
        >>> Update("a", PATCH, "1.0.0", "1.0.1").problem() is None
        True
    """

    name: str
    kind: str
    old: str
    new: str

    def problem(self) -> str | None:
        """Explain why this change needs someone to look at it.

        Returns:
            A plain reason, or None when the change may merge by itself.

        Examples:
            >>> Update("a", MINOR, "0.1.0", "0.2.0").problem()
            'a: minor update below version 1.0'
        """
        if self.kind not in (PATCH, MINOR):
            return f"{self.name}: not a patch or minor update"
        old, new = VERSION.fullmatch(self.old), VERSION.fullmatch(self.new)
        if old is None or new is None:
            return f"{self.name}: could not read the versions"
        if int(old[1]) != int(new[1]):
            return f"{self.name}: the major version changes"
        if self.kind == MINOR and int(old[1]) == 0:
            return f"{self.name}: minor update below version 1.0"
        return None


@dataclass(frozen=True)
class PullRequest:
    """What we know about one pull request.

    Attributes:
        updates: The package changes it contains.
        commits: One ``(author, verified)`` pair per commit.
        required_checks: Names of checks the target branch requires.

    Examples:
        >>> PullRequest([], [], []).problems()[0]
        'the branch does not require the ci-ok check'
    """

    updates: list[Update]
    commits: list[tuple[str, bool]]
    required_checks: list[str]

    @classmethod
    def from_text(cls, metadata: str, commits: str, checks: str) -> PullRequest:
        """Read the text the workflow collects.

        Args:
            metadata: ``updated-dependencies-json`` from ``fetch-metadata``.
            commits: One line per commit: author login, a tab, ``true`` or ``false``.
            checks: One required check name per line.

        Returns:
            The pull request. Unreadable metadata gives no updates.

        Examples:
            >>> PullRequest.from_text("oops", "", "ci-ok").updates
            []
        """
        try:
            updates = [
                Update(
                    str(row["dependencyName"]),
                    str(row["updateType"]),
                    str(row["prevVersion"]),
                    str(row["newVersion"]),
                )
                for row in json.loads(metadata)
            ]
        except (ValueError, TypeError, KeyError):
            updates = []
        pairs = [line.partition("\t") for line in commits.splitlines() if line]
        return cls(
            updates,
            [(author, verified == "true") for author, _, verified in pairs],
            checks.splitlines(),
        )

    def problems(self) -> list[str]:
        """List every reason this pull request should not merge by itself.

        Returns:
            Plain reasons. An empty list means it may merge.

        Examples:
            >>> good = [Update("a", PATCH, "1.0.0", "1.0.1")]
            >>> PullRequest(good, [(BOT, True)], list(REQUIRED_CHECKS)).problems()
            []
        """
        found = []
        found.extend(
            f"the branch does not require the {name} check"
            for name in REQUIRED_CHECKS
            if name not in self.required_checks
        )
        if not self.commits or any(c != (BOT, True) for c in self.commits):
            found.append("not every commit is a verified Dependabot commit")
        if not self.updates:
            found.append("could not read what is being updated")
        found.extend(p for u in self.updates if (p := u.problem()))
        return found


def main() -> int:
    """Read the environment and print the decision.

    Returns:
        0 when the pull request may merge by itself, otherwise 1.

    Examples:
        >>> main()  # doctest: +SKIP
    """
    problems = PullRequest.from_text(
        os.environ.get("METADATA", ""),
        os.environ.get("COMMITS", ""),
        os.environ.get("REQUIRED_CHECKS", ""),
    ).problems()
    for problem in problems:
        sys.stdout.write(f"Not merging: {problem}\n")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
