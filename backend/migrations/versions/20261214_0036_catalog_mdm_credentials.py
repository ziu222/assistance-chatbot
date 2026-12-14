"""Knowledge MDM: encrypted marketplace catalog credentials, env/auth_mode, and health state (Phase B5).

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-14
"""

from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None

UP = [
    "ALTER TABLE catalog_sources ADD COLUMN credentials_encrypted text",
    "ALTER TABLE catalog_sources ADD COLUMN env text NOT NULL DEFAULT 'live' "
    "CHECK (env IN ('sandbox', 'live'))",
    "ALTER TABLE catalog_sources ADD COLUMN auth_mode text NOT NULL DEFAULT 'partner' "
    "CHECK (auth_mode IN ('in_house', 'partner', 'aggregator'))",
    "ALTER TABLE catalog_sources ADD COLUMN health_error text",
]

DOWN = [
    "ALTER TABLE catalog_sources DROP COLUMN IF EXISTS health_error",
    "ALTER TABLE catalog_sources DROP COLUMN IF EXISTS auth_mode",
    "ALTER TABLE catalog_sources DROP COLUMN IF EXISTS env",
    "ALTER TABLE catalog_sources DROP COLUMN IF EXISTS credentials_encrypted",
]


def upgrade() -> None:
    for stmt in UP:
        op.execute(stmt)


def downgrade() -> None:
    for stmt in DOWN:
        op.execute(stmt)
