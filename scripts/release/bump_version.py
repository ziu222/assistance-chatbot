"""Bump or verify synchronized Semantic Versioning across Atlas workspace manifests."""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?$")

PYPROJECT_REL = Path("backend/pyproject.toml")
UV_LOCK_REL = Path("backend/uv.lock")
PACKAGE_JSON_RELS = (
    Path("frontend/package.json"),
    Path("widget/package.json"),
)
PACKAGE_LOCK_RELS = (
    Path("frontend/package-lock.json"),
    Path("widget/package-lock.json"),
)
BACKEND_PACKAGE_NAME = "assistance-chatbot-backend"


def normalize_version(raw: str) -> str:
    version = raw.strip().removeprefix("v")
    if not SEMVER_RE.fullmatch(version):
        raise ValueError(f"Invalid SemVer version {raw!r}; expected MAJOR.MINOR.PATCH[-prerelease]")
    return version


def _read_pyproject_version(path: Path) -> str:
    with path.open("rb") as f:
        data = tomllib.load(f)
    version = data.get("project", {}).get("version")
    if not isinstance(version, str) or not version:
        raise ValueError(f"{path} is missing [project].version")
    return version


def _read_uv_lock_version(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf'(name\s*=\s*"{re.escape(BACKEND_PACKAGE_NAME)}"\r?\nversion\s*=\s*")([^"]+)(")'
    )
    match = pattern.search(text)
    if not match:
        raise ValueError(f"{path} is missing package entry for {BACKEND_PACKAGE_NAME}")
    return match.group(2)


def _read_json_version(path: Path) -> tuple[str, str | None]:
    data = json.loads(path.read_text(encoding="utf-8"))
    top = data.get("version")
    if not isinstance(top, str) or not top:
        raise ValueError(f"{path} is missing top-level version")
    root_pkg = data.get("packages", {}).get("", {}).get("version")
    return top, root_pkg if isinstance(root_pkg, str) else None


def collect_versions(repo_root: Path) -> dict[str, str]:
    versions: dict[str, str] = {}
    versions[PYPROJECT_REL.as_posix()] = _read_pyproject_version(repo_root / PYPROJECT_REL)

    uv_lock = repo_root / UV_LOCK_REL
    if uv_lock.is_file():
        versions[UV_LOCK_REL.as_posix()] = _read_uv_lock_version(uv_lock)

    for rel in PACKAGE_JSON_RELS:
        top, _ = _read_json_version(repo_root / rel)
        versions[rel.as_posix()] = top

    for rel in PACKAGE_LOCK_RELS:
        lock_path = repo_root / rel
        if lock_path.is_file():
            top, root_pkg = _read_json_version(lock_path)
            versions[rel.as_posix()] = top
            if root_pkg is not None:
                versions[f'{rel.as_posix()}#packages[""]'] = root_pkg

    return versions


def check_versions(repo_root: Path, expected: str | None = None) -> str:
    versions = collect_versions(repo_root)
    for loc, ver in versions.items():
        if not SEMVER_RE.fullmatch(ver):
            raise ValueError(f"{loc} has invalid SemVer version {ver!r}")

    unique = set(versions.values())
    if len(unique) != 1:
        details = ", ".join(f"{k}={v}" for k, v in versions.items())
        raise ValueError(f"Workspace versions are out of sync: {details}")

    current = next(iter(unique))
    if expected is not None:
        normalized = normalize_version(expected)
        if current != normalized:
            raise ValueError(
                f"Workspace version {current!r} does not match expected {normalized!r}"
            )
    return current


def _replace_once(text: str, pattern: re.Pattern[str], replacement: str, label: str) -> str:
    updated, count = pattern.subn(replacement, text, count=1)
    if count != 1:
        raise ValueError(f"Could not locate version field in {label}")
    return updated


def _update_pyproject(path: Path, version: str) -> None:
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(r'(\[project\][\s\S]*?^version\s*=\s*")([^"]+)(")', re.MULTILINE)
    updated = _replace_once(text, pattern, rf"\g<1>{version}\g<3>", str(path))
    path.write_text(updated, encoding="utf-8", newline="\n")


def _update_uv_lock(path: Path, version: str) -> None:
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf'(name\s*=\s*"{re.escape(BACKEND_PACKAGE_NAME)}"\r?\nversion\s*=\s*")([^"]+)(")'
    )
    updated = _replace_once(text, pattern, rf"\g<1>{version}\g<3>", str(path))
    path.write_text(updated, encoding="utf-8", newline="\n")


def _update_package_json(path: Path, version: str) -> None:
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(r'("version"\s*:\s*")([^"]+)(")')
    updated = _replace_once(text, pattern, rf"\g<1>{version}\g<3>", str(path))
    path.write_text(updated, encoding="utf-8", newline="\n")


def _update_package_lock(path: Path, version: str) -> None:
    text = path.read_text(encoding="utf-8")
    top_pattern = re.compile(
        r'^(\{\r?\n\s*"name"\s*:\s*"[^"]+",\r?\n\s*"version"\s*:\s*")([^"]+)(")'
    )
    updated = _replace_once(text, top_pattern, rf"\g<1>{version}\g<3>", f"{path} (top-level)")
    root_pkg_pattern = re.compile(
        r'("packages"\s*:\s*\{\r?\n\s*""\s*:\s*\{\r?\n\s*"name"\s*:\s*"[^"]+",\r?\n\s*"version"\s*:\s*")([^"]+)(")'
    )
    updated = _replace_once(
        updated, root_pkg_pattern, rf"\g<1>{version}\g<3>", f'{path} (packages[""])'
    )
    path.write_text(updated, encoding="utf-8", newline="\n")


def bump_version(version: str, repo_root: Path) -> list[Path]:
    normalized = normalize_version(version)
    touched: list[Path] = []

    pyproject_path = repo_root / PYPROJECT_REL
    _update_pyproject(pyproject_path, normalized)
    touched.append(pyproject_path)

    uv_lock_path = repo_root / UV_LOCK_REL
    if uv_lock_path.is_file():
        _update_uv_lock(uv_lock_path, normalized)
        touched.append(uv_lock_path)

    for rel in PACKAGE_JSON_RELS:
        pkg_path = repo_root / rel
        _update_package_json(pkg_path, normalized)
        touched.append(pkg_path)

    for rel in PACKAGE_LOCK_RELS:
        lock_path = repo_root / rel
        if lock_path.is_file():
            _update_package_lock(lock_path, normalized)
            touched.append(lock_path)

    check_versions(repo_root, expected=normalized)
    return touched


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Bump or verify synchronized SemVer versions across Atlas manifests"
    )
    parser.add_argument(
        "version",
        nargs="?",
        help="Target SemVer version (e.g. 1.1.0 or v1.1.0). Omit when using --check.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify all workspace manifests and lockfiles share the same valid SemVer version.",
    )
    parser.add_argument(
        "--expected",
        help="Optional expected version when running --check (e.g. v1.1.0 or 1.1.0).",
    )
    parser.add_argument("--repo-root", default=".", help="Repository root path")
    args = parser.parse_args()

    repo_root = Path(args.repo_root).resolve()

    try:
        if args.check:
            current = check_versions(repo_root, expected=args.expected)
            print(f"OK: workspace manifests and lockfiles are synchronized at {current}")
            return 0

        if not args.version:
            parser.error("version is required unless --check is specified")

        touched = bump_version(args.version, repo_root)
        normalized = normalize_version(args.version)
        rels = ", ".join(p.relative_to(repo_root).as_posix() for p in touched)
        print(f"OK: bumped workspace version to {normalized} ({rels})")
        return 0
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
