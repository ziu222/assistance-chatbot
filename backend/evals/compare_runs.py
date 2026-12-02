"""So sánh hai file `--raw` (JSONL) theo cặp bằng kiểm định McNemar và khoảng tin cậy Wilson 95%.

uv run python backend/evals/compare_runs.py before.jsonl after.jsonl [--out cmp.md]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[0] / "src"))
sys.path.insert(0, str(ROOT))

from scoring import DIMENSIONS, mcnemar_compare, wilson_ci  # noqa: E402


def load_raw_scores(path: Path) -> dict[str, dict[str, bool | None]]:
    out: dict[str, dict[str, bool | None]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        key = f"{rec['id']}#r{rec['repeat']}" if "repeat" in rec else rec["id"]
        out[key] = rec["score"]
    return out


def _fmt(ok: int, n: int) -> str:
    ci = wilson_ci(ok, n)
    if ci is None:
        return "—"
    lo, hi = ci
    return f"{ok / n:.0%} ({ok}/{n}, {lo:.0%}–{hi:.0%})"


def render_comparison(
    label_a: str,
    label_b: str,
    run_a: dict[str, dict[str, bool | None]],
    run_b: dict[str, dict[str, bool | None]],
) -> str:
    cmp = mcnemar_compare(run_a, run_b)
    shared = len(set(run_a) & set(run_b))
    lines = [
        f"# So sánh theo cặp: `{label_a}` vs `{label_b}`",
        "",
        f"- Số ca ghép cặp: **{shared}** (A={len(run_a)}, B={len(run_b)}).",
        "- Kiểm định McNemar hai phía trên các cặp khác biệt (`0→1` cải thiện vs `1→0` tụt).",
        "",
        "| Chiều | Cặp | Bản A (CI95) | Bản B (CI95) | Cải thiện (0→1) | Tụt (1→0) | McNemar p |",
        "|---|---:|---|---|---:|---:|---:|",
    ]
    for dim in DIMENSIONS:
        d = cmp[dim]
        p_str = f"**{d['p_value']:.4f}**" if d["p_value"] < 0.05 else f"{d['p_value']:.4f}"
        lines.append(
            f"| {dim} | {d['paired']} | {_fmt(d['a_ok'], d['paired'])} | "
            f"{_fmt(d['b_ok'], d['paired'])} | {d['improved']} | {d['regressed']} | {p_str} |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_a", help="file jsonl bản trước (--raw)")
    ap.add_argument("run_b", help="file jsonl bản sau (--raw)")
    ap.add_argument("--out", help="ghi bảng markdown ra file")
    args = ap.parse_args()

    path_a, path_b = Path(args.run_a), Path(args.run_b)
    md = render_comparison(
        path_a.name, path_b.name, load_raw_scores(path_a), load_raw_scores(path_b)
    )
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
