"""Gói kiến thức mẫu theo ngành hàng (Copy-on-Apply) và khóa chống placeholder chưa điền.

Hàm thuần + nạp file TOML tĩnh trong repo. Gói mẫu không bao giờ chạy trực tiếp ở runtime và
không chứa số liệu giả; chủ shop điền thông tin thật rồi duyệt trước khi phát hành.
"""

import re
import tomllib
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.knowledge.domain.topics import TOPICS

PACKS_DIR = Path(__file__).resolve().parents[1] / "packs"
_PACK_ORDER = ("general_retail", "fashion", "cosmetics", "electronics_home")
_PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")


class UnfilledPlaceholdersError(ValueError):
    """Chặn duyệt/phát hành mục tri thức còn biến giữ chỗ `{{...}}` chưa điền."""

    def __init__(self, placeholders: list[str]) -> None:
        self.placeholders = placeholders
        super().__init__(f"unfilled placeholders: {', '.join(placeholders)}")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PackPlaceholder(_Strict):
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{1,40}$")
    label: str = Field(min_length=1, max_length=120)
    example: str = Field(min_length=1, max_length=200)


class PackFaq(_Strict):
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{1,60}$")
    question: str = Field(min_length=1, max_length=500)
    answer: str = Field(min_length=1, max_length=4000)
    topics: tuple[str, ...] = Field(default_factory=tuple)

    @model_validator(mode="after")
    def _check_topics(self) -> "PackFaq":
        unknown = [t for t in self.topics if t not in TOPICS]
        if unknown:
            raise ValueError(f"unknown topics in faq {self.key}: {unknown}")
        return self


class StarterPack(_Strict):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{1,40}$")
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=500)
    placeholders: tuple[PackPlaceholder, ...] = Field(default_factory=tuple)
    faqs: tuple[PackFaq, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_pack(self) -> "StarterPack":
        placeholder_keys = [p.key for p in self.placeholders]
        if len(placeholder_keys) != len(set(placeholder_keys)):
            raise ValueError(f"duplicate placeholder keys in pack {self.id}")
        faq_keys = [f.key for f in self.faqs]
        if len(faq_keys) != len(set(faq_keys)):
            raise ValueError(f"duplicate faq keys in pack {self.id}")
        declared = set(placeholder_keys)
        for faq in self.faqs:
            used = set(find_unfilled_placeholders(faq.question)) | set(
                find_unfilled_placeholders(faq.answer)
            )
            undeclared = sorted(used - declared)
            if undeclared:
                raise ValueError(
                    f"undeclared placeholders in pack {self.id} faq {faq.key}: {undeclared}"
                )
        return self


@dataclass(frozen=True)
class RenderedFaq:
    key: str
    question: str
    answer: str
    topics: tuple[str, ...]
    unfilled_placeholders: tuple[str, ...]


def find_unfilled_placeholders(*texts: str) -> list[str]:
    """Trả danh sách tên biến `{{...}}` còn sót (không trùng, giữ thứ tự xuất hiện)."""
    found: list[str] = []
    seen: set[str] = set()
    for text in texts:
        for match in _PLACEHOLDER_RE.finditer(text):
            name = match.group(1)
            if name not in seen:
                seen.add(name)
                found.append(name)
    return found


def _substitute(text: str, values: Mapping[str, str]) -> str:
    def repl(match: re.Match[str]) -> str:
        name = match.group(1)
        val = (values.get(name) or "").strip()
        return val if val else match.group(0)

    return _PLACEHOLDER_RE.sub(repl, text)


def render_pack(
    pack: StarterPack,
    values: Mapping[str, str],
    selected_keys: Collection[str] | None = None,
) -> list[RenderedFaq]:
    """Điền các biến đã có giá trị vào gói mẫu; biến chưa điền giữ nguyên `{{...}}`."""
    if selected_keys is not None:
        valid_keys = {faq.key for faq in pack.faqs}
        unknown = sorted(set(selected_keys) - valid_keys)
        if unknown:
            raise ValueError(f"unknown faq keys: {', '.join(unknown)}")
        selected_set = set(selected_keys)
        faqs = [faq for faq in pack.faqs if faq.key in selected_set]
    else:
        faqs = list(pack.faqs)

    rendered: list[RenderedFaq] = []
    for faq in faqs:
        question = _substitute(faq.question, values)
        answer = _substitute(faq.answer, values)
        unfilled = tuple(find_unfilled_placeholders(question, answer))
        rendered.append(
            RenderedFaq(
                key=faq.key,
                question=question,
                answer=answer,
                topics=faq.topics,
                unfilled_placeholders=unfilled,
            )
        )
    return rendered


@cache
def load_packs() -> dict[str, StarterPack]:
    """Nạp mọi `*.toml` trong `packs/`. File lỗi ⇒ ném lỗi ngay (không bỏ qua im lặng)."""
    raw_packs: dict[str, StarterPack] = {}
    for path in sorted(PACKS_DIR.glob("*.toml")):
        with path.open("rb") as f:
            pack = StarterPack.model_validate(tomllib.load(f))
        if pack.id in raw_packs:
            raise ValueError(f"duplicate pack id {pack.id} ({path.name})")
        raw_packs[pack.id] = pack

    ordered: dict[str, StarterPack] = {}
    for pid in _PACK_ORDER:
        if pid in raw_packs:
            ordered[pid] = raw_packs[pid]
    for pid in sorted(raw_packs):
        if pid not in ordered:
            ordered[pid] = raw_packs[pid]
    return ordered


def get_pack(pack_id: str) -> StarterPack:
    packs = load_packs()
    if pack_id not in packs:
        raise KeyError(pack_id)
    return packs[pack_id]
