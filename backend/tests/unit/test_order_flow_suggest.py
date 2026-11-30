"""Gợi ý quy trình đặt hàng từ tri thức đã duyệt (thiết kế 03 §4.3)."""

from app.modules.knowledge.domain.releases import SnapshotItem, build_snapshot
from app.modules.orders.domain.order_flow import OrderFlowConfig
from app.modules.orders.domain.suggest import suggest_order_flow

BANK = "Chuyển khoản trước vào STK 0123456789 Vietcombank, chủ TK Nguyễn Văn A, ghi SĐT."


def snap(faqs=(), docs=()):
    return build_snapshot(faqs, docs)


def test_copies_bank_transfer_instructions_verbatim_and_detects_methods():
    faqs = [
        SnapshotItem("f1", "Có COD không?", "Shop nhận COD toàn quốc ạ."),
        SnapshotItem("f2", "Chuyển khoản thế nào?", f"  {BANK}  "),
        SnapshotItem("f3", "Đổi trả thế nào?", "Đổi trong 7 ngày."),
    ]
    base = OrderFlowConfig(enabled=False, destination="website_checkout",
                           checkout_url="https://shop.vn/checkout")  # fmt: skip
    out = suggest_order_flow(snap(faqs), base)
    assert out.config.payment_methods == ["cod", "bank_transfer"]
    assert out.config.payment_text == BANK  # nguyên văn, chỉ bỏ khoảng trắng đầu/cuối
    assert out.filled == ("payment_methods", "payment_text")
    assert out.sources == (("faq", "f1"), ("faq", "f2"))
    # Trường khác của chủ shop giữ nguyên.
    assert out.config.destination == "website_checkout" and out.config.enabled is False


def test_nothing_about_payment_returns_base_unchanged():
    base = OrderFlowConfig()
    out = suggest_order_flow(snap([SnapshotItem("f1", "Mở cửa mấy giờ?", "8h-22h")]), base)
    assert out.config == base and out.filled == () and out.sources == ()


def test_respects_owner_topics_and_skips_too_long_text():
    tagged_other = SnapshotItem("f1", "Hoàn tiền?", "Hoàn tiền qua chuyển khoản.", ("returns",))
    long_doc = SnapshotItem("d1", "Thanh toán", "Nhận COD. " + "x" * 1000)
    out = suggest_order_flow(snap([tagged_other], [long_doc]), OrderFlowConfig())
    assert out.config.payment_methods == ["cod"]  # đoạn đổi trả không bị tính là chuyển khoản
    assert out.config.payment_text is None and out.filled == ("payment_methods",)
    assert out.sources == (("doc", "d1"),)


def test_cod_must_be_a_whole_word():
    out = suggest_order_flow(snap([SnapshotItem("f1", "Mã code?", "Nhập code KM10")]),
                             OrderFlowConfig())  # fmt: skip
    assert out.filled == ()
