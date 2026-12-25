"""Tests for the Dependabot auto-merge rules. run.sh is tested by its test.sh."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ACTION = Path(__file__).parents[1] / ".github" / "actions" / "dependabot-automerge"


def load_rules():
    spec = importlib.util.spec_from_file_location(
        "automerge_rules", ACTION / "rules.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


rules = load_rules()


def row(kind: str, old: str, new: str, name: str = "pkg") -> dict[str, str]:
    return {
        "dependencyName": name,
        "updateType": f"version-update:semver-{kind}" if kind else "",
        "prevVersion": old,
        "newVersion": new,
    }


def problems(
    *rows: dict,
    commits: str = "dependabot[bot]\ttrue",
    checks: str = "ci-ok\ncopilot-reviewed",
):
    pr = rules.PullRequest.from_text(json.dumps(rows), commits, checks)
    return pr.problems()


@pytest.mark.unit
@pytest.mark.parametrize(
    ("kind", "old", "new"),
    [
        ("patch", "1.2.3", "1.2.4"),
        ("minor", "1.2.3", "1.3.0"),
        ("patch", "0.15.1", "0.15.2"),
        ("minor", "v4.1", "v4.2"),
        ("patch", "2.9.0", "2.9.0.post1"),
    ],
)
def test_routine_updates_merge(kind: str, old: str, new: str) -> None:
    assert problems(row(kind, old, new)) == []


@pytest.mark.unit
@pytest.mark.parametrize(
    ("kind", "old", "new"),
    [
        ("major", "1.2.3", "2.0.0"),
        ("minor", "0.15.1", "0.18.0"),
        ("minor", "1.0.0", "2.0.0"),
        ("", "1.0.0", "1.0.1"),
        ("patch", "", "1.0.1"),
        ("patch", "1.0.0", ""),
        ("patch", "08c6903cd8c0fde910a37f88322edcfb5dd907a8", "1.0.1"),
    ],
)
def test_other_updates_wait(kind: str, old: str, new: str) -> None:
    assert problems(row(kind, old, new))


@pytest.mark.unit
def test_one_risky_package_holds_a_whole_group() -> None:
    found = problems(row("patch", "1.0.0", "1.0.1"), row("major", "1.0", "2.0", "big"))
    assert found == ["big: not a patch or minor update"]


@pytest.mark.unit
@pytest.mark.parametrize(
    "commits",
    ["", "dependabot[bot]\tfalse", "dependabot[bot]\ttrue\nsomeone\ttrue"],
)
def test_other_commits_stop_the_merge(commits: str) -> None:
    assert problems(row("patch", "1.0.0", "1.0.1"), commits=commits)


@pytest.mark.unit
@pytest.mark.parametrize("checks", ["Build", "ci-ok", "copilot-reviewed"])
def test_a_branch_without_both_required_checks_never_merges(checks: str) -> None:
    assert problems(row("patch", "1.0.0", "1.0.1"), checks=checks)


@pytest.mark.unit
@pytest.mark.parametrize("metadata", ["", "[]", "null", "{}", '[{"x": 1}]'])
def test_unreadable_metadata_never_merges(metadata: str) -> None:
    pr = rules.PullRequest.from_text(
        metadata, "dependabot[bot]\ttrue", "ci-ok\ncopilot-reviewed"
    )
    assert pr.problems()
