"""Quy trình đặt hàng của từng shop và phiếu đặt hàng (thiết kế 03 §4–§5, ADR-0035): hàm thuần.

Code quyết định còn thiếu gì; model chỉ soạn câu hỏi cho trường tiếp theo. Bot không bao giờ
xác nhận đơn: câu "đã đặt thành công" bị bắt ở bước kiểm tra nháp.
"""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from app.modules.knowledge.domain.catalog_csv import parse_url
from app.shared.domain.locale_pack import (
    DEFAULT_LOCALE,
    load_locale_packs,
    matches_order_claim,
    resolve_locale_pack,
)
from app.shared.domain.localized_text import (
    LocalizedText,
    resolve_localized_text,
    validate_localized_text,
)

Field_ = Literal[
    "product", "variant", "quantity", "name", "phone", "address", "delivery_time", "note"
]
FIELDS: tuple[str, ...] = Field_.__args__  # thứ tự cố định: bot hỏi theo thứ tự này
LABELS: dict[str, str] = dict(resolve_locale_pack(DEFAULT_LOCALE).pack.order_fields)
Destination = Literal["staff_confirms", "product_link", "marketplace_link", "website_checkout"]


class ChannelOverride(BaseModel):
    model_config = ConfigDict(extra="forbid")
    destination: Destination | None = None
    required_fields: list[Field_] | None = None


class OrderFlowConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    required_fields: list[Field_] = ["product", "variant", "quantity", "name", "phone", "address"]
    payment_methods: list[Literal["cod", "bank_transfer"]] = ["cod"]
    payment_text: LocalizedText | None = None  # chủ shop viết, nguyên văn (str hoặc map đa ngữ)
    destination: Destination = "staff_confirms"
    confirm_text: LocalizedText = "Dạ em ghi nhận đơn của anh/chị, nhân viên sẽ liên hệ xác nhận ạ."
    by_channel: dict[str, ChannelOverride] = {}
    checkout_url: str | None = None  # trang thanh toán của website (destination website_checkout)

    @field_validator("payment_text")
    @classmethod
    def _validate_payment_text(cls, v: LocalizedText | None) -> LocalizedText | None:
        return validate_localized_text(
            v, max_length=1000, allow_none=True, require_non_empty=False, field_name="payment_text"
        )

    @field_validator("confirm_text")
    @classmethod
    def _validate_confirm_text(cls, v: LocalizedText) -> LocalizedText:
        validated = validate_localized_text(
            v,
            min_length=1,
            max_length=500,
            allow_none=False,
            require_non_empty=True,
            field_name="confirm_text",
        )
        assert validated is not None
        return validated

    @field_validator("checkout_url")
    @classmethod
    def _https(cls, v: str | None) -> str | None:
        return parse_url(v)

    def for_channel(self, provider: str) -> tuple[list[str], str]:
        """(trường bắt buộc, destination) sau khi áp ghi đè của kênh."""
        o = self.by_channel.get(provider)
        required = (o.required_fields if o and o.required_fields is not None else None) or list(
            self.required_fields
        )
        return [f for f in FIELDS if f in required], (
            o.destination if o and o.destination else None
        ) or self.destination


ITEM_FIELDS = ("product", "variant", "quantity")


def plan(
    config: OrderFlowConfig, provider: str, items: list[dict]
) -> tuple[list[str], str, str | None]:
    """(trường bắt buộc, destination thực tế, link gửi khách) — code quyết, không phải model.

    Hướng khách bằng link thì khách tự đặt trên trang đó: chỉ cần món/size/số lượng, không hỏi
    thông tin cá nhân (thiết kế 03 §4.1). Món chưa có link, hoặc chưa cấu hình trang thanh toán ⇒
    quay về nhân viên xác nhận.
    """
    required, destination = config.for_channel(provider)
    url = None
    if destination in ("product_link", "marketplace_link"):
        url = items[0].get("url") if items else None
        if items and not url:
            destination = "staff_confirms"
    elif destination == "website_checkout":
        url = config.checkout_url
        if not url:
            destination = "staff_confirms"
    if destination != "staff_confirms":
        required = [f for f in required if f in ITEM_FIELDS]
    return required, destination, url


def missing_fields(required: list[str], items: list[dict], customer: dict) -> list[str]:
    """Trường bắt buộc còn thiếu, theo thứ tự cố định. `items` lấy từ catalog, không từ model."""
    item = items[0] if items else {}
    have = {
        "product": bool(item),
        "variant": bool(item) and (not item.get("needs_variant") or bool(item.get("variant"))),
        "quantity": bool(item.get("quantity")),
    } | {f: bool(customer.get(f)) for f in ("name", "phone", "address", "delivery_time", "note")}
    return [f for f in FIELDS if f in required and not have[f]]


# Số di động Việt Nam (0 / +84 + 9 chữ số) hoặc số quốc tế E.164 có dấu '+' (8..15 chữ số).
_VN_PHONE = re.compile(r"(?<![a-zA-Z0-9.+])(?:\+84|84|0)(?:[\s.-]?\d){9}(?![a-zA-Z0-9])")
_E164_PHONE = re.compile(r"(?<![a-zA-Z0-9.])\+[1-9](?:[\s.()-]{0,2}\d){7,14}(?![a-zA-Z0-9])")


def _normalize_matched_phone(raw: str) -> str | None:
    has_plus = raw.lstrip().startswith("+")
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("84") and len(digits) == 11:
        return "0" + digits[2:]
    if not has_plus and digits.startswith("0") and len(digits) == 10:
        return digits
    if has_plus and 8 <= len(digits) <= 15:
        return "+" + digits
    return None


def extract_phone(texts: list[str], *, allow_international: bool = True) -> str | None:
    """SĐT cuối cùng khách gõ: nội địa VN về `0xxxxxxxxx`, quốc tế về chuẩn E.164 `+...`."""
    candidates: list[tuple[int, int, str]] = []
    for idx, t in enumerate(texts):
        for m in _VN_PHONE.finditer(t):
            norm = _normalize_matched_phone(m.group(0))
            if norm:
                candidates.append((idx, m.start(), norm))
        if allow_international:
            for m in _E164_PHONE.finditer(t):
                norm = _normalize_matched_phone(m.group(0))
                if norm:
                    candidates.append((idx, m.start(), norm))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1]))
    return candidates[-1][2]


def mask_phone(phone: str | None) -> str | None:
    return f"{phone[:4]}…{phone[-3:]}" if phone and len(phone) >= 7 else phone


def claims_order_placed(reply: str, *, locale: str | None = None) -> bool:
    """Kiểm nháp có tự nhận 'đã chốt/xác nhận đơn' trên mọi `LocalePack` (ADR-0035, ADR-0040)."""
    packs = load_locale_packs()
    checked: set[str] = set()
    if locale:
        primary = resolve_locale_pack(locale).pack
        checked.add(primary.code)
        if matches_order_claim(reply, primary):
            return True
    for code, pack in packs.items():
        if code not in checked and matches_order_claim(reply, pack):
            return True
    return False


def render_block(
    config: OrderFlowConfig,
    provider: str,
    items: list[dict],
    customer: dict,
    missing: list[str],
    *,
    locale: str = DEFAULT_LOCALE,
    default_locale: str = DEFAULT_LOCALE,
) -> str:
    """Khối `<order_flow>`: đổi theo hội thoại nên đặt sau khối tri thức (ADR-0028)."""
    labels = resolve_locale_pack(locale).pack.order_fields
    required, destination, url = plan(config, provider, items)
    have = [f"{labels[f]}: đã có" for f in required if f not in missing]
    by_link = destination in ("product_link", "marketplace_link")
    lines = [
        "<order_flow>",
        "Khách muốn đặt hàng. Bạn KHÔNG tạo hay xác nhận đơn.",
        'Gọi search_products NGAY trong lượt này trước khi trả lời; không nói kiểu "em kiểm '
        'tra rồi báo lại". Hết hàng thì gợi ý mẫu cùng loại còn hàng.',
        "Điền order: sku (từ kết quả tool), variant, quantity, và các thông tin khách vừa cho.",
    ]
    # Cách đặt hàng của shop phải có ngay từ đầu: khối này được dựng TRƯỚC khi tra kho, nên lúc
    # đó phiếu thường chưa có món dù khách đã nêu đủ (lần đo đầu của O4: 0/9 ca gửi link).
    if by_link:
        lines.append(
            "Cách đặt hàng của shop: khách tự đặt qua link. Khi đã có món còn hàng, size/màu và số "
            "lượng, gửi khách đúng `url` của sản phẩm đó trong kết quả tool, chép nguyên văn. "
            "KHÔNG hỏi tên, số điện thoại, địa chỉ. Sản phẩm không có url thì nói nhân viên sẽ "
            "hỗ trợ đặt hàng."
        )
    elif destination == "website_checkout":
        lines.append(
            "Cách đặt hàng của shop: khi đã có món, size/màu và số lượng, gửi khách link thanh "
            f"toán sau, chép nguyên văn: {url}. KHÔNG hỏi tên, số điện thoại, địa chỉ."
        )
    else:
        lines.append("Cách đặt hàng của shop: thu đủ thông tin rồi nhân viên gọi xác nhận.")
    lines.append("Thông tin đã có: " + ("; ".join(have) if have else "chưa có"))
    if missing and missing[0] == "product":
        rest = [labels[f] for f in missing[1:]]
        lines.append(
            "Phiếu chưa có sản phẩm: tra món khách nhắc tới rồi điền sku; khách chưa nêu món nào "
            "thì hỏi khách muốn đặt món nào."
            + (
                f" Các mục cần có: {', '.join(rest)}. Bỏ qua mục khách đã nêu; còn thiếu thì "
                "chỉ hỏi MỘT mục."
                if rest
                else ""
            )
        )
    elif missing:
        lines.append(
            f"Còn thiếu: {', '.join(labels[f] for f in missing)}. "
            f"Chỉ hỏi MỘT mục: {labels[missing[0]]}."
        )
    elif destination == "staff_confirms":
        confirm = (
            resolve_localized_text(
                config.confirm_text, locale=locale, default_locale=default_locale
            )
            or ""
        )
        lines.append(f'Đã đủ thông tin. Trả lời đúng câu sau: "{confirm}"')
    else:
        lines.append(
            f"Đã đủ thông tin. Gửi khách link sau để tự đặt hàng, chép nguyên văn, không sửa: {url}"
        )
    payment = resolve_localized_text(
        config.payment_text, locale=locale, default_locale=default_locale
    )
    if payment:
        lines.append(f'Khách hỏi thanh toán thì dùng đúng câu: "{payment}"')
    lines.append("</order_flow>")
    return "\n".join(lines)
