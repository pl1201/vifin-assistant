import os
from datetime import date
from uuid import NAMESPACE_URL, UUID, uuid5

from argon2 import PasswordHasher
from psycopg import sql
from sqlalchemy import create_engine, text
from sqlalchemy.dialects.postgresql import insert

from vifin.schema import profiles, transactions
from vifin.settings import database_url

PROFILES = (
    ("an-demo", "An", "VIFIN_DEMO_AN_PASSWORD"),
    ("binh-demo", "Bình", "VIFIN_DEMO_BINH_PASSWORD"),
)

AN_NOVEMBER = (
    (1, "food", "Quán Cơm Mẫu", 68_000),
    (5, "food", "Bếp Ký Túc Mẫu", 92_000),
    (7, "transport", "Tuyến Xe Mẫu", 120_000),
    (10, "study", "Tiệm Sách Mẫu", 245_000),
    (12, "food", "Quán Trưa Mẫu", 135_000),
    (15, "essentials", "Gian Hàng Mẫu", 182_000),
    (19, "food", "Bếp Rau Mẫu", 88_000),
    (21, "transport", "Vé Tháng Mẫu", 80_000),
    (24, "food", "Góc Cà Phê Mẫu", 76_000),
    (25, "study", "Xưởng In Mẫu", 85_000),
    (28, "other", "Câu Lạc Bộ Mẫu", 65_000),
    (30, "food", "Bữa Tối Mẫu", 120_000),
)

BINH_NOVEMBER = (
    (2, "food", "Quán Nhỏ Mẫu", 83_000),
    (8, "study", "Kệ Sách Mẫu", 195_000),
    (16, "food", "Bếp Sân Mẫu", 215_000),
    (20, "transport", "Xe Buýt Mẫu", 52_000),
    (30, "food", "Quầy Ăn Mẫu", 62_000),
)


def seed_rows(profile_id: UUID, user_index: int) -> list[dict]:
    def row(on_date: date, category: str, merchant: str, amount: int) -> dict:
        namespace = f"{on_date.isoformat()}:{category}:{merchant}"
        return {
            "id": uuid5(profile_id, f"transaction:{namespace}"), "profile_id": profile_id,
            "request_id": uuid5(profile_id, f"request:{namespace}"), "spent_on": on_date,
            "category": category, "merchant": merchant, "amount_vnd": amount,
        }

    rows = [
        row(date(2026, 11, day), category, merchant, amount)
        for day, category, merchant, amount in (AN_NOVEMBER if user_index == 0 else BINH_NOVEMBER)
    ]
    for month in (7, 8, 9, 10, 12):
        rows.extend(
            [
                row(date(2026, month, 1), "food", "Bếp Tháng Mẫu", 35_000 + user_index * 20_000),
                row(date(2026, month, 3), "transport", "Trạm Xe Mẫu", 20_000 + month * 1_000),
                row(date(2026, month, 5), "study", "Góc Học Tập Mẫu", 70_000 + month * 2_000),
            ]
        )
    rows.append(row(date(2026, 10, 31), "food", "Quán Cuối Tháng Mẫu", 49_000))
    return rows


def main() -> None:
    password = os.environ["VIFIN_APP_DB_PASSWORD"]
    demo_passwords = [os.environ[key] for _, _, key in PROFILES]
    if any(len(value) < 16 for value in (password, *demo_passwords)) or len(set(demo_passwords)) != 2:
        raise SystemExit("Configure separate generated passwords before starting ViFin.")
    hasher = PasswordHasher()
    engine = create_engine(database_url(admin=True))
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(251156)"))
        raw = conn.connection.driver_connection
        if not conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'vifin_app'")).scalar():
            raw.execute(sql.SQL("CREATE ROLE vifin_app LOGIN PASSWORD {}").format(sql.Literal(password)))
        else:
            raw.execute(sql.SQL("ALTER ROLE vifin_app PASSWORD {}").format(sql.Literal(password)))
        conn.execute(text("GRANT USAGE ON SCHEMA public TO vifin_app"))
        conn.execute(text("GRANT SELECT ON profiles, sessions, transactions TO vifin_app"))
        conn.execute(text("GRANT INSERT, DELETE ON sessions TO vifin_app"))
        conn.execute(text("GRANT INSERT ON transactions TO vifin_app"))
        conn.execute(text(
            "GRANT SELECT ON corpus_releases, corpus_documents, corpus_provisions, corpus_amendments, "
            "corpus_chunks, corpus_pointer TO vifin_app"
        ))
        for index, (username, display_name, _) in enumerate(PROFILES):
            profile_id = uuid5(NAMESPACE_URL, f"vifin:synthetic:{username}")
            conn.execute(
                insert(profiles)
                .values(
                    id=profile_id, username=username, display_name=display_name,
                    password_hash=hasher.hash(demo_passwords[index]),
                )
                .on_conflict_do_nothing(index_elements=[profiles.c.id])
            )
            conn.execute(insert(transactions).values(seed_rows(profile_id, index)).on_conflict_do_nothing())
    engine.dispose()
    print("Synthetic profiles and spending fixtures ready.")


if __name__ == "__main__":
    main()
