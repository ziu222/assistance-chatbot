"""Bảng liên kết khách hàng chéo kênh `customer_links` (thiết kế 03 §6.3).

Revision ID: 0033
Revises: 0032
"""

from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None

UP = [
    """
    CREATE TABLE customer_links (
      tenant_id      uuid NOT NULL,
      customer_a_id  uuid NOT NULL,
      customer_b_id  uuid NOT NULL,
      note           text,
      created_by     uuid REFERENCES users(id) ON DELETE SET NULL,
      created_at     timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (tenant_id, customer_a_id, customer_b_id),
      CHECK (customer_a_id < customer_b_id),
      FOREIGN KEY (tenant_id, customer_a_id) REFERENCES customers (tenant_id, id) ON DELETE CASCADE,
      FOREIGN KEY (tenant_id, customer_b_id) REFERENCES customers (tenant_id, id) ON DELETE CASCADE
    )""",
    "CREATE INDEX ix_customer_links_b ON customer_links (tenant_id, customer_b_id)",
]


def upgrade() -> None:
    for stmt in UP:
        op.execute(stmt)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS customer_links")
