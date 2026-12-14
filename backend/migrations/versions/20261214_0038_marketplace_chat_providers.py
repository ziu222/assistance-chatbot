"""Allow marketplace and aggregator chat providers in channel_connections (Phase B7).

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-14
"""

from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None

UP = [
    "ALTER TABLE channel_connections DROP CONSTRAINT channel_connections_provider_check",
    "ALTER TABLE channel_connections ADD CONSTRAINT channel_connections_provider_check "
    "CHECK (provider IN ("
    "'webchat','messenger','zalo_oa','shopee','tiktok','pancake_shopee','pancake_tiktok'))",
]

DOWN = [
    "UPDATE channel_connections SET provider = 'webchat' "
    "WHERE provider NOT IN ('webchat','messenger','zalo_oa')",
    "ALTER TABLE channel_connections DROP CONSTRAINT channel_connections_provider_check",
    "ALTER TABLE channel_connections ADD CONSTRAINT channel_connections_provider_check "
    "CHECK (provider IN ('webchat','messenger','zalo_oa'))",
]


def upgrade() -> None:
    for stmt in UP:
        op.execute(stmt)


def downgrade() -> None:
    for stmt in DOWN:
        op.execute(stmt)
