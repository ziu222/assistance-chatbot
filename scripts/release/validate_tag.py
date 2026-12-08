"""Validate a Semantic Versioning release tag and workspace manifests."""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

SEMVER_TAG_RE = re.compile(r"^v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?$")
SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?$")


def validate_tag(
    tag: str,
    repo_root: Path,
    *,
    match_manifest: bool = False,
    check_changelog: bool = False,
) -> None:
    if not SEMVER_TAG_RE.fullmatch(tag):
        raise ValueError(f"Invalid SemVer tag {tag!r}; expected vMAJOR.MINOR.PATCH[-prerelease]")

    pyproject_path = repo_root / "backend" / "pyproject.toml"
    with pyproject_path.open("rb") as f:
        pyproject = tomllib.load(f)
    project = pyproject.get("project", {})
    if not project.get("name"):
        raise ValueError("backend/pyproject.toml is missing [project].name")
    backend_version = project.get("version")
    if not isinstance(backend_version, str) or not SEMVER_RE.fullmatch(backend_version):
        raise ValueError(
            f"backend/pyproject.toml has invalid [project].version {backend_version!r}"
        )

    versions: dict[str, str] = {"backend/pyproject.toml": backend_version}

    for pkg_rel in ("frontend/package.json", "widget/package.json"):
        pkg_path = repo_root / pkg_rel
        data = json.loads(pkg_path.read_text(encoding="utf-8"))
        if not data.get("name"):
            raise ValueError(f"{pkg_rel} is missing name")
        pkg_version = data.get("version")
        if not isinstance(pkg_version, str) or not SEMVER_RE.fullmatch(pkg_version):
            raise ValueError(f"{pkg_rel} has invalid version {pkg_version!r}")
        versions[pkg_rel] = pkg_version

    unique_versions = set(versions.values())
    if len(unique_versions) != 1:
        details = ", ".join(f"{k}={v}" for k, v in versions.items())
        raise ValueError(f"Workspace manifest versions are out of sync: {details}")

    manifest_version = next(iter(unique_versions))
    tag_version = tag[1:]
    if match_manifest and manifest_version != tag_version:
        raise ValueError(
            f"Release tag {tag!r} does not match workspace manifest version {manifest_version!r}"
        )

    if check_changelog:
        changelog_path = repo_root / "CHANGELOG.md"
        if not changelog_path.is_file():
            raise ValueError("CHANGELOG.md is missing")
        changelog_text = changelog_path.read_text(encoding="utf-8")
        heading_re = re.compile(rf"^## \[{re.escape(tag_version)}\]", re.MULTILINE)
        if not heading_re.search(changelog_text):
            raise ValueError(
                f"CHANGELOG.md is missing a '## [{tag_version}]' release heading for tag {tag}"
            )


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate SemVer release tag")
    parser.add_argument("--tag", required=True, help="Release tag (e.g. v1.0.0)")
    parser.add_argument("--repo-root", default=".", help="Repository root path")
    parser.add_argument(
        "--match-manifest",
        action="store_true",
        help="Require the tag version to match backend/frontend/widget manifest versions",
    )
    parser.add_argument(
        "--check-changelog",
        action="store_true",
        help="Require CHANGELOG.md to contain a heading for the release tag",
    )
    args = parser.parse_args()

    try:
        validate_tag(
            args.tag,
            Path(args.repo_root).resolve(),
            match_manifest=args.match_manifest,
            check_changelog=args.check_changelog,
        )
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"OK: release tag {args.tag} and workspace manifests are valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
