from dataclasses import dataclass
from uuid import UUID

# ponytail: một luật duy nhất ở bước 1; RBAC đầy đủ thay bảng này, chỗ gọi authorize() giữ nguyên.
_ALLOWED_ROLES = {
    "conversation.read": {"owner", "admin", "agent"},
    "conversation.reply": {"owner", "admin", "agent"},
    "agent.read": {"owner", "admin", "agent"},
    "agent.manage": {"owner", "admin"},  # tạo agent, đổi mode, bật/tắt AI
    "channels.manage": {"owner", "admin"},  # quản lý kết nối kênh bán hàng, xoay vòng credentials
    "customer.erase_pii": {"owner", "admin"},  # xóa dữ liệu cá nhân theo yêu cầu khách (§16.8)
    "knowledge.read": {"owner", "admin", "agent"},
    "knowledge.manage": {"owner", "admin"},  # FAQ, tài liệu, import catalog
    "knowledge.approve": {"owner", "admin"},  # duyệt/bỏ ứng viên tri thức (thiết kế 05 §6.3)
    # Nhãn quyết định việc đề xuất bật tự trả lời (thiết kế 04 §6.3): chỉ chủ shop/admin.
    "shadow.label": {"owner", "admin"},
    # Bật/tắt tự trả lời theo ý định và nút dừng khẩn cấp (thiết kế 06 §4.1): chỉ chủ shop.
    "autopilot.manage": {"owner"},
}


@dataclass(frozen=True)
class StaffActor:
    user_id: UUID
    tenant_id: UUID
    role: str
    email: str
    display_name: str
    tenant_name: str
    tenant_slug: str
    ui_locale: str = "vi"


def authorize(actor: StaffActor, action: str, resource_tenant_id: UUID) -> bool:
    return actor.tenant_id == resource_tenant_id and actor.role in _ALLOWED_ROLES.get(action, set())
