"""Add allow_marketplace_autopilot explicit opt-in flag to tenant_ai_settings (Phase B6).

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-14
"""

from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None

UP = [
    "ALTER TABLE tenant_ai_settings "
    "ADD COLUMN allow_marketplace_autopilot boolean NOT NULL DEFAULT false",
]

DOWN = [
    "ALTER TABLE tenant_ai_settings DROP COLUMN IF EXISTS allow_marketplace_autopilot",
]


def upgrade() -> None:
    for stmt in UP:
        op.execute(stmt)


def downgrade() -> None:
    for stmt in DOWN:
        op.execute(stmt)
