"""Hàm thuần ký request & map schema API Shopee / TikTok Shop (Sandbox + Live, Phase B5).

Không I/O, không gọi mạng. Chỉ dùng giá bán thực tế, bỏ qua giá gốc niêm yết ảo của sàn.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Mapping
from typing import Any, Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.modules.knowledge.domain.catalog_csv import ParsedItem, parse_url
from app.modules.knowledge.domain.catalog_source import (
    MAX_NAME,
    MAX_SKU,
    NormalizedItem,
    normalize,
    split_variant,
)

MarketplaceProvider = Literal["shopee", "tiktok"]
MarketplaceEnv = Literal["sandbox", "live"]
AuthMode = Literal["in_house", "partner", "aggregator"]

SHOPEE_BASE_URLS: dict[MarketplaceEnv, str] = {
    "sandbox": "https://openplatform.sandbox.test-stable.shopee.sg",
    "live": "https://partner.shopeemobile.com",
}

TIKTOK_BASE_URLS: dict[MarketplaceEnv, str] = {
    "sandbox": "https://open-api-sandbox.tiktokglobalshop.com",
    "live": "https://open-api.tiktokglobalshop.com",
}

TIKTOK_AUTH_BASE_URL = "https://auth.tiktok-shops.com"

_SENSITIVE_QUERY_KEYS = frozenset(
    {
        "access_token",
        "refresh_token",
        "page_access_token",
        "sign",
        "partner_key",
        "app_secret",
        "code",
    }
)


def redact_url_secrets(url: str) -> str:
    """Ẩn token/signature trên query string trước khi ghi log hoặc thông báo lỗi."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return "<invalid_url>"
    if not parts.query:
        return url
    safe_params = [
        (k, "REDACTED" if k.lower() in _SENSITIVE_QUERY_KEYS else v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
    ]
    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(safe_params), parts.fragment)
    )


def sign_shopee_public(
    partner_id: str | int, api_path: str, timestamp: int, partner_key: str
) -> str:
    """Ký HMAC-SHA256 cho Public/Auth API của Shopee Open Platform v2."""
    base = f"{partner_id}{api_path}{timestamp}"
    return hmac.new(partner_key.encode("utf-8"), base.encode("utf-8"), hashlib.sha256).hexdigest()


def sign_shopee_shop(
    partner_id: str | int,
    api_path: str,
    timestamp: int,
    access_token: str,
    shop_id: str | int,
    partner_key: str,
) -> str:
    """Ký HMAC-SHA256 cho Shop-level API của Shopee Open Platform v2."""
    base = f"{partner_id}{api_path}{timestamp}{access_token}{shop_id}"
    return hmac.new(partner_key.encode("utf-8"), base.encode("utf-8"), hashlib.sha256).hexdigest()


def sign_tiktok_v2(
    api_path: str,
    params: Mapping[str, Any],
    raw_body: str,
    app_secret: str,
) -> str:
    """Ký HMAC-SHA256 cho TikTok Shop Open API v2 (sort query params + raw body bọc app_secret)."""
    pairs = sorted(
        (str(k), str(v))
        for k, v in params.items()
        if k not in ("sign", "access_token") and v is not None
    )
    param_str = "".join(f"{k}{v}" for k, v in pairs)
    base = f"{app_secret}{api_path}{param_str}{raw_body}{app_secret}"
    return hmac.new(app_secret.encode("utf-8"), base.encode("utf-8"), hashlib.sha256).hexdigest()


def _to_int_amount(raw: Any) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if raw >= 0 else None
    if isinstance(raw, float):
        return int(round(raw)) if raw >= 0 else None
    s = str(raw).strip()
    if not s:
        return None
    try:
        val = float(s)
    except ValueError:
        return None
    return int(round(val)) if val >= 0 else None


def _shopee_price_vnd(raw_item: dict[str, Any], models: list[dict[str, Any]]) -> int | None:
    # Luôn lấy current_price (giá bán thực tế), bỏ qua original_price.
    for container in (models[0] if models else None, raw_item):
        if not isinstance(container, dict):
            continue
        price_info = container.get("price_info")
        if isinstance(price_info, list) and price_info:
            info = price_info[0]
            if isinstance(info, dict):
                amt = _to_int_amount(info.get("current_price"))
                if amt is not None:
                    return amt
        elif isinstance(price_info, dict):
            amt = _to_int_amount(price_info.get("current_price"))
            if amt is not None:
                return amt
    return None


def _shopee_stock(model: dict[str, Any]) -> int:
    stock_info = model.get("stock_info_v2")
    if isinstance(stock_info, dict):
        summary = stock_info.get("summary_info")
        if isinstance(summary, dict) and summary.get("total_available_stock") is not None:
            return max(int(summary["total_available_stock"] or 0), 0)
    legacy = model.get("stock_info")
    if isinstance(legacy, list) and legacy and isinstance(legacy[0], dict):
        return max(int(legacy[0].get("normal_stock") or 0), 0)
    return max(int(model.get("normal_stock") or 0), 0)


def map_shopee_items(
    *,
    shop_id: str,
    base_info_payload: dict[str, Any],
    models_by_item_id: Mapping[str, list[dict[str, Any]]] | None = None,
) -> tuple[list[NormalizedItem], list[str]]:
    """Map phản hồi `v2.product.get_item_base_info` + `get_model_list` sang `NormalizedItem`."""
    resp = base_info_payload.get("response") or {}
    raw_list = resp.get("item_list") or []
    items: list[NormalizedItem] = []
    errors: list[str] = []
    models_map = models_by_item_id or {}

    for raw in raw_list:
        if not isinstance(raw, dict):
            continue
        item_id = str(raw.get("item_id") or "").strip()
        name = str(raw.get("item_name") or "").strip()[:MAX_NAME]
        models = list(models_map.get(item_id, ()))
        price = _shopee_price_vnd(raw, models)
        if not item_id or not name or price is None:
            errors.append(
                f"shopee item {item_id or '?'}: missing item_id, item_name or current_price"
            )
            continue

        if models:
            variants = [
                split_variant(str(m.get("model_name") or "")) | {"stock": _shopee_stock(m)}
                for m in models
                if isinstance(m, dict)
            ]
        else:
            item_stock = _shopee_stock(raw)
            variants = [{"size": None, "color": None, "stock": item_stock}]

        desc = str(raw.get("description") or "").strip() or None
        if not desc:
            desc_info = raw.get("description_info")
            if isinstance(desc_info, dict):
                extended = desc_info.get("extended_description")
                if isinstance(extended, dict):
                    field_list = extended.get("field_list") or []
                    text_parts = [
                        str(f.get("text") or "").strip()
                        for f in field_list
                        if isinstance(f, dict) and f.get("field_type") == "text"
                    ]
                    desc = "\n".join(p for p in text_parts if p) or None

        sku = (str(raw.get("item_sku") or "").strip() or f"SP-{item_id}")[:MAX_SKU]
        raw_url = raw.get("url") or (
            f"https://shopee.vn/product/{shop_id}/{item_id}" if shop_id else None
        )
        try:
            validated_url = parse_url(raw_url)
            parsed = ParsedItem(
                sku=sku,
                name=name,
                description=desc,
                price_vnd=price,
                variants=variants,
                url=validated_url,
            )
            items.append(normalize(parsed, item_id))
        except ValueError as exc:
            errors.append(f"shopee item {item_id}: {exc}")
    return items, errors


def _tiktok_sku_price(sku_obj: dict[str, Any]) -> int | None:
    price_obj = sku_obj.get("price")
    if not isinstance(price_obj, dict):
        return None
    # Ưu tiên giá bán khuyến mãi nếu có, không thì tax_exclusive_price / sale_price.
    for key in ("sale_price", "tax_exclusive_price", "amount"):
        amt = _to_int_amount(price_obj.get(key))
        if amt is not None:
            return amt
    return None


def _tiktok_sku_stock(sku_obj: dict[str, Any]) -> int:
    inventory = sku_obj.get("inventory")
    if isinstance(inventory, list):
        return sum(max(int(w.get("quantity") or 0), 0) for w in inventory if isinstance(w, dict))
    return max(int(sku_obj.get("stock") or 0), 0)


def map_tiktok_items(
    *,
    search_payload: dict[str, Any],
) -> tuple[list[NormalizedItem], list[str]]:
    """Map phản hồi TikTok Shop `/product/202309/products/search` sang `NormalizedItem`."""
    data = search_payload.get("data") or {}
    products = data.get("products") or []
    items: list[NormalizedItem] = []
    errors: list[str] = []

    for raw in products:
        if not isinstance(raw, dict):
            continue
        product_id = str(raw.get("id") or "").strip()
        name = str(raw.get("title") or "").strip()[:MAX_NAME]
        skus = [s for s in (raw.get("skus") or []) if isinstance(s, dict)]
        price = next((_tiktok_sku_price(s) for s in skus if _tiktok_sku_price(s) is not None), None)
        if not product_id or not name or price is None:
            errors.append(f"tiktok product {product_id or '?'}: missing id, title or sku price")
            continue

        variants: list[dict[str, Any]] = []
        for sku_obj in skus:
            attrs = sku_obj.get("sales_attributes") or []
            label = ", ".join(
                str(a.get("value_name") or "").strip()
                for a in attrs
                if isinstance(a, dict) and str(a.get("value_name") or "").strip()
            )
            variants.append(split_variant(label) | {"stock": _tiktok_sku_stock(sku_obj)})

        seller_sku = next(
            (
                str(s.get("seller_sku") or "").strip()
                for s in skus
                if str(s.get("seller_sku") or "").strip()
            ),
            "",
        )
        sku = (seller_sku or f"TT-{product_id}")[:MAX_SKU]
        desc = str(raw.get("description") or "").strip() or None
        raw_url = raw.get("url") or f"https://shop.tiktok.com/view/product/{product_id}"
        try:
            validated_url = parse_url(raw_url)
            parsed = ParsedItem(
                sku=sku,
                name=name,
                description=desc,
                price_vnd=price,
                variants=variants or [{"size": None, "color": None, "stock": 0}],
                url=validated_url,
            )
            items.append(normalize(parsed, product_id))
        except ValueError as exc:
            errors.append(f"tiktok product {product_id}: {exc}")
    return items, errors
