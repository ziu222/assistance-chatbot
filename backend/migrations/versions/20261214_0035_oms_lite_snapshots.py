"""OMS Lite: order price/source snapshots, redirected_external status, versioning, and audit trail (Phase B4).

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-14
"""

from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None

UP = [
    "ALTER TABLE order_requests DROP CONSTRAINT order_requests_status_check",
    "ALTER TABLE order_requests ADD CONSTRAINT order_requests_status_check "
    "CHECK (status IN ('collecting','ready','confirmed','redirected_external','cancelled','expired'))",
    "ALTER TABLE order_requests ADD COLUMN version integer NOT NULL DEFAULT 1",
    "ALTER TABLE order_requests ADD COLUMN currency text NOT NULL DEFAULT 'VND'",
    "ALTER TABLE order_requests ADD COLUMN payment_method text "
    "CHECK (payment_method IS NULL OR payment_method IN ('cod','bank_transfer','external'))",
    "ALTER TABLE order_requests ADD COLUMN external_url text",
    "ALTER TABLE order_requests ADD COLUMN price_snapshot jsonb",
    """
    CREATE TABLE order_audit_events (
      id               uuid PRIMARY KEY,
      tenant_id        uuid NOT NULL,
      order_request_id uuid NOT NULL,
      actor_id         uuid,
      action           text NOT NULL
                       CHECK (action IN ('edited','confirmed','redirected_external','cancelled')),
      from_status      text NOT NULL,
      to_status        text NOT NULL,
      payload          jsonb NOT NULL DEFAULT '{}',
      created_at       timestamptz NOT NULL DEFAULT now(),
      FOREIGN KEY (tenant_id, order_request_id) REFERENCES order_requests(tenant_id, id)
    )""",
    "CREATE INDEX ix_order_audit_events_order "
    "ON order_audit_events (tenant_id, order_request_id, created_at DESC)",
]

DOWN = [
    "DROP TABLE IF EXISTS order_audit_events",
    "ALTER TABLE order_requests DROP COLUMN IF EXISTS price_snapshot",
    "ALTER TABLE order_requests DROP COLUMN IF EXISTS external_url",
    "ALTER TABLE order_requests DROP COLUMN IF EXISTS payment_method",
    "ALTER TABLE order_requests DROP COLUMN IF EXISTS currency",
    "ALTER TABLE order_requests DROP COLUMN IF EXISTS version",
    "UPDATE order_requests SET status = 'confirmed' WHERE status = 'redirected_external'",
    "ALTER TABLE order_requests DROP CONSTRAINT order_requests_status_check",
    "ALTER TABLE order_requests ADD CONSTRAINT order_requests_status_check "
    "CHECK (status IN ('collecting','ready','confirmed','cancelled','expired'))",
]


def upgrade() -> None:
    for stmt in UP:
        op.execute(stmt)


def downgrade() -> None:
    for stmt in DOWN:
        op.execute(stmt)
