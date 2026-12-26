"""Tests for scripts/dependabot_standard.py."""

from __future__ import annotations

import yaml

from scripts.dependabot_standard import (
    Checker,
    Generator,
    IgnoreBlocks,
    RepoFacts,
    Update,
)

AUTOMERGE = ".github/workflows/dependabot-automerge.yaml"


def test_detects_ecosystems_and_subfolders() -> None:
    files = [
        "uv.lock",
        "web/package.json",
        ".github/workflows/ci.yml",
        "node_modules/x/package.json",
    ]
    updates = RepoFacts("x", "main", files).updates()
    assert updates == [
        Update("uv", "/"),
        Update("npm", "/web"),
        Update("github-actions", "/"),
    ]


def test_pip_without_lock() -> None:
    assert RepoFacts("x", "main", ["requirements.txt"]).updates() == [
        Update("pip", "/")
    ]


def test_interval_depends_on_automerge() -> None:
    assert RepoFacts("x", "main", [AUTOMERGE]).interval == "weekly"
    assert RepoFacts("x", "main", []).interval == "monthly"


def test_frozen_repo_has_zero_limit() -> None:
    facts = RepoFacts("django-calaccess-raw-data", "main", ["uv.lock"])
    data = yaml.safe_load(Generator(facts).render())
    assert data["updates"][0]["open-pull-requests-limit"] == 0


def test_generated_file_has_no_drift() -> None:
    facts = RepoFacts("x", "main", ["uv.lock", AUTOMERGE, ".github/workflows/a.yaml"])
    assert Checker.drift(facts, Generator(facts).render()) == []


def test_ignore_block_is_kept() -> None:
    facts = RepoFacts("x", "main", ["uv.lock"])
    existing = Generator(facts).render() + (
        "    # Pinned: version 2 drops Python 3.12.\n"
        "    ignore:\n"
        '      - dependency-name: "foo"\n'
        '        versions: [">=2"]\n'
    )
    assert "# Pinned" in Generator(facts, existing).render()
    assert Checker.drift(facts, existing) == []


def test_unexplained_ignore_is_reported() -> None:
    facts = RepoFacts("x", "main", ["uv.lock"])
    text = Generator(facts).render() + '    ignore:\n      - dependency-name: "foo"\n'
    assert IgnoreBlocks.unexplained(text) == ["uv / foo"]
    assert any("ignore without a comment" in p for p in Checker.drift(facts, text))


def test_drift_reports_wrong_schedule_and_missing_file() -> None:
    facts = RepoFacts("x", "main", ["uv.lock"])
    bad = 'version: 2\nupdates:\n  - package-ecosystem: "uv"\n    directory: "/"\n    schedule:\n      interval: "daily"\n'
    assert "uv /: schedule differs" in Checker.drift(facts, bad)
    assert Checker.drift(facts, None) == ["missing .github/dependabot.yml"]


def test_exempt_repo_wants_no_file() -> None:
    assert Checker.drift(RepoFacts("kip", "main", ["uv.lock"]), None) == []
    assert Checker.drift(RepoFacts("kip", "main", []), "version: 2") != []


def test_directories_list_is_kept() -> None:
    facts = RepoFacts("x", "main", [".github/workflows/a.yml"])
    existing = (
        "version: 2\nupdates:\n"
        '  - package-ecosystem: "github-actions"\n'
        '    directories:\n      - "/"\n      - "/system"\n'
    )
    text = Generator(facts, existing).render()
    assert '      - "/system"' in text
    assert Checker.drift(facts, text) == []
