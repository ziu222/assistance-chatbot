"""Cột đa ngôn ngữ & đa tiền tệ cho tenants, users, conversations và tri thức (thiết kế 07 §4.1).

Revision ID: 0034
Revises: 0033
"""

from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None

UP = [
    """
    ALTER TABLE tenants
      ADD COLUMN default_locale     text NOT NULL DEFAULT 'vi',
      ADD COLUMN supported_locales  text[] NOT NULL DEFAULT ARRAY['vi']::text[],
      ADD COLUMN autopilot_locales  text[] NOT NULL DEFAULT ARRAY['vi']::text[],
      ADD COLUMN currency           text NOT NULL DEFAULT 'VND',
      ADD CONSTRAINT ck_tenant_default_in_supported
        CHECK (default_locale = ANY(supported_locales)),
      ADD CONSTRAINT ck_tenant_autopilot_in_supported
        CHECK (autopilot_locales <@ supported_locales)
    """,
    "ALTER TABLE users ADD COLUMN ui_locale text NOT NULL DEFAULT 'vi'",
    """
    ALTER TABLE conversations
      ADD COLUMN locale            text,
      ADD COLUMN locale_source     text NOT NULL DEFAULT 'default',
      ADD COLUMN locale_updated_at timestamptz,
      ADD CONSTRAINT ck_conversations_locale_source
        CHECK (locale_source IN ('default', 'widget_hint', 'detected', 'staff_override'))
    """,
    "ALTER TABLE faq_entries ADD COLUMN locale text NOT NULL DEFAULT 'vi'",
    "ALTER TABLE knowledge_docs ADD COLUMN locale text NOT NULL DEFAULT 'vi'",
    "ALTER TABLE eval_cases ADD COLUMN locale text NOT NULL DEFAULT 'vi'",
]

DOWN = [
    "ALTER TABLE eval_cases DROP COLUMN IF EXISTS locale",
    "ALTER TABLE knowledge_docs DROP COLUMN IF EXISTS locale",
    "ALTER TABLE faq_entries DROP COLUMN IF EXISTS locale",
    """
    ALTER TABLE conversations
      DROP CONSTRAINT IF EXISTS ck_conversations_locale_source,
      DROP COLUMN IF EXISTS locale_updated_at,
      DROP COLUMN IF EXISTS locale_source,
      DROP COLUMN IF EXISTS locale
    """,
    "ALTER TABLE users DROP COLUMN IF EXISTS ui_locale",
    """
    ALTER TABLE tenants
      DROP CONSTRAINT IF EXISTS ck_tenant_autopilot_in_supported,
      DROP CONSTRAINT IF EXISTS ck_tenant_default_in_supported,
      DROP COLUMN IF EXISTS currency,
      DROP COLUMN IF EXISTS autopilot_locales,
      DROP COLUMN IF EXISTS supported_locales,
      DROP COLUMN IF EXISTS default_locale
    """,
]


def upgrade() -> None:
    for stmt in UP:
        op.execute(stmt)


def downgrade() -> None:
    for stmt in DOWN:
        op.execute(stmt)
