import logging
import os
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from time import perf_counter
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from vifin.periods import (
    QuestionNeedsClarification,
    SpendingPeriod,
    SpendingQuestion,
    TransactionDraft,
    label_period,
    parse_question,
    today_vietnam,
)
from vifin.rag.answer import GroundedAnswerer, OpenAICompatibleClient
from vifin.rag.search import CorpusUnavailable, RegulationService
from vifin.settings import Settings
from vifin.store import SESSION_LIFETIME, Profile, RequestConflict, Store

COOKIE = "vifin_session"
LOGGER = logging.getLogger("uvicorn.error")
LOGIN_PAGE = Path(__file__).with_name("login.html").read_text(encoding="utf-8")


class RegulationQuery(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    as_of: date | None = None
    k: int = Field(default=5, ge=1, le=8)
    generate: bool = True


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=128)


def create_app(settings: Settings | None = None, *, mount_ui: bool = True) -> FastAPI:
    settings = settings or Settings.from_env()
    store = Store(settings.database)
    metrics = CollectorRegistry()
    requests = Counter("vifin_http_requests", "API requests", ["route", "status"], registry=metrics)
    duration = Histogram("vifin_http_duration_seconds", "API latency", ["route"], registry=metrics)
    searches = Counter(
        "vifin_regulation_searches", "Regulation searches by outcome", ["status", "reason"], registry=metrics
    )
    guard_failures = Counter(
        "vifin_citation_guard_failures", "Answers whose citations were not all retrieved", registry=metrics
    )
    generations = Counter(
        "vifin_regulation_generations", "Grounded answer drafts by outcome", ["mode", "reason"], registry=metrics
    )
    regulations = RegulationService(store.engine)
    client = OpenAICompatibleClient.from_env()
    answerer = GroundedAnswerer(client) if client else None

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            yield
        finally:
            store.engine.dispose()

    app = FastAPI(title="ViFin Assistant", version="0.1.0", lifespan=lifespan)

    @app.middleware("http")
    async def track_request(request: Request, call_next):
        started = perf_counter()
        request_id = uuid4().hex
        origin = request.headers.get("origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and (
            (origin is not None and origin != settings.origin)
            or request.headers.get("sec-fetch-site") == "cross-site"
        ):
            response = JSONResponse({"detail": "Nguồn yêu cầu không hợp lệ."}, status_code=403)
        else:
            response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.path.startswith(("/api/", "/auth/", "/app")):
            response.headers["Cache-Control"] = "no-store"
        if request.url.path.startswith(("/api/", "/auth/")):
            path = getattr(request.scope.get("route"), "path", "unmatched")
            elapsed = perf_counter() - started
            requests.labels(path, response.status_code).inc()
            duration.labels(path).observe(elapsed)
            LOGGER.info(
                "request_id=%s method=%s route=%s status=%s duration_ms=%.1f",
                request_id, request.method, path, response.status_code, elapsed * 1000,
            )
        return response

    @app.exception_handler(SQLAlchemyError)
    async def database_unavailable(_: Request, error: SQLAlchemyError):
        LOGGER.error("database_unavailable error_type=%s", type(error).__name__)
        return JSONResponse({"detail": "Cơ sở dữ liệu tạm thời gián đoạn."}, status_code=503)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError):
        fields = [".".join(str(part) for part in entry["loc"]) for entry in error.errors()]
        return JSONResponse({"detail": "Thông tin gửi lên không hợp lệ.", "fields": fields}, status_code=422)

    def require_profile(request: Request) -> Profile:
        profile = store.session_profile(request.cookies.get(COOKIE))
        if profile is None:
            raise HTTPException(status_code=401, detail="Hãy đăng nhập lại.")
        return profile

    @app.get("/", include_in_schema=False)
    def landing(request: Request):
        if mount_ui and store.session_profile(request.cookies.get(COOKIE)):
            return RedirectResponse("/app/")
        return HTMLResponse(LOGIN_PAGE, headers={"Cache-Control": "no-store"})

    @app.get("/healthz")
    def health():
        return {"status": "ok"}

    @app.get("/readyz")
    def ready():
        store.ready()
        return {"status": "ready"}

    @app.get("/metrics", include_in_schema=False)
    def expose_metrics():
        return Response(generate_latest(metrics), media_type=CONTENT_TYPE_LATEST)

    @app.post("/auth/login")
    def login(payload: Login, response: Response):
        token = store.login(payload.username, payload.password)
        if token is None:
            raise HTTPException(status_code=401, detail="Tên đăng nhập hoặc mật khẩu chưa đúng.")
        response.set_cookie(
            COOKIE, token, max_age=SESSION_LIFETIME, httponly=True,
            secure=settings.secure_cookie, samesite="lax", path="/",
        )
        return {"signed_in": True}

    @app.post("/auth/logout")
    def logout(request: Request, response: Response):
        store.logout(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path="/", secure=settings.secure_cookie, httponly=True, samesite="lax")
        return {"signed_out": True}

    @app.get("/api/me")
    def current_profile(profile: Profile = Depends(require_profile)):
        return {"username": profile.username, "display_name": profile.display_name}

    @app.post("/api/spending")
    def query_spending(period: SpendingPeriod, profile: Profile = Depends(require_profile)):
        return store.spending(profile.id, period)

    @app.post("/api/assistant/spending")
    def ask_spending(payload: SpendingQuestion, profile: Profile = Depends(require_profile)):
        try:
            period = parse_question(payload.question)
        except QuestionNeedsClarification as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return {**store.spending(profile.id, period), "range_text": label_period(period).range_text}

    @app.post("/api/transactions/search")
    def list_transactions(
        period: SpendingPeriod,
        profile: Profile = Depends(require_profile),
        limit: Annotated[int, Query(ge=1, le=50)] = 20,
        offset: Annotated[int, Query(ge=0, le=2000)] = 0,
    ):
        return store.list_transactions(profile.id, period, offset, limit)

    @app.get("/api/transactions/{transaction_id}")
    def transaction_detail(transaction_id: UUID, profile: Profile = Depends(require_profile)):
        row = store.find_transaction(profile.id, transaction_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy giao dịch.")
        return row

    @app.post("/api/transactions")
    def create_transaction(
        draft: TransactionDraft, response: Response, request_id: Annotated[UUID, Header(alias="Idempotency-Key")],
        profile: Profile = Depends(require_profile),
    ):
        try:
            row, created = store.add_transaction(profile.id, request_id, draft)
        except RequestConflict as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        response.status_code = 201 if created else 200
        return row

    @app.get("/api/regulations/release")
    def regulation_release(profile: Profile = Depends(require_profile)):
        try:
            return regulations.describe()
        except CorpusUnavailable as error:
            raise HTTPException(status_code=503, detail=str(error)) from error

    @app.post("/api/regulations/search")
    def regulation_search(payload: RegulationQuery, profile: Profile = Depends(require_profile)):
        try:
            result = regulations.answer(payload.query, payload.as_of or today_vietnam(), payload.k,
                                        answerer if payload.generate else None)
        except CorpusUnavailable as error:
            searches.labels("unavailable", "no_release").inc()
            raise HTTPException(status_code=503, detail=str(error)) from error
        searches.labels(result["status"], result["reason"] or "none").inc()
        if result.get("citation_check") and not result["citation_check"]["ok"]:
            guard_failures.inc()
        if generation := result.get("generation"):
            generations.labels(generation["mode"], generation["reason"] or "none").inc()
            generation.pop("draft", None)  # a rejected draft is evidence for evaluation, not for the user
        for hit in result["hits"]:
            hit.pop("text", None)
        return result

    if not mount_ui:
        return app
    os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")
    from vifin.ui import mount

    return mount(app, store, COOKIE)
