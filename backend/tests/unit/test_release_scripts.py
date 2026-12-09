"""Unit tests for release version bump and tag validation scripts."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_script(name: str) -> ModuleType:
    path = REPO_ROOT / "scripts" / "release" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"release_{name}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bump_mod = _load_script("bump_version")
validate_mod = _load_script("validate_tag")


def _make_workspace(tmp_path: Path, version: str = "1.0.0") -> Path:
    (tmp_path / "backend").mkdir(parents=True)
    (tmp_path / "frontend").mkdir(parents=True)
    (tmp_path / "widget").mkdir(parents=True)

    (tmp_path / "backend" / "pyproject.toml").write_text(
        f'[project]\nname = "assistance-chatbot-backend"\nversion = "{version}"\n',
        encoding="utf-8",
    )
    (tmp_path / "backend" / "uv.lock").write_text(
        '[[package]]\nname = "other-pkg"\nversion = "9.9.9"\n\n'
        '[[package]]\nname = "assistance-chatbot-backend"\n'
        f'version = "{version}"\nsource = {{ editable = "." }}\n',
        encoding="utf-8",
    )
    for rel, pkg_name in (
        ("frontend", "atlas-admin-inbox"),
        ("widget", "atlas-webchat-widget"),
    ):
        (tmp_path / rel / "package.json").write_text(
            json.dumps({"name": pkg_name, "private": True, "version": version}, indent=2) + "\n",
            encoding="utf-8",
        )
        (tmp_path / rel / "package-lock.json").write_text(
            json.dumps(
                {
                    "name": pkg_name,
                    "version": version,
                    "lockfileVersion": 3,
                    "packages": {
                        "": {"name": pkg_name, "version": version},
                        "node_modules/dep": {"version": "2.0.0"},
                    },
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    (tmp_path / "CHANGELOG.md").write_text(
        f"# Changelog\n\n## [Unreleased]\n\n## [{version}] - 2026-12-08\n",
        encoding="utf-8",
    )
    return tmp_path


def test_bump_version_updates_all_manifests_and_lockfiles(tmp_path: Path) -> None:
    ws = _make_workspace(tmp_path, "1.0.0")
    touched = bump_mod.bump_version("v1.2.3", ws)
    assert len(touched) == 6
    assert bump_mod.check_versions(ws, expected="1.2.3") == "1.2.3"
    # Unrelated dependency versions must remain intact.
    assert 'version = "9.9.9"' in (ws / "backend" / "uv.lock").read_text(encoding="utf-8")
    lock_data = json.loads((ws / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    assert lock_data["packages"]["node_modules/dep"]["version"] == "2.0.0"


def test_check_versions_detects_drift(tmp_path: Path) -> None:
    ws = _make_workspace(tmp_path, "1.1.0")
    pkg = ws / "widget" / "package.json"
    pkg.write_text(pkg.read_text(encoding="utf-8").replace("1.1.0", "1.0.0"), encoding="utf-8")
    with pytest.raises(ValueError, match="out of sync"):
        bump_mod.check_versions(ws)


def test_validate_tag_match_manifest_and_changelog(tmp_path: Path) -> None:
    ws = _make_workspace(tmp_path, "1.1.0")
    validate_mod.validate_tag("v1.1.0", ws, match_manifest=True, check_changelog=True)

    with pytest.raises(ValueError, match="does not match"):
        validate_mod.validate_tag("v1.2.0", ws, match_manifest=True)

    (ws / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="CHANGELOG.md is missing"):
        validate_mod.validate_tag("v1.1.0", ws, match_manifest=True, check_changelog=True)


def test_live_repo_manifests_and_changelog_are_valid() -> None:
    current = bump_mod.check_versions(REPO_ROOT)
    validate_mod.validate_tag(f"v{current}", REPO_ROOT, match_manifest=True, check_changelog=True)
