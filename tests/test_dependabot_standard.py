"""Tests for scripts/dependabot_standard.py."""

from __future__ import annotations

import yaml

from scripts.dependabot_standard import (
    Checker,
    ExistingFile,
    Generator,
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


def without_ignores(facts: RepoFacts) -> str:
    """Render a file and cut off the standard ignore block."""
    out = Generator(facts).render()
    return out[: out.index("    ignore:")]


def test_ignore_block_is_kept() -> None:
    facts = RepoFacts("x", "main", ["uv.lock"])
    existing = without_ignores(facts) + (
        "    # Pinned: version 2 drops Python 3.12.\n"
        "    ignore:\n"
        '      - dependency-name: "foo"\n'
        '        versions: [">=2"]\n'
    )
    assert "# Pinned" in Generator(facts, existing).render()
    out = Generator(facts, existing).render()
    assert Checker.drift(facts, out) == []


def test_unexplained_ignore_is_reported() -> None:
    facts = RepoFacts("x", "main", ["uv.lock"])
    text = without_ignores(facts) + '    ignore:\n      - dependency-name: "foo"\n'
    assert ExistingFile(text).unexplained() == ["uv / foo"]
    assert any("ignore without a comment" in p for p in Checker.drift(facts, text))


def test_drift_reports_wrong_schedule_and_missing_file() -> None:
    facts = RepoFacts("x", "main", ["uv.lock"])
    bad = 'version: 2\nupdates:\n  - package-ecosystem: "uv"\n    directory: "/"\n    schedule:\n      interval: "daily"\n'
    assert "uv /: schedule differs" in Checker.drift(facts, bad)
    assert Checker.drift(facts, None) == ["missing .github/dependabot.yml"]


def test_exempt_repo_wants_no_file() -> None:
    assert Checker.drift(RepoFacts("kip", "main", ["uv.lock"]), None) == []
    assert Checker.drift(RepoFacts("kip", "main", []), "version: 2") != []


UV = RepoFacts("x", "main", ["uv.lock"])


def test_odd_layouts_keep_ignore_rules() -> None:
    text = (
        "version: 2\nupdates:\n"
        "- directory: /\n  package-ecosystem: uv\n"
        "  ignore: # Pinned for Python 3.11.\n"
        "  - dependency-name: foo\n    versions: ['>=2']\n"
    )
    out = Generator(UV, text).render()
    assert "Pinned for Python 3.11" in out
    assert '"versions": ' not in out
    assert 'versions: [">=2"]' in out
    assert not any("ignore" in p for p in Checker.drift(UV, out))


def test_ignore_kept_for_every_listed_folder() -> None:
    facts = RepoFacts("x", "main", ["web/package.json", "api/package.json"])
    text = (
        "version: 2\nupdates:\n"
        '  - package-ecosystem: "npm"\n    directories: ["/web", "/api"]\n'
        '    ignore:\n      # Because.\n      - dependency-name: "foo"\n'
    )
    out = Generator(facts, text).render()
    assert out.count("# Because.") == 2
    assert Checker.drift(facts, out) == []


def test_inline_comment_explains_a_rule() -> None:
    text = (
        "version: 2\nupdates:\n"
        '  - package-ecosystem: "uv"\n    directory: "/"\n'
        "    ignore:\n"
        "      - dependency-name: foo # Pinned for API compatibility\n"
    )
    assert ExistingFile(text).unexplained() == []
    assert "Pinned for API compatibility" in Generator(UV, text).render()


def test_non_default_target_branch_is_kept() -> None:
    text = (
        "version: 2\nupdates:\n"
        '  - package-ecosystem: "uv"\n    directory: "/"\n    target-branch: stable\n'
    )
    assert 'target-branch: "stable"' in Generator(UV, text).render()
    main = text.replace("stable", "main")
    assert "target-branch" not in Generator(UV, main).render()


def test_removed_folder_is_flagged() -> None:
    facts = RepoFacts("x", "main", ["web/package.json"])
    text = (
        "version: 2\nupdates:\n"
        '  - package-ecosystem: "npm"\n    directories: ["/web", "/removed"]\n'
    )
    assert "entry npm /removed has no manifest" in Checker.drift(facts, text)


def test_composite_action_folder_is_found() -> None:
    facts = RepoFacts("x", "main", ["system/action.yml"])
    assert Update("github-actions", "/system") in facts.updates()


def test_exempt_repo_generates_nothing() -> None:
    assert Generator(RepoFacts("kip", "main", ["uv.lock"])).render() == ""


def test_invalid_yaml_is_reported() -> None:
    assert Checker.drift(UV, "updates: [")[0].startswith("invalid YAML")
    assert Checker.drift(UV, "version: 2\nupdates: 3\n") != []


def test_existing_file_with_nothing_to_update_is_drift() -> None:
    facts = RepoFacts("x", "main", [])
    assert Checker.drift(facts, "version: 2\nupdates: []\n") != []
    assert Checker.drift(RepoFacts("kip", "main", []), "") != []


def test_version_is_required() -> None:
    text = Generator(UV).render().replace("version: 2", "version: 1")
    assert "version should be 2" in Checker.drift(UV, text)


def test_python_entries_get_the_standard_ignores() -> None:
    facts = RepoFacts("x", "main", ["uv.lock", "package.json"])
    out = Generator(facts).render()
    assert out.count('dependency-name: "docutils"') == 1
    assert out.count('dependency-name: "soupsieve"') == 1
    assert Checker.drift(facts, out) == []


def test_missing_standard_ignore_is_drift() -> None:
    facts = RepoFacts("x", "main", ["uv.lock"])
    out = Generator(facts).render()
    assert Checker.drift(facts, out) == []
    old = without_ignores(facts)
    assert any("docutils" in p for p in Checker.drift(facts, old))


def test_frozen_repo_gets_no_standard_ignores() -> None:
    facts = RepoFacts("django-calaccess-x", "main", ["Pipfile"])
    assert "docutils" not in Generator(facts).render()


def test_narrower_own_rule_does_not_replace_the_standard_one() -> None:
    facts = RepoFacts("x", "main", ["uv.lock"])
    existing = without_ignores(facts) + (
        "    ignore:\n      # Because.\n"
        '      - dependency-name: "docutils"\n'
        '        versions: [">=0.22, <0.23"]\n'
    )
    out = Generator(facts, existing).render()
    assert out.count('dependency-name: "docutils"') == 2
    assert any("docutils" in p for p in Checker.drift(facts, existing))
    assert Checker.drift(facts, out) == []


def test_blanket_own_rule_replaces_the_standard_one() -> None:
    facts = RepoFacts("x", "main", ["uv.lock"])
    existing = without_ignores(facts) + (
        '    ignore:\n      # Because.\n      - dependency-name: "docutils"\n'
    )
    assert Generator(facts, existing).render().count('"docutils"') == 1
