"""Open the pull request that gives a new documentation site its address.

Documentation is uploaded to ``s3://palewire-docs/<name>/`` and served at
``https://palewi.re/docs/<name>/``. The route that connects the two comes from a
list of sites in the ``palewire/palewi.re`` repository. This adds a name to that
list in a pull request. Merging it deploys the route, with no clicking in
Cloudflare.

Run it after the documentation has been published once::

    make docs-route
    make docs-route ARGS="--name my-project"

It needs the GitHub CLI, ``gh``, signed in to an account that can push to
``palewire/palewi.re``. Running it again is safe.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
from dataclasses import dataclass
from http.client import HTTPConnection
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.worktree_prune import run_command

if TYPE_CHECKING:
    from collections.abc import Callable

SITE_REPO = "palewire/palewi.re"
SITES_FILE = "workers/reverse-proxy/sites.json"
BUCKET_HOST = "palewire-docs.s3-website-us-east-1.amazonaws.com"
# palewi.re requires exactly one of these labels on a pull request.
CHANGELOG_LABELS = frozenset({
    "feature",
    "improvement",
    "fix",
    "maintenance",
    "skip-changelog",
    "enhancement",
    "dependencies",
    "github_actions",
})


class RouteError(Exception):
    """A problem that should stop the tool with a plain message."""


def run_gh(args: list[str]) -> subprocess.CompletedProcess[str]:
    """Run one GitHub CLI command.

    Args:
        args: Arguments to pass to ``gh``.

    Returns:
        The completed process, including a failed one.

    Raises:
        RouteError: The GitHub CLI is not installed.

    Examples:
        >>> run_gh(["--version"]).returncode  # doctest: +SKIP
        0
    """
    try:
        return run_command(Path(), ["gh", *args], timeout=60)
    except FileNotFoundError as error:
        msg = "Install the GitHub CLI (gh) first."
        raise RouteError(msg) from error


def is_published(name: str) -> bool:
    """Check that the documentation is in the bucket.

    Args:
        name: Folder name in the bucket, which is also the site name.

    Returns:
        True if the site's home page loads.

    Examples:
        >>> is_published("cpi")  # doctest: +SKIP
        True
    """
    connection = HTTPConnection(BUCKET_HOST, timeout=20)
    try:
        connection.request("HEAD", f"/{name}/")
        return connection.getresponse().status == 200
    finally:
        connection.close()


@dataclass(frozen=True)
class RouteRequest:
    """Ask for one documentation site to be given its route.

    Args:
        name: Site name, as it appears after ``/docs/``.
        gh: Function that runs a GitHub CLI command.
        published: Function that says whether a site is in the bucket.

    Examples:
        >>> RouteRequest("my-project").branch
        'add-docs-route-my-project'
    """

    name: str
    gh: Callable[[list[str]], subprocess.CompletedProcess[str]] = run_gh
    published: Callable[[str], bool] = is_published

    @property
    def branch(self) -> str:
        """Name the branch used for the pull request.

        Returns:
            The branch name.

        Examples:
            >>> RouteRequest("cpi").branch
            'add-docs-route-cpi'
        """
        return f"add-docs-route-{self.name}"

    def _call(self, *args: str) -> str:
        """Run a GitHub CLI command that must succeed.

        Args:
            args: Arguments to pass to ``gh``.

        Returns:
            What the command printed, without surrounding space.

        Raises:
            RouteError: The command failed.

        Examples:
            >>> RouteRequest("cpi")._call("--version")  # doctest: +SKIP
            'gh version 2.0.0'
        """
        result = self.gh(list(args))
        if result.returncode != 0:
            msg = f"gh {' '.join(args[:3])} failed: {result.stderr.strip()}"
            raise RouteError(msg)
        return result.stdout.strip()

    def _read_sites(self, ref: str) -> tuple[list[str], str]:
        """Read the list of sites from one branch.

        Args:
            ref: Branch to read.

        Returns:
            The site names and the file's version id, which an update needs.

        Examples:
            >>> RouteRequest("cpi")._read_sites("main")  # doctest: +SKIP
            (['cpi'], 'abc123')
        """
        reply = json.loads(
            self._call("api", f"repos/{SITE_REPO}/contents/{SITES_FILE}?ref={ref}")
        )
        sites = json.loads(base64.b64decode(reply["content"]))
        return [str(site) for site in sites], str(reply["sha"])

    def _add_to_branch(self) -> None:
        """Create a new branch from main and add the name to its list.

        Returns:
            None.

        Raises:
            RouteError: The branch is left over from before, or GitHub refused.

        Examples:
            >>> RouteRequest("cpi")._add_to_branch()  # doctest: +SKIP
        """
        main = self._call(
            "api", f"repos/{SITE_REPO}/git/ref/heads/main", "--jq", ".object.sha"
        )
        created = self.gh([
            "api",
            f"repos/{SITE_REPO}/git/refs",
            "-f",
            f"ref=refs/heads/{self.branch}",
            "-f",
            f"sha={main}",
        ])
        # A leftover branch may hold other changes, which merging would deploy.
        if "already exists" in created.stderr:
            msg = (
                f"The branch {self.branch} is already in {SITE_REPO} with no open "
                "pull request. Check it, delete it, then run this again: "
                f"gh api -X DELETE repos/{SITE_REPO}/git/refs/heads/{self.branch}"
            )
            raise RouteError(msg)
        if created.returncode != 0:
            msg = f"Could not create the branch: {created.stderr.strip()}"
            raise RouteError(msg)
        sites, version = self._read_sites(self.branch)
        text = json.dumps(sorted([*sites, self.name]), indent=2) + "\n"
        self._call(
            "api",
            "--method",
            "PUT",
            f"repos/{SITE_REPO}/contents/{SITES_FILE}",
            "-f",
            f"message=Add the {self.name} documentation site",
            "-f",
            f"content={base64.b64encode(text.encode()).decode()}",
            "-f",
            f"sha={version}",
            "-f",
            f"branch={self.branch}",
        )

    def _existing_pull_request(self) -> str:
        """Find an open pull request from this branch, and label it if needed.

        Returns:
            The pull request's address, or an empty string if there is none.

        Examples:
            >>> RouteRequest("cpi")._existing_pull_request()  # doctest: +SKIP
            ''
        """
        found = json.loads(
            self._call(
                "pr",
                "list",
                "--repo",
                SITE_REPO,
                "--head",
                self.branch,
                "--base",
                "main",
                "--json",
                "url,number,labels,isCrossRepository",
            )
        )
        for request in found:
            # A fork can use the same branch name.
            if request["isCrossRepository"]:
                continue
            if CHANGELOG_LABELS.isdisjoint(
                label["name"] for label in request["labels"]
            ):
                self._call(
                    "api",
                    f"repos/{SITE_REPO}/issues/{request['number']}/labels",
                    "-f",
                    "labels[]=maintenance",
                )
            return str(request["url"])
        return ""

    def open(self) -> str:
        """Open the pull request, unless there is nothing to do.

        Returns:
            A sentence saying what happened, with the pull request's address.

        Raises:
            RouteError: The name is unusable, the documentation is not published
                yet, or GitHub refused a change.

        Examples:
            >>> RouteRequest("Not A Name").open()  # doctest: +IGNORE_EXCEPTION_DETAIL
            Traceback (most recent call last):
            ...
            scripts.register_docs_route.RouteError: 'Not A Name' is not a usable site name. Use lowercase letters, numbers and hyphens.
        """
        if not re.fullmatch(r"[a-z0-9_-]+", self.name):
            msg = f"{self.name!r} is not a usable site name. Use lowercase letters, numbers, hyphens and underscores."
            raise RouteError(msg)
        sites, _ = self._read_sites("main")
        if self.name in sites:
            return (
                f"{self.name} already has a route: https://palewi.re/docs/{self.name}/"
            )
        if not self.published(self.name):
            msg = f"No home page found for {self.name} in the bucket. Publish the documentation first. A site with only nested pages needs a pull request made by hand: see TEMPLATE_SETUP.md."
            raise RouteError(msg)
        existing = self._existing_pull_request()
        if existing:
            return f"A pull request is already open: {existing}"
        self._add_to_branch()
        url = self._call(
            "pr",
            "create",
            "--repo",
            SITE_REPO,
            "--base",
            "main",
            "--head",
            self.branch,
            "--title",
            f"Add the {self.name} documentation site",
            "--body",
            f"Gives https://palewi.re/docs/{self.name}/ its route. Merging deploys it.",
            # palewi.re requires exactly one changelog label.
            "--label",
            "maintenance",
        )
        return f"Opened {url}. Merging it puts the site live."


def repository_name() -> str:
    """Ask GitHub for the name of the repository in the current folder.

    Returns:
        The repository's name, without its owner.

    Raises:
        RouteError: GitHub could not say.

    Examples:
        >>> repository_name()  # doctest: +SKIP
        'my-project'
    """
    result = run_gh(["repo", "view", "--json", "name", "--jq", ".name"])
    if result.returncode != 0:
        msg = f"Could not find the repository's name: {result.stderr.strip()}"
        raise RouteError(msg)
    return result.stdout.strip()


def main(argv: list[str] | None = None) -> int:
    """Run the command.

    Args:
        argv: Command-line arguments, or None to read them from the process.

    Returns:
        0 on success, 1 if the request could not be made.

    Examples:
        >>> main(["--name", "cpi"])  # doctest: +SKIP
        0
    """
    parser = argparse.ArgumentParser(description="Give a documentation site its route.")
    parser.add_argument("--name", help="Site name. Defaults to the repository's name.")
    args = parser.parse_args(argv)
    try:
        name = repository_name() if args.name is None else args.name
        print(RouteRequest(name).open())
    except (RouteError, OSError, subprocess.TimeoutExpired) as error:
        print(f"Error: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
