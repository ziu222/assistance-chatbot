import pytest

from app.modules.knowledge.domain.catalog_csv import (
    CatalogCsvError,
    parse_catalog_csv,
    parse_catalog_table,
    parse_price_vnd,
)
from app.modules.knowledge.domain.text import fold

HEADER = "sku,name,description,price_vnd,size,color,stock\n"


@pytest.mark.parametrize(
    ("raw", "folded"),
    [
        ("Áo Khoác Gió", "ao khoac gio"),
        ("ĐẦM dạ hội", "dam da hoi"),
        ("  quần   jean\tnữ ", "quan jean nu"),
        ("Giày thể thao NIKE-Air", "giay the thao nike-air"),
        ("", ""),
    ],
)
def test_fold_removes_vietnamese_marks(raw, folded):
    assert fold(raw) == folded


def test_groups_variant_rows_by_sku():
    items = parse_catalog_csv(
        HEADER
        + "AK-02,Áo khoác gió,Chống nước,350000,M,đen,5\n"
        + "AK-02,Áo khoác gió,Chống nước,350000,L,đen,0\n"
        + "Q-01,Quần jean,,420000,,,12\n"
    )
    assert [i.sku for i in items] == ["AK-02", "Q-01"]
    ak = items[0]
    assert (ak.name, ak.price_vnd, ak.description) == ("Áo khoác gió", 350000, "Chống nước")
    assert ak.variants == [
        {"size": "M", "color": "đen", "stock": 5},
        {"size": "L", "color": "đen", "stock": 0},
    ]
    assert items[1].variants == [{"size": None, "color": None, "stock": 12}]


def test_accepts_utf8_bom_and_crlf():
    items = parse_catalog_csv("﻿" + HEADER.replace("\n", "\r\n") + "A-1,Áo,,1000,,,1\r\n")
    assert items[0].sku == "A-1"


@pytest.mark.parametrize(
    ("body", "fragment"),
    [
        ("A-1,Áo,,abc,,,1\n", "line 2: price_vnd"),
        ("A-1,Áo,,-5,,,1\n", "line 2: price_vnd"),
        ("A-1,Áo,,1000,,,-1\n", "line 2: stock"),
        (",Áo,,1000,,,1\n", "line 2: sku"),
        ("A-1,,,1000,,,1\n", "line 2: name"),
        ("A-1,Áo,,1000,M,,1\nA-1,Áo khác,,1000,L,,1\n", "line 3: sku A-1"),  # tên/giá mâu thuẫn
        ("A-1,Áo,,1000,M,,1\nA-1,Áo,,1000,M,,2\n", "line 3: duplicate variant"),
    ],
)
def test_reports_errors_with_line_numbers(body, fragment):
    with pytest.raises(CatalogCsvError) as e:
        parse_catalog_csv(HEADER + body)
    assert any(fragment in err for err in e.value.errors), e.value.errors


def test_rejects_missing_columns_and_empty():
    with pytest.raises(CatalogCsvError) as e:
        parse_catalog_csv("sku,name\nA,B\n")
    assert "missing columns" in e.value.errors[0]
    with pytest.raises(CatalogCsvError):
        parse_catalog_csv(HEADER)  # không có dòng dữ liệu


def test_rejects_too_many_rows():
    rows = "".join(f"S{i},Áo,,1000,,,1\n" for i in range(5001))
    with pytest.raises(CatalogCsvError) as e:
        parse_catalog_csv(HEADER + rows)
    assert "too many rows" in e.value.errors[0]


def test_accepts_vietnamese_headers_semicolon_and_tab_delimiters():
    semicolon_csv = (
        "\ufeffMã SP;Tên sản phẩm;Giá bán (VNĐ);Kích cỡ;Màu sắc;Tồn kho;Mô tả;Link SP\r\n"
        "AK-01;Áo khoác gió;350.000 ₫;M;Đen;5;Chống nước;https://shop.vn/ak-01\r\n"
        "AK-01;Áo khoác gió;350,000đ;L;Đen;2;Chống nước;https://shop.vn/ak-01\r\n"
        ";;;;;;;\r\n"
        "\r\n"
    )
    items = parse_catalog_csv(semicolon_csv)
    assert len(items) == 1
    ak = items[0]
    assert (ak.sku, ak.name, ak.price_vnd, ak.description, ak.url) == (
        "AK-01",
        "Áo khoác gió",
        350000,
        "Chống nước",
        "https://shop.vn/ak-01",
    )
    assert ak.variants == [
        {"size": "M", "color": "Đen", "stock": 5},
        {"size": "L", "color": "Đen", "stock": 2},
    ]

    tsv = "Ma hang\tTen SP\tGia\nQ-01\tQuần tây\t420.000 VNĐ\n\t\t\n"
    tsv_items = parse_catalog_csv(tsv)
    assert len(tsv_items) == 1
    assert (tsv_items[0].sku, tsv_items[0].name, tsv_items[0].price_vnd) == (
        "Q-01",
        "Quần tây",
        420000,
    )
    assert tsv_items[0].description is None
    assert tsv_items[0].variants == [{"size": None, "color": None, "stock": 0}]


def test_rejects_duplicate_mapped_headers():
    with pytest.raises(CatalogCsvError) as e:
        parse_catalog_csv("sku,Mã SP,name,price_vnd\nA-1,A-1,Áo,100000\n")
    assert "duplicate columns: sku" in e.value.errors[0]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0", 0),
        ("250000", 250000),
        ("250.000", 250000),
        ("250,000đ", 250000),
        ("250.000 ₫", 250000),
        ("250.000\u00a0₫", 250000),
        ("1.250.000 VNĐ", 1250000),
        ("1,250,000 đồng", 1250000),
        ("99.000d", 99000),
    ],
)
def test_normalizes_vietnamese_prices(raw, expected):
    assert parse_price_vnd(raw) == expected


@pytest.mark.parametrize(
    ("raw", "fragment"),
    [
        ("250.5", "whole number"),
        ("250,5", "whole number"),
        ("250.00", "whole number"),
        ("250.000,50", "whole number"),
        ("1.250,000", "whole number"),
        ("-250.000", ">= 0"),
        ("#N/A", "spreadsheet error (#N/A)"),
        ("#REF!", "spreadsheet error (#REF!)"),
        ("#VALUE!", "spreadsheet error (#VALUE!)"),
    ],
)
def test_rejects_invalid_prices_and_spreadsheet_errors(raw, fragment):
    with pytest.raises(ValueError, match=fragment.replace("(", r"\(").replace(")", r"\)")):
        parse_price_vnd(raw)


def test_table_reports_spreadsheet_errors_with_accurate_line_numbers():
    table = [
        ["Mã SP", "Tên sản phẩm", "Giá bán", "Tồn kho"],
        ["SP-1", "Áo thun", "150.000đ", "10"],
        ["", "", "", ""],
        ["SP-2", "Quần short", "#N/A", "5"],
        ["SP-3", "Mũ lưỡi trai", "90.000 ₫", "#REF!"],
    ]
    with pytest.raises(CatalogCsvError) as e:
        parse_catalog_table(table)
    assert any("line 4:" in err and "#N/A" in err for err in e.value.errors), e.value.errors
    assert any("line 5:" in err and "#REF!" in err for err in e.value.errors), e.value.errors
