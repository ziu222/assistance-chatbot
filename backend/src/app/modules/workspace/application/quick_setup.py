"""Use-case Thiết lập Nhanh 1 Chạm (Idempotent Quick-Setup) & Truy vấn Readiness."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.agent_management.application import agents as agent_uc
from app.modules.agent_management.infrastructure import repository as agent_repo
from app.modules.conversation_policy.domain.policy import PolicyConfig
from app.modules.conversation_policy.infrastructure import repository as policy_repo
from app.modules.workspace.domain.readiness import (
    WorkspaceReadiness,
    evaluate_workspace_readiness,
)
from app.modules.workspace.infrastructure import readiness_repo
from app.shared.application.bll import ActorContext, BusinessRuleViolation
from app.shared.domain.budget import MicroUsdBudget
from app.shared.domain.rbac import Capability

DEFAULT_TEMPLATE_KEY = "faq_sales_quote"
DEFAULT_DAILY_CAP_USD = Decimal("5.00")


@dataclass(frozen=True)
class QuickSetupCommand:
    agent_name: str = "Trợ lý Atlas"
    daily_cap_usd: Decimal = DEFAULT_DAILY_CAP_USD
    enable_shadow: bool = True


@dataclass(frozen=True)
class QuickSetupResult:
    created_agent: bool
    promoted_to_shadow: bool
    published_policy: bool
    enabled_ai: bool
    readiness: WorkspaceReadiness


async def get_workspace_readiness(s: AsyncSession, actor: ActorContext) -> WorkspaceReadiness:
    actor.require(Capability.CONVERSATION_READ)
    snap = await readiness_repo.load_workspace_snapshot(s, actor.tenant_id)
    return evaluate_workspace_readiness(snap)


async def run_quick_setup(
    s: AsyncSession,
    actor: ActorContext,
    command: QuickSetupCommand,
) -> QuickSetupResult:
    """Kích hoạt Trợ lý AI ở chế độ Chạy nháp an toàn chỉ trong 1 giao dịch (idempotent)."""
    actor.require(
        Capability.AGENT_MANAGE,
        "Chỉ chủ cửa hàng hoặc quản trị viên mới thiết lập nhanh.",
    )
    assert actor.user_id is not None

    snap_before = await readiness_repo.load_workspace_snapshot(s, actor.tenant_id)
    if snap_before.active_channels == 0:
        raise BusinessRuleViolation(
            "no_active_channel",
            "Cửa hàng chưa có kênh chat đang hoạt động. Hãy kết nối kênh trước.",
        )

    created_agent = False
    promoted_to_shadow = False
    published_policy = False
    enabled_ai = False

    # 1. Đảm bảo có Agent gắn vào kênh active đầu tiên (nếu shop chưa có agent nào).
    if snap_before.total_agents == 0:
        channel_id = await readiness_repo.find_first_unassigned_channel(s, actor.tenant_id)
        if channel_id is not None:
            agent = await agent_uc.create_agent(
                s,
                tenant_id=actor.tenant_id,
                actor_id=actor.user_id,
                template_key=DEFAULT_TEMPLATE_KEY,
                template_version=None,
                connection_id=channel_id,
                name=command.agent_name.strip() or "Trợ lý Atlas",
            )
            created_agent = True
            if command.enable_shadow:
                await agent_uc.update_agent(
                    s,
                    tenant_id=actor.tenant_id,
                    actor_id=actor.user_id,
                    agent_id=agent.id,
                    expected_version=agent.version,
                    mode="shadow",
                    shadow_sample_rate=None,
                )
                promoted_to_shadow = True
    elif (
        command.enable_shadow
        and snap_before.shadow_agents == 0
        and snap_before.learning_agents == 0
    ):
        existing_agents = await agent_repo.list_agents(s, actor.tenant_id)
        if existing_agents:
            first = existing_agents[0]
            await agent_uc.update_agent(
                s,
                tenant_id=actor.tenant_id,
                actor_id=actor.user_id,
                agent_id=first.id,
                expected_version=first.version,
                mode="shadow",
                shadow_sample_rate=None,
            )
            promoted_to_shadow = True

    # 2. Đảm bảo có phiên bản chính sách mặc định (nếu chưa lưu lần nào).
    if not snap_before.has_policy_release:
        await policy_repo.publish(s, actor.tenant_id, PolicyConfig(), actor.user_id)
        published_policy = True

    # 3. Bật AI của cửa hàng + đặt trần chi phí mặc định an toàn nếu chưa đặt.
    target_cap_micro = snap_before.daily_cost_cap_micro
    if target_cap_micro == 0:
        target_cap_micro = MicroUsdBudget.from_usd(command.daily_cap_usd).cap_micro
    if not snap_before.ai_enabled or target_cap_micro != snap_before.daily_cost_cap_micro:
        await agent_repo.upsert_ai_settings(
            s,
            actor.tenant_id,
            ai_enabled=True,
            daily_cost_cap_micro=target_cap_micro,
        )
        enabled_ai = not snap_before.ai_enabled

    snap_after = await readiness_repo.load_workspace_snapshot(s, actor.tenant_id)
    return QuickSetupResult(
        created_agent=created_agent,
        promoted_to_shadow=promoted_to_shadow,
        published_policy=published_policy,
        enabled_ai=enabled_ai,
        readiness=evaluate_workspace_readiness(snap_after),
    )
