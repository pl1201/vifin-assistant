# ViFin Assistant

ViFin is a local Vietnamese spending assistant for synthetic profiles. Phase 1 covers the complete spending flow from a Gradio workspace through shared FastAPI business logic to PostgreSQL. The current milestone adds a **versioned regulation corpus**: official gazette texts on invoices are parsed to Điều/Khoản, released through Write-Audit-Publish, and searched by the date on which a rule applies. The model and retrieval services have optional Compose profiles. Spending continues to work when they are offline.

**Tóm tắt tiếng Việt.** Bản hiện tại có tổng quan theo tháng, tra giao dịch, nhập tay và hỏi chi tiêu. Backend xác định kỳ và tính tổng VND bằng SQL. Mỗi hồ sơ chỉ đọc được dữ liệu của chính mình. Tab **Tra quy định** trả lời theo ngày áp dụng:

- Ngày 01/03/2024 dẫn đến Điều 9 Nghị định 123/2020/NĐ-CP.
- Ngày 01/09/2025 dẫn đến khoản sửa đổi tại Khoản 6 Điều 1 Nghị định 70/2025/NĐ-CP.
- Ngày 01/08/2026 dẫn đến Điều 9 Nghị định 254/2026/NĐ-CP.

Mỗi phiên bản kho chỉ được phục vụ sau khi qua bộ kiểm tra, và có thể rollback.

| Spending overview | Regulation search on 01/09/2025 |
| --- | --- |
| ![Overview](docs/images/ui-overview.png) | ![Regulations](docs/images/ui-regulations-2025-09-01.png) |

![Write-Audit-Publish for the regulation corpus](docs/images/wap-flow.png)

## Architecture

[![ViFin architecture overview](docs/images/architecture-overview.png)](docs/images/architecture-overview.svg)

Solid boxes run in this repo and list the files that prove it; dashed boxes are planned and name their SPEC phase. The map is data in [overview.toml](docs/diagrams/architecture/overview.toml), and a test fails if a solid box cites a missing file or the committed SVG drifts from the data. How to read and update it: [docs/architecture-map.md](docs/architecture-map.md).

## Grounded answers and evaluation

With `VIFIN_LLM_URL` set (the vLLM service of the `gpu` profile), the regulation tab lets the model rephrase the retrieved passages into a short answer. Retrieval still decides whether to answer and what may be cited; the citation guard rejects any draft without a citation or with a provision that was not retrieved, and the user then gets the verbatim quote instead. Refusals never reach the model. `python -m vifin.eval` scores retrieval (Recall@k, MRR, nDCG, an ablation over chunkers and BM25 bigrams), refusals and generation against a 154-question set with a held-out test split. The questions are still unreviewed drafts, so no evaluation number is reported yet. Method and status: [docs/eval.md](docs/eval.md).

## Ops lab: Kubernetes and a signed image

The same image also runs on a local kind cluster through two Helm charts: PostgreSQL as its own release, and the app with a pre-upgrade migration hook, two API replicas gated on database readiness, the Compose nginx config, a nightly corpus CronJob and default-deny NetworkPolicies. `python ops/k8s.py up`, `smoke` and `drill` bring it up on `127.0.0.1:7870`, check it end to end, ship a broken release that Helm rolls back while the old pods keep serving, and probe the network rules. CI builds the image once, blocks fixable HIGH/CRITICAL findings with Trivy, attaches a CycloneDX SBOM, pushes to GHCR and signs it with cosign. Details and measured results: [docs/ops-kubernetes.md](docs/ops-kubernetes.md).

![ViFin on kind](docs/images/ops-kubernetes.png)

## Run the local preview

Requires Python 3.12 and Docker Compose with a Linux engine. Run these commands from the repository root.

```powershell
python ops/manage.py init
docker compose --profile ops up -d --build --wait
python ops/manage.py credentials
```

Open [ViFin](http://127.0.0.1:7860). Sign in with either generated demo account. Ask **“Tháng 11/2026 tôi tiêu bao nhiêu cho ăn uống?”** An's seeded answer is **579.000 ₫** across six transactions, including November 30. Bình's seeded answer is **360.000 ₫** across three transactions.

Load the regulation corpus once the stack is up. The commands download the four gazette files, verify their SHA-256, then write, audit and publish a release. Open the **Tra quy định** tab afterwards.

```powershell
python ops/manage.py corpus-fetch
python ops/manage.py corpus-release
```

Grafana is available at [localhost:3008](http://127.0.0.1:3008) when the ops profile is enabled. Sign in as admin with the locally generated VIFIN_GRAFANA_PASSWORD in the ignored .env file. The preconfigured dashboard covers API readiness, status codes and latency.

## Verify and operate

```powershell
uv sync --locked --python 3.12
uv run --locked ruff check vifin migrations ops tests
uv run --locked pytest -q
python ops/smoke.py --regulations
python ops/manage.py restore-check
python ops/manage.py corpus-drill
```

The regulations flag of the smoke command asks one question for three dates through Nginx. It checks the cited provision for each date and the refusal for a date before coverage. The drill writes a faulty release, confirms that publishing is blocked and the pointer is unchanged, then rolls back and records the result in results/phase2-corpus-drill. The smoke command compares both profiles with independent SQL and checks cross-profile access. Use the optional writes flag on a synthetic test stack to insert one December entry and verify idempotent replay. The restore command creates an archive in the ignored backups folder, restores it to an isolated database, and runs the spending query on that database.

| Documentation | What it covers |
| --- | --- |
| [Phase 1 runbook](docs/phase1.md) | Startup, credentials, operational checks and stage limits |
| [Versioned regulation corpus](docs/rag-releases.md) | Sources, validity model, Write-Audit-Publish, release checks, drill evidence, limits |
| [Evaluation](docs/eval.md) | Grounded answers, question set and review, metrics, held-out split, current status |
| [Comparison with the reference platform](docs/comparison.md) | What was adopted, what differs, what remains |
| [Product blueprint](docs/product-blueprint.md) | Target screens, flows, release criteria and order of work |
| [Category MLOps lab](docs/ml-ops-lab.md) | CPU training, model release checks, replay and rollback on synthetic examples |
| [Production plan](docs/production-plan.md) | Product milestones, privacy and operations |
| [Model decision](docs/decisions/ADR-001-model-serving.md) | Local RTX 5060 measurements for the candidate models |
