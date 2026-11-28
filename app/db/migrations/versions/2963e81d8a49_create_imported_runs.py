"""create imported runs

Revision ID: 2963e81d8a49
Revises: 0fb5c9fbd849
Create Date: 2026-11-28 18:17:09.382260

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "2963e81d8a49"
down_revision: str | Sequence[str] | None = "0fb5c9fbd849"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "imported_runs",
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("run_trip_id", sa.String(), nullable=False),
        sa.Column("idempotency_key_hash", sa.String(), nullable=True),
        sa.Column("recording", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("imported_runs_pkey")),
        sa.UniqueConstraint(
            "idempotency_key_hash", name=op.f("imported_runs_idempotency_key_hash_key")
        ),
        sa.UniqueConstraint("run_id", name=op.f("imported_runs_run_id_key")),
        sa.UniqueConstraint("run_trip_id", name=op.f("imported_runs_run_trip_id_key")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("imported_runs")
