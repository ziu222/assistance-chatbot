"""Ma trận phân quyền RBAC chuẩn ERP cho 6 phân hệ nghiệp vụ Atlas (hàm thuần)."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    STAFF = "staff"


class Capability(StrEnum):
    # Phân hệ 1 & 2: Service Desk & Customer 360
    CONVERSATION_READ = "conversation:read"
    CONVERSATION_REPLY = "conversation:reply"
    CONVERSATION_MANAGE_HANDOFF = "conversation:manage_handoff"
    CUSTOMER_LINK = "customer:link"
    CUSTOMER_ERASE_PII = "customer:erase_pii"

    # Phân hệ 3: Conversational OMS Lite
    ORDER_READ = "order:read"
    ORDER_FULFILL = "order:fulfill"
    ORDER_CONFIGURE_FLOW = "order:configure_flow"

    # Phân hệ 4: Knowledge & Catalog MDM
    KNOWLEDGE_READ = "knowledge:read"
    KNOWLEDGE_MANAGE = "knowledge:manage"
    LEARNING_REVIEW = "learning:review"

    # Phân hệ 5: Store Policy, Channels & AI Governance
    POLICY_READ = "policy:read"
    POLICY_MANAGE = "policy:manage"
    CHANNEL_MANAGE = "channel:manage"
    AGENT_READ = "agent:read"
    AGENT_MANAGE = "agent:manage"
    SHADOW_REVIEW = "shadow:review"
    AUTOPILOT_EMERGENCY_PAUSE = "autopilot:emergency_pause"
    AUTOPILOT_PROMOTE = "autopilot:promote"


_STAFF_CAPABILITIES: frozenset[Capability] = frozenset(
    {
        Capability.CONVERSATION_READ,
        Capability.CONVERSATION_REPLY,
        Capability.CONVERSATION_MANAGE_HANDOFF,
        Capability.CUSTOMER_LINK,
        Capability.ORDER_READ,
        Capability.ORDER_FULFILL,
        Capability.KNOWLEDGE_READ,
        Capability.POLICY_READ,
        Capability.AGENT_READ,
    }
)

_ADMIN_CAPABILITIES: frozenset[Capability] = _STAFF_CAPABILITIES | frozenset(
    {
        Capability.CUSTOMER_ERASE_PII,
        Capability.ORDER_CONFIGURE_FLOW,
        Capability.KNOWLEDGE_MANAGE,
        Capability.LEARNING_REVIEW,
        Capability.POLICY_MANAGE,
        Capability.CHANNEL_MANAGE,
        Capability.AGENT_MANAGE,
        Capability.SHADOW_REVIEW,
        Capability.AUTOPILOT_EMERGENCY_PAUSE,
    }
)

_OWNER_CAPABILITIES: frozenset[Capability] = _ADMIN_CAPABILITIES | frozenset(
    {
        Capability.AUTOPILOT_PROMOTE,
    }
)

ROLE_CAPABILITIES: Mapping[Role, frozenset[Capability]] = MappingProxyType(
    {
        Role.STAFF: _STAFF_CAPABILITIES,
        Role.ADMIN: _ADMIN_CAPABILITIES,
        Role.OWNER: _OWNER_CAPABILITIES,
    }
)


_ROLE_ALIASES: Mapping[str, Role] = MappingProxyType(
    {
        "agent": Role.STAFF,
    }
)


def parse_role(raw: str | Role) -> Role:
    if isinstance(raw, Role):
        return raw
    normalized = raw.strip().lower()
    if normalized in _ROLE_ALIASES:
        return _ROLE_ALIASES[normalized]
    try:
        return Role(normalized)
    except ValueError as exc:
        raise ValueError(f"Unknown RBAC role: {raw!r}") from exc


def has_capability(role: str | Role, capability: Capability) -> bool:
    try:
        parsed = parse_role(role)
    except ValueError:
        return False
    return capability in ROLE_CAPABILITIES[parsed]


def capabilities_for_role(role: str | Role) -> frozenset[Capability]:
    return ROLE_CAPABILITIES[parse_role(role)]
