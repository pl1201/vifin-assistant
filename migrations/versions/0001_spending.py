"""Create synthetic profiles, sessions and ledger."""

import sqlalchemy as sa
from alembic import op

revision = "0001_spending"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "profiles",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("username", sa.String(40), nullable=False, unique=True),
        sa.Column("display_name", sa.String(80), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
    )
    op.create_table(
        "sessions",
        sa.Column("token_digest", sa.String(64), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_sessions_expires", "sessions", ["expires_at"])
    op.create_table(
        "transactions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("spent_on", sa.Date(), nullable=False),
        sa.Column("category", sa.String(24), nullable=False),
        sa.Column("merchant", sa.String(100), nullable=False),
        sa.Column("amount_vnd", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount_vnd BETWEEN 1 AND 1000000000", name="ck_transactions_amount"),
        sa.CheckConstraint(
            "category IN ('food', 'transport', 'study', 'essentials', 'other')",
            name="ck_transactions_category",
        ),
        sa.UniqueConstraint("profile_id", "request_id", name="uq_transactions_request"),
    )
    op.create_index("ix_transactions_profile_date", "transactions", ["profile_id", "spent_on", "id"])


def downgrade() -> None:
    op.drop_table("transactions")
    op.drop_table("sessions")
    op.drop_table("profiles")
