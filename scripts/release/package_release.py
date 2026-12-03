"""Package deterministic release artifacts and SHA256SUMS.txt for Atlas."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import shutil
import sys
import tarfile
from pathlib import Path

MAX_LOADER_GZIP_BYTES = 4096  # ADR-0017 / roadmap budget: loader.js <= 4 kB gzip
REQUIRED_WIDGET_FILES = ("loader.js", "app.js", "app.css")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_release_bundle(tag: str, repo_root: Path, out_dir: Path) -> list[Path]:
    widget_dist = repo_root / "widget" / "dist"
    for name in REQUIRED_WIDGET_FILES:
        if not (widget_dist / name).is_file():
            raise FileNotFoundError(
                f"Missing {widget_dist / name}; run 'npm run build' in widget/ first"
            )

    loader_bytes = (widget_dist / "loader.js").read_bytes()
    loader_gzip_size = len(gzip.compress(loader_bytes, compresslevel=9))
    if loader_gzip_size > MAX_LOADER_GZIP_BYTES:
        raise ValueError(
            f"loader.js gzip size {loader_gzip_size}B exceeds budget {MAX_LOADER_GZIP_BYTES}B"
        )

    compose_src = repo_root / "deploy" / "local" / "compose.prod.yaml"
    if not compose_src.is_file():
        raise FileNotFoundError(f"Missing {compose_src}")

    out_dir.mkdir(parents=True, exist_ok=True)
    artifacts: list[Path] = []

    # 1. Standalone versioned loader script
    loader_out = out_dir / f"loader-{tag}.js"
    shutil.copyfile(widget_dist / "loader.js", loader_out)
    artifacts.append(loader_out)

    # 2. Deterministic widget bundle tarball
    tar_out = out_dir / f"atlas-widget-{tag}.tar.gz"
    with tarfile.open(tar_out, "w:gz") as tf:
        for name in REQUIRED_WIDGET_FILES:
            src = widget_dist / name
            info = tf.gettarinfo(str(src), arcname=name)
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            info.mtime = 0
            with src.open("rb") as fh:
                tf.addfile(info, fh)
    artifacts.append(tar_out)

    # 3. Release-pinned compose.prod.yaml (replaces :latest with version tag)
    version = tag.lstrip("v")
    compose_text = compose_src.read_text(encoding="utf-8").replace(
        ":latest}", f":{version}}}"
    )
    compose_out = out_dir / "compose.prod.yaml"
    compose_out.write_text(compose_text, encoding="utf-8", newline="\n")
    artifacts.append(compose_out)

    # 4. SHA256SUMS.txt
    checksum_lines = [
        f"{sha256_file(path)}  {path.name}"
        for path in sorted(artifacts, key=lambda p: p.name)
    ]
    sums_out = out_dir / "SHA256SUMS.txt"
    sums_out.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8", newline="\n")
    artifacts.append(sums_out)

    print(
        f"OK: packaged {len(artifacts)} release files in {out_dir} "
        f"(loader.js gzip = {loader_gzip_size}B / {MAX_LOADER_GZIP_BYTES}B)"
    )
    return artifacts


def main() -> int:
    parser = argparse.ArgumentParser(description="Package Atlas release artifacts")
    parser.add_argument("--tag", required=True, help="Release tag (e.g. v1.0.0)")
    parser.add_argument("--repo-root", default=".", help="Repository root path")
    parser.add_argument("--out-dir", required=True, help="Output directory for release artifacts")
    args = parser.parse_args()

    try:
        build_release_bundle(
            args.tag, Path(args.repo_root).resolve(), Path(args.out_dir).resolve()
        )
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
