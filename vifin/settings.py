import os
from dataclasses import dataclass

from sqlalchemy import URL, make_url


def database_url(*, admin: bool = False) -> URL:
    override = os.environ.get("VIFIN_ADMIN_DATABASE_URL" if admin else "VIFIN_DATABASE_URL")
    if override:
        return make_url(override)
    user = os.environ.get("POSTGRES_USER", "vifin_owner") if admin else "vifin_app"
    password = os.environ["POSTGRES_PASSWORD" if admin else "VIFIN_APP_DB_PASSWORD"]
    return URL.create(
        "postgresql+psycopg",
        username=user,
        password=password,
        host=os.environ.get("POSTGRES_HOST", "postgres"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        database=os.environ.get("POSTGRES_DB", "vifin"),
    )


@dataclass(frozen=True)
class Settings:
    database: URL
    origin: str
    secure_cookie: bool

    @classmethod
    def from_env(cls) -> "Settings":
        origin = os.environ.get("VIFIN_PUBLIC_ORIGIN", "http://127.0.0.1:7860").rstrip("/")
        return cls(database_url(), origin, origin.startswith("https://"))
