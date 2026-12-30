"""Tests for scripts/register_docs_route.py, with a stand-in for GitHub."""

from __future__ import annotations

import base64
import json
import subprocess

import pytest

from scripts.register_docs_route import RouteError, RouteRequest, main


class FakeGitHub:
    """Answer the GitHub CLI calls the script makes, and remember them."""

    def __init__(
        self,
        sites: list[str],
        open_prs: list[dict] | None = None,
        leftover_branch: bool = False,
    ) -> None:
        self.files = {"main": sites}
        self.open_prs = open_prs or []
        self.leftover_branch = leftover_branch
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        fields = dict(a.split("=", 1) for a in args if "=" in a and "?" not in a)
        out = ""
        if args[1].endswith("git/ref/heads/main"):
            out = "abc"
        elif args[1].endswith("git/refs"):
            if self.leftover_branch:
                return subprocess.CompletedProcess(
                    args, 1, "", "Reference already exists"
                )
            self.files[fields["ref"].removeprefix("refs/heads/")] = self.files["main"]
        elif "?ref=" in args[1]:
            sites = json.dumps(self.files[args[1].split("?ref=")[1]]).encode()
            out = json.dumps({"content": base64.b64encode(sites).decode(), "sha": "v1"})
        elif args[1] == "--method":
            self.files[fields["branch"]] = json.loads(
                base64.b64decode(fields["content"])
            )
        elif args[:2] == ["pr", "list"]:
            out = json.dumps(self.open_prs)
        elif args[:2] == ["pr", "create"]:
            out = "https://github.com/palewire/palewi.re/pull/1"
        return subprocess.CompletedProcess(args, 0, out, "")

    def made_changes(self) -> bool:
        return any(c[:2] == ["pr", "create"] or "-f" in c for c in self.calls)


def test_opens_a_pull_request_adding_the_name_in_order() -> None:
    github = FakeGitHub(["alpha", "zulu"])
    message = RouteRequest("my-project", gh=github, published=lambda name: True).open()

    assert "pull/1" in message
    assert github.files["add-docs-route-my-project"] == ["alpha", "my-project", "zulu"]
    assert github.files["main"] == ["alpha", "zulu"]
    assert "maintenance" in github.calls[-1]


def pull_request(*labels: str, fork: bool = False) -> dict:
    return {
        "url": "https://example.com/pull/2",
        "number": 2,
        "labels": [{"name": label} for label in labels],
        "isCrossRepository": fork,
    }


@pytest.mark.parametrize(
    ("sites", "open_prs", "expected"),
    [
        (["my_project"], [], "already has a route"),
        ([], [pull_request("maintenance")], "already open"),
    ],
)
def test_does_nothing_twice(
    sites: list[str], open_prs: list[dict], expected: str
) -> None:
    github = FakeGitHub(sites, open_prs)
    message = RouteRequest("my_project", gh=github, published=lambda name: True).open()

    assert expected in message
    assert not github.made_changes()


def test_labels_an_open_pull_request_that_has_none() -> None:
    github = FakeGitHub([], [pull_request()])
    RouteRequest("my-project", gh=github, published=lambda name: True).open()

    assert github.calls[-1][1].endswith("issues/2/labels")


def test_ignores_a_pull_request_from_a_fork() -> None:
    github = FakeGitHub([], [pull_request(fork=True)])
    message = RouteRequest("my-project", gh=github, published=lambda name: True).open()

    assert "Opened" in message


def test_refuses_a_leftover_branch() -> None:
    github = FakeGitHub([], leftover_branch=True)
    with pytest.raises(RouteError, match="delete it"):
        RouteRequest("my-project", gh=github, published=lambda name: True).open()

    assert not any(c[:2] == ["pr", "create"] or "PUT" in c for c in github.calls)


def test_rejects_an_empty_name(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--name", ""]) == 1
    assert "not a usable site name" in capsys.readouterr().out


def test_waits_for_the_documentation_to_be_published() -> None:
    github = FakeGitHub([])
    with pytest.raises(RouteError, match="Publish the documentation first"):
        RouteRequest("my-project", gh=github, published=lambda name: False).open()

    assert not github.made_changes()
