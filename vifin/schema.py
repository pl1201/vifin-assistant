from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    func,
)

metadata = MetaData()

profiles = Table(
    "profiles",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("username", String(40), nullable=False, unique=True),
    Column("display_name", String(80), nullable=False),
    Column("password_hash", String(255), nullable=False),
)

sessions = Table(
    "sessions",
    metadata,
    Column("token_digest", String(64), primary_key=True),
    Column("profile_id", Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Index("ix_sessions_expires", "expires_at"),
)

transactions = Table(
    "transactions",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("profile_id", Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False),
    Column("request_id", Uuid, nullable=False),
    Column("spent_on", Date, nullable=False),
    Column("category", String(24), nullable=False),
    Column("merchant", String(100), nullable=False),
    Column("amount_vnd", BigInteger, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    CheckConstraint("amount_vnd BETWEEN 1 AND 1000000000", name="ck_transactions_amount"),
    CheckConstraint(
        "category IN ('food', 'transport', 'study', 'essentials', 'other')",
        name="ck_transactions_category",
    ),
    UniqueConstraint("profile_id", "request_id", name="uq_transactions_request"),
    Index("ix_transactions_profile_date", "profile_id", "spent_on", "id"),
)
