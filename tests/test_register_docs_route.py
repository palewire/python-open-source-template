"""Tests for scripts/register_docs_route.py, with a stand-in for GitHub."""

from __future__ import annotations

import base64
import json
import subprocess

import pytest

from scripts.register_docs_route import RouteError, RouteRequest


class FakeGitHub:
    """Answer the GitHub CLI calls the script makes, and remember them."""

    def __init__(self, sites: list[str], open_pr: str = "") -> None:
        self.files = {"main": sites}
        self.open_pr = open_pr
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        fields = dict(a.split("=", 1) for a in args if "=" in a and "?" not in a)
        out = ""
        if args[1].endswith("git/ref/heads/main"):
            out = "abc"
        elif args[1].endswith("git/refs"):
            self.files[fields["ref"].removeprefix("refs/heads/")] = self.files["main"]
        elif "?ref=" in args[1]:
            sites = json.dumps(self.files[args[1].split("?ref=")[1]]).encode()
            out = json.dumps({"content": base64.b64encode(sites).decode(), "sha": "v1"})
        elif args[1] == "--method":
            self.files[fields["branch"]] = json.loads(
                base64.b64decode(fields["content"])
            )
        elif args[:2] == ["pr", "list"]:
            out = self.open_pr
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


@pytest.mark.parametrize(
    ("sites", "open_pr", "expected"),
    [
        (["my-project"], "", "already has a route"),
        ([], "https://example.com/pull/2", "already open"),
    ],
)
def test_does_nothing_twice(sites: list[str], open_pr: str, expected: str) -> None:
    github = FakeGitHub(sites, open_pr)
    message = RouteRequest("my-project", gh=github, published=lambda name: True).open()

    assert expected in message
    assert not github.made_changes()


def test_waits_for_the_documentation_to_be_published() -> None:
    github = FakeGitHub([])
    with pytest.raises(RouteError, match="Publish the documentation first"):
        RouteRequest("my-project", gh=github, published=lambda name: False).open()

    assert not github.made_changes()
