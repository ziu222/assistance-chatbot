"""Validate a Semantic Versioning release tag and workspace manifests."""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

SEMVER_TAG_RE = re.compile(r"^v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?$")


def validate_tag(tag: str, repo_root: Path) -> None:
    if not SEMVER_TAG_RE.fullmatch(tag):
        raise ValueError(f"Invalid SemVer tag {tag!r}; expected vMAJOR.MINOR.PATCH[-prerelease]")

    pyproject_path = repo_root / "backend" / "pyproject.toml"
    with pyproject_path.open("rb") as f:
        pyproject = tomllib.load(f)
    if not pyproject.get("project", {}).get("name"):
        raise ValueError("backend/pyproject.toml is missing [project].name")

    for pkg_rel in ("frontend/package.json", "widget/package.json"):
        pkg_path = repo_root / pkg_rel
        data = json.loads(pkg_path.read_text(encoding="utf-8"))
        if not data.get("name"):
            raise ValueError(f"{pkg_rel} is missing name")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate SemVer release tag")
    parser.add_argument("--tag", required=True, help="Release tag (e.g. v1.0.0)")
    parser.add_argument("--repo-root", default=".", help="Repository root path")
    args = parser.parse_args()

    try:
        validate_tag(args.tag, Path(args.repo_root).resolve())
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"OK: release tag {args.tag} and workspace manifests are valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
