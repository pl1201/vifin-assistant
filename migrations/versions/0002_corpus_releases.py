"""Versioned regulation corpus with Write-Audit-Publish pointer."""

import sqlalchemy as sa
from alembic import op

revision = "0002_corpus_releases"
down_revision = "0001_spending"


def _release_fk() -> sa.ForeignKey:
    return sa.ForeignKey("corpus_releases.id", ondelete="CASCADE")


def upgrade() -> None:
    op.create_table(
        "corpus_releases",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("corpus", sa.String(40), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("audited_at", sa.DateTime(timezone=True)),
        sa.Column("manifest", sa.Text(), nullable=False),
        sa.Column("checks", sa.Text()),
        sa.CheckConstraint("status IN ('staged', 'passed', 'failed')", name="ck_corpus_releases_status"),
    )
    op.create_index("ix_corpus_releases_corpus", "corpus_releases", ["corpus", "created_at"])
    op.create_table(
        "corpus_documents",
        sa.Column("release_id", sa.String(80), _release_fk(), primary_key=True),
        sa.Column("doc_key", sa.String(40), primary_key=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date()),
        sa.Column("source_url", sa.String(500), nullable=False),
        sa.Column("page_url", sa.String(500), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("text_sha256", sa.String(64), nullable=False),
    )
    op.create_table(
        "corpus_provisions",
        sa.Column("release_id", sa.String(80), _release_fk(), primary_key=True),
        sa.Column("doc_key", sa.String(40), primary_key=True),
        sa.Column("provision_id", sa.String(40), primary_key=True),
        sa.Column("article", sa.String(8), nullable=False),
        sa.Column("clause", sa.Integer()),
        sa.Column("point", sa.String(2)),
        sa.Column("heading", sa.String(300), nullable=False),
        sa.Column("chapter", sa.String(120)),
        sa.Column("start_char", sa.Integer(), nullable=False),
        sa.Column("end_char", sa.Integer(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date()),
    )
    op.create_table(
        "corpus_amendments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("release_id", sa.String(80), _release_fk(), nullable=False),
        sa.Column("source_doc", sa.String(40), nullable=False),
        sa.Column("source_provision", sa.String(40), nullable=False),
        sa.Column("target_doc", sa.String(40), nullable=False),
        sa.Column("target_article", sa.String(8), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
    )
    op.create_index(
        "ix_corpus_amendments_release", "corpus_amendments", ["release_id", "target_doc", "target_article"]
    )
    op.create_table(
        "corpus_chunks",
        sa.Column("release_id", sa.String(80), _release_fk(), primary_key=True),
        sa.Column("chunk_no", sa.Integer(), primary_key=True),
        sa.Column("doc_key", sa.String(40), nullable=False),
        sa.Column("start_char", sa.Integer(), nullable=False),
        sa.Column("end_char", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date()),
        sa.Column("provision_ids", sa.Text(), nullable=False),
    )
    op.create_table(
        "corpus_pointer",
        sa.Column("corpus", sa.String(40), primary_key=True),
        sa.Column("release_id", sa.String(80), sa.ForeignKey("corpus_releases.id"), nullable=False),
        sa.Column("previous_release_id", sa.String(80), sa.ForeignKey("corpus_releases.id")),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "corpus_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("corpus", sa.String(40), nullable=False),
        sa.Column("release_id", sa.String(80)),
        sa.Column("event", sa.String(24), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("detail", sa.Text()),
    )
    op.create_index("ix_corpus_events_corpus", "corpus_events", ["corpus", "at"])


def downgrade() -> None:
    for table in (
        "corpus_events", "corpus_pointer", "corpus_chunks", "corpus_amendments",
        "corpus_provisions", "corpus_documents", "corpus_releases",
    ):
        op.drop_table(table)
