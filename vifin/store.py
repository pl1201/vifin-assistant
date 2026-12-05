import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from sqlalchemy import URL, create_engine, delete, func, insert, select, text
from sqlalchemy.dialects.postgresql import insert as postgres_insert

from vifin.periods import Category, SpendingPeriod, TransactionDraft
from vifin.schema import profiles, sessions, transactions

SESSION_LIFETIME = 8 * 60 * 60
TRANSACTION_COLUMNS = (
    transactions.c.id,
    transactions.c.spent_on,
    transactions.c.category,
    transactions.c.merchant,
    transactions.c.amount_vnd,
)


@dataclass(frozen=True)
class Profile:
    id: UUID
    username: str
    display_name: str


class RequestConflict(ValueError):
    pass


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Store:
    def __init__(self, url: URL):
        self.engine = create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5, hide_parameters=True)
        self.hasher = PasswordHasher()
        self._dummy_hash = self.hasher.hash(secrets.token_urlsafe(24))

    def ready(self) -> None:
        with self.engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM profiles LIMIT 1"))

    def login(self, username: str, password: str) -> str | None:
        username = username.strip().lower()
        with self.engine.begin() as conn:
            profile = conn.execute(
                select(profiles.c.id, profiles.c.password_hash).where(profiles.c.username == username)
            ).first()
            try:
                self.hasher.verify(profile.password_hash if profile else self._dummy_hash, password)
            except VerificationError:
                return None
            if profile is None:
                return None
            token = secrets.token_urlsafe(32)
            conn.execute(delete(sessions).where(sessions.c.expires_at <= func.now()))
            conn.execute(
                insert(sessions).values(
                    token_digest=token_digest(token),
                    profile_id=profile.id,
                    expires_at=datetime.now(UTC) + timedelta(seconds=SESSION_LIFETIME),
                )
            )
        return token

    def session_profile(self, token: str | None) -> Profile | None:
        if not token or len(token) != 43:
            return None
        with self.engine.connect() as conn:
            profile = conn.execute(
                select(profiles.c.id, profiles.c.username, profiles.c.display_name)
                .select_from(sessions.join(profiles, sessions.c.profile_id == profiles.c.id))
                .where(sessions.c.token_digest == token_digest(token), sessions.c.expires_at > func.now())
            ).first()
        return Profile(*profile) if profile else None

    def logout(self, token: str | None) -> None:
        if not token or len(token) != 43:
            return
        with self.engine.begin() as conn:
            conn.execute(delete(sessions).where(sessions.c.token_digest == token_digest(token)))

    def spending(self, profile_id: UUID, period: SpendingPeriod) -> dict:
        conditions = [
            transactions.c.profile_id == profile_id,
            transactions.c.spent_on >= period.start,
            transactions.c.spent_on < period.end,
        ]
        if period.category is not None:
            conditions.append(transactions.c.category == period.category.value)
        grouped = (
            select(
                transactions.c.category,
                func.count().label("count"),
                func.sum(transactions.c.amount_vnd).label("amount_vnd"),
                func.sum(func.sum(transactions.c.amount_vnd)).over().label("total_vnd"),
                func.sum(func.count()).over().label("total_count"),
            )
            .where(*conditions)
            .group_by(transactions.c.category)
            .order_by(func.sum(transactions.c.amount_vnd).desc(), transactions.c.category)
        )
        recent = (
            select(*TRANSACTION_COLUMNS)
            .where(*conditions)
            .order_by(transactions.c.spent_on.desc(), transactions.c.id.desc())
            .limit(20)
        )
        with self.engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
            groups = list(conn.execute(grouped))
            rows = [dict(row) for row in conn.execute(recent).mappings()]
        return {
            "period": period.model_dump(mode="json"),
            "amount_vnd": int(groups[0].total_vnd) if groups else 0,
            "count": int(groups[0].total_count) if groups else 0,
            "breakdown": [
                {"category": r.category, "count": r.count, "amount_vnd": int(r.amount_vnd)} for r in groups
            ],
            "recent": rows,
        }

    def list_transactions(
        self, profile_id: UUID, period: SpendingPeriod, offset: int, limit: int
    ) -> dict:
        statement = select(*TRANSACTION_COLUMNS).where(
            transactions.c.profile_id == profile_id,
            transactions.c.spent_on >= period.start,
            transactions.c.spent_on < period.end,
        )
        if period.category is not None:
            statement = statement.where(transactions.c.category == period.category.value)
        statement = (
            statement.order_by(transactions.c.spent_on.desc(), transactions.c.id.desc())
            .offset(offset)
            .limit(limit + 1)
        )
        with self.engine.connect() as conn:
            rows = [dict(row) for row in conn.execute(statement).mappings()]
        return {"items": rows[:limit], "has_more": len(rows) > limit}

    def find_transaction(self, profile_id: UUID, transaction_id: UUID) -> dict | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                select(*TRANSACTION_COLUMNS).where(
                    transactions.c.profile_id == profile_id, transactions.c.id == transaction_id
                )
            ).mappings().first()
        return dict(row) if row is not None else None

    def add_transaction(self, profile_id: UUID, request_id: UUID, draft: TransactionDraft) -> tuple[dict, bool]:
        values = draft.model_dump()
        values["category"] = Category(values["category"]).value
        with self.engine.begin() as conn:
            row = conn.execute(
                postgres_insert(transactions)
                .values(id=uuid4(), profile_id=profile_id, request_id=request_id, **values)
                .on_conflict_do_nothing(constraint="uq_transactions_request")
                .returning(*TRANSACTION_COLUMNS)
            ).mappings().first()
            if row is not None:
                return dict(row), True
            existing = conn.execute(
                select(*TRANSACTION_COLUMNS).where(
                    transactions.c.profile_id == profile_id, transactions.c.request_id == request_id
                )
            ).mappings().one()
            if any(existing[key] != value for key, value in values.items()):
                raise RequestConflict("Lượt lưu này đã được dùng cho một giao dịch khác.")
            return dict(existing), False
