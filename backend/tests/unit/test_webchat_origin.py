from app.modules.integration.domain.origin import (
    extract_origin_from_referer,
    frame_ancestors,
    is_wildcard_origin,
    origin_matches_allowlist,
    valid_origins,
)


def test_keeps_only_well_formed_origins():
    allowed = [
        "https://shop.vn",
        "HTTPS://Shop2.VN/",  # chuẩn hóa: viết thường, bỏ "/" cuối
        "http://localhost:3000",
        "https://*.shop.vn",  # wildcard bị bỏ khi allow_wildcard=False (mặc định)
        "https://evil.vn; script-src *",  # chèn directive CSP
        "https://a.vn\r\nX-Injected: 1",  # chèn header
        "https://shop.vn/path",
        "*",
        "javascript:alert(1)",
        "",
        42,
    ]
    assert valid_origins(allowed) == [
        "https://shop.vn",
        "https://shop2.vn",
        "http://localhost:3000",
    ]


def test_wildcard_origins_only_accepted_when_opted_in_and_single_level_https():
    allowed = [
        "https://*.shop.vn",
        "HTTPS://*.MyHaravan.com/",
        "https://*.shop.vn:8443",
        "http://*.shop.vn",  # từ chối HTTP wildcard
        "https://*.vn",  # từ chối TLD-only wildcard
        "https://*.*.shop.vn",  # từ chối multi-level wildcard
        "https://*-test.shop.vn",  # từ chối partial label wildcard
        "https://*.shop.vn/path",
        "https://*.shop.vn; script-src *",
        "https://*.shop.vn\r\nX-Test: 1",
    ]
    assert valid_origins(allowed, allow_wildcard=True) == [
        "https://*.shop.vn",
        "https://*.myharavan.com",
        "https://*.shop.vn:8443",
    ]
    assert is_wildcard_origin("https://*.shop.vn") is True
    assert is_wildcard_origin("https://shop.vn") is False


def test_extract_origin_from_referer_strips_path_and_query():
    assert extract_origin_from_referer("https://Shop.VN/san-pham/ao?utm=1#top") == "https://shop.vn"
    assert extract_origin_from_referer("http://localhost:5173/test") == "http://localhost:5173"
    assert extract_origin_from_referer(None) is None
    assert extract_origin_from_referer("") is None
    assert extract_origin_from_referer("javascript:alert(1)") is None
    assert extract_origin_from_referer("https://shop.vn/a\r\nX-Bad: 1") is None


def test_origin_matches_allowlist_exact_and_single_level_wildcard():
    allow = ["https://shop.vn", "https://*.store.vn", "https://*.port.vn:8443"]
    assert origin_matches_allowlist("https://shop.vn", allow) is True
    assert origin_matches_allowlist("https://a.store.vn", allow) is True
    assert origin_matches_allowlist("https://a.port.vn:8443", allow) is True

    # Không khớp: multi-level, apex, http, sai port, suffix giả
    assert origin_matches_allowlist("https://a.b.store.vn", allow) is False
    assert origin_matches_allowlist("https://store.vn", allow) is False
    assert origin_matches_allowlist("http://a.store.vn", allow) is False
    assert origin_matches_allowlist("https://a.store.vn:8443", allow) is False
    assert origin_matches_allowlist("https://a.port.vn", allow) is False
    assert origin_matches_allowlist("https://evilstore.vn", allow) is False


def test_non_list_config_is_empty():
    assert valid_origins(None) == []
    assert valid_origins("https://shop.vn") == []


def test_frame_ancestors_fails_closed_when_empty():
    assert frame_ancestors([]) == "'none'"
    assert frame_ancestors(["https://a.vn", "https://b.vn"]) == "https://a.vn https://b.vn"
    assert frame_ancestors(["https://*.shop.vn"]) == "https://*.shop.vn"
