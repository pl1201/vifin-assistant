from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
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

# Regulation corpus releases (Write-Audit-Publish). A release is written as "staged", audited from the
# rows in this database, and only a release with status "passed" can become the active pointer.
corpus_releases = Table(
    "corpus_releases",
    metadata,
    Column("id", String(80), primary_key=True),
    Column("corpus", String(40), nullable=False),
    Column("status", String(16), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("audited_at", DateTime(timezone=True)),
    Column("manifest", Text, nullable=False),
    Column("checks", Text),
    CheckConstraint("status IN ('staged', 'passed', 'failed')", name="ck_corpus_releases_status"),
    Index("ix_corpus_releases_corpus", "corpus", "created_at"),
)

corpus_documents = Table(
    "corpus_documents",
    metadata,
    Column("release_id", String(80), ForeignKey("corpus_releases.id", ondelete="CASCADE"), primary_key=True),
    Column("doc_key", String(40), primary_key=True),
    Column("title", String(300), nullable=False),
    Column("role", String(16), nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date),
    Column("source_url", String(500), nullable=False),
    Column("page_url", String(500), nullable=False),
    Column("source_sha256", String(64), nullable=False),
    Column("text", Text, nullable=False),
    Column("text_sha256", String(64), nullable=False),
)

corpus_provisions = Table(
    "corpus_provisions",
    metadata,
    Column("release_id", String(80), ForeignKey("corpus_releases.id", ondelete="CASCADE"), primary_key=True),
    Column("doc_key", String(40), primary_key=True),
    Column("provision_id", String(40), primary_key=True),
    Column("article", String(8), nullable=False),
    Column("clause", Integer),
    Column("point", String(2)),
    Column("heading", String(300), nullable=False),
    Column("chapter", String(120)),
    Column("start_char", Integer, nullable=False),
    Column("end_char", Integer, nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date),
)

corpus_amendments = Table(
    "corpus_amendments",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("release_id", String(80), ForeignKey("corpus_releases.id", ondelete="CASCADE"), nullable=False),
    Column("source_doc", String(40), nullable=False),
    Column("source_provision", String(40), nullable=False),
    Column("target_doc", String(40), nullable=False),
    Column("target_article", String(8), nullable=False),
    Column("kind", String(20), nullable=False),
    Column("effective_from", Date, nullable=False),
    Index("ix_corpus_amendments_release", "release_id", "target_doc", "target_article"),
)

corpus_chunks = Table(
    "corpus_chunks",
    metadata,
    Column("release_id", String(80), ForeignKey("corpus_releases.id", ondelete="CASCADE"), primary_key=True),
    Column("chunk_no", Integer, primary_key=True),
    Column("doc_key", String(40), nullable=False),
    Column("start_char", Integer, nullable=False),
    Column("end_char", Integer, nullable=False),
    Column("text", Text, nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date),
    Column("provision_ids", Text, nullable=False),
)

corpus_pointer = Table(
    "corpus_pointer",
    metadata,
    Column("corpus", String(40), primary_key=True),
    Column("release_id", String(80), ForeignKey("corpus_releases.id"), nullable=False),
    Column("previous_release_id", String(80), ForeignKey("corpus_releases.id")),
    Column("published_at", DateTime(timezone=True), nullable=False),
)

corpus_events = Table(
    "corpus_events",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("corpus", String(40), nullable=False),
    Column("release_id", String(80)),
    Column("event", String(24), nullable=False),
    Column("at", DateTime(timezone=True), nullable=False),
    Column("detail", Text),
    Index("ix_corpus_events_corpus", "corpus", "at"),
)
