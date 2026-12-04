# ViFin Assistant

ViFin is a local Vietnamese spending assistant for synthetic profiles. Phase 1 covers the complete spending flow from a Gradio workspace through shared FastAPI business logic to PostgreSQL. The model and retrieval services have optional Compose profiles. Spending continues to work when they are offline.

**Tóm tắt tiếng Việt.** Bản hiện tại có tổng quan theo tháng, tra giao dịch, nhập tay và hỏi chi tiêu. Backend xác định kỳ và tính tổng VND bằng SQL. Mỗi hồ sơ chỉ đọc được dữ liệu của chính mình.

## Run the local preview

Requires Python 3.12 and Docker Compose with a Linux engine. Run these commands from the repository root.

```powershell
python ops/manage.py init
docker compose --profile ops up -d --build --wait
python ops/manage.py credentials
```

Open [ViFin](http://127.0.0.1:7860). Sign in with either generated demo account. Ask **“Tháng 11/2026 tôi tiêu bao nhiêu cho ăn uống?”** An's seeded answer is **579.000 ₫** across six transactions, including November 30. Bình's seeded answer is **360.000 ₫** across three transactions.

Grafana is available at [localhost:3008](http://127.0.0.1:3008) when the ops profile is enabled. Sign in as admin with the locally generated VIFIN_GRAFANA_PASSWORD in the ignored .env file. The preconfigured dashboard covers API readiness, status codes and latency.

## Verify and operate

```powershell
uv sync --locked --python 3.12
uv run --locked ruff check vifin migrations ops tests
uv run --locked pytest -q
python ops/smoke.py
python ops/manage.py restore-check
```

The smoke command compares both profiles with independent SQL and checks cross-profile access. Use the optional writes flag on a synthetic test stack to insert one December entry and verify idempotent replay. The restore command creates an archive in the ignored backups folder, restores it to an isolated database, and runs the spending query on that database.

| Documentation | What it covers |
| --- | --- |
| [Phase 1 runbook](docs/phase1.md) | Startup, credentials, operational checks and stage limits |
| [Production plan](docs/production-plan.md) | Product milestones, privacy and operations |
| [Model decision](docs/decisions/ADR-001-model-serving.md) | Local RTX 5060 measurements for the candidate models |
