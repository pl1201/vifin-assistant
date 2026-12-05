"""Write-Audit-Publish and date-aware search on synthetic documents with an in-memory SQLite database."""

from dataclasses import replace
from datetime import date

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool

from tests.rag_fixtures import CHECKS, TEXTS, write_sources
from vifin.rag import release as releases
from vifin.rag.build import build_release
from vifin.rag.chunking import get_chunker
from vifin.rag.parse import parse_text
from vifin.rag.search import CorpusUnavailable, RegulationService
from vifin.schema import corpus_events, metadata


@pytest.fixture
def engine():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def setup(tmp_path):
    raw = tmp_path / "raw"
    catalogue = write_sources(raw)
    checks = tmp_path / "checks.toml"
    checks.write_text(CHECKS, encoding="utf-8")
    return catalogue, raw, checks


def parsed(catalogue, texts=TEXTS):
    return {d.key: parse_text(d.key, texts[d.key], d.body_start, d.body_end) for d in catalogue.indexed()}


def stage_and_audit(engine, catalogue, raw, checks, texts=TEXTS, max_words=40):
    built = build_release(catalogue, raw, get_chunker("recursive", max_words), parsed=parsed(catalogue, texts))
    releases.stage(engine, built)
    return built, releases.audit(engine, built.id, catalogue, raw, checks)


def test_good_release_passes_and_serves_by_date(engine, setup):
    catalogue, raw, checks = setup
    built, results = stage_and_audit(engine, catalogue, raw, checks)
    assert all(r.passed for r in results), [r for r in results if not r.passed]
    service = RegulationService(engine, "mau")
    with pytest.raises(CorpusUnavailable):
        service.search("phiếu thu", date(2031, 6, 1))
    assert releases.publish(engine, built.id)["changed"] is True

    query = "Thời điểm lập phiếu thu mẫu đối với cung cấp dịch vụ"
    early = service.search(query, date(2031, 6, 1))
    assert early["status"] == "answered"
    assert early["hits"][0]["doc_key"] == "1/2030/NĐ-CP"
    assert early["answer"].startswith("Theo [Điều 2, Khoản 2, 1/2030/NĐ-CP]")
    assert early["citation_check"]["ok"]

    amended = service.search(query, date(2033, 6, 1))
    assert {h["doc_key"] for h in amended["hits"]} >= {"2/2032/NĐ-CP"}
    assert all(
        not (h["doc_key"] == "1/2030/NĐ-CP" and any(c["article"] == "2" for c in h["citations"]))
        for h in amended["hits"]
    )

    replaced = service.search("Thời điểm lập phiếu thu điện tử mẫu đối với cung cấp dịch vụ", date(2035, 1, 1))
    assert {h["doc_key"] for h in replaced["hits"]} == {"3/2034/NĐ-CP"}
    assert [d["key"] for d in replaced["in_force"]] == ["3/2034/NĐ-CP"]


def test_partial_amendment_is_shown_with_the_original(engine, setup):
    catalogue, raw, checks = setup
    built, _ = stage_and_audit(engine, catalogue, raw, checks)
    releases.publish(engine, built.id)
    result = RegulationService(engine, "mau").search("nội dung phiếu thu mẫu tên người bán mẫu", date(2033, 6, 1))
    notes = [n for h in result["hits"] for n in h["notes"]]
    assert any(n["source"] == "[Điều 1, Khoản 2, 2/2032/NĐ-CP]" for n in notes)
    assert any(h["companion"] or h["doc_key"] == "2/2032/NĐ-CP" for h in result["hits"])


def test_refusals(engine, setup):
    catalogue, raw, checks = setup
    built, _ = stage_and_audit(engine, catalogue, raw, checks)
    releases.publish(engine, built.id)
    service = RegulationService(engine, "mau")
    before = service.search("Thời điểm lập phiếu thu mẫu", date(2029, 1, 1))
    assert (before["status"], before["reason"], before["hits"]) == ("refused", "no_coverage", [])
    unrelated = service.search("lãi suất tiền gửi tiết kiệm", date(2031, 6, 1))
    assert (unrelated["status"], unrelated["reason"]) == ("refused", "low_support")


def test_faulty_release_is_blocked_and_pointer_kept(engine, setup):
    catalogue, raw, checks = setup
    good, _ = stage_and_audit(engine, catalogue, raw, checks)
    releases.publish(engine, good.id)
    truncated = dict(TEXTS)
    truncated["3/2034/NĐ-CP"] = TEXTS["3/2034/NĐ-CP"].split("Điều 2.")[0] + "TM. CHÍNH PHỦ\n"
    bad, results = stage_and_audit(engine, catalogue, raw, checks, texts=truncated)
    failed = {r.name for r in results if not r.passed}
    assert "structure" in failed
    with pytest.raises(releases.ReleaseError):
        releases.publish(engine, bad.id)
    assert releases.status(engine, "mau")["active"] == good.id
    with engine.connect() as conn:
        events = [e for (e,) in conn.execute(select(corpus_events.c.event).order_by(corpus_events.c.id))]
    assert events[-2:] == ["audit_failed", "publish_blocked"]


def test_checksum_mismatch_fails_audit(engine, setup):
    catalogue, raw, checks = setup
    (raw / catalogue.documents[0].file).write_text("đã bị sửa", encoding="utf-8")
    _, results = stage_and_audit(engine, catalogue, raw, checks)
    assert not next(r for r in results if r.name == "sources_checksum").passed


def test_wrong_expected_count_fails_structure(engine, tmp_path):
    raw = tmp_path / "raw"
    catalogue = write_sources(raw)
    catalogue = replace(catalogue, documents=(replace(catalogue.documents[0], expected_articles=5),
                                              *catalogue.documents[1:]))
    checks = tmp_path / "checks.toml"
    checks.write_text(CHECKS, encoding="utf-8")
    _, results = stage_and_audit(engine, catalogue, raw, checks)
    assert not next(r for r in results if r.name == "structure").passed


def test_rollback_restores_previous_release(engine, setup):
    catalogue, raw, checks = setup
    first, _ = stage_and_audit(engine, catalogue, raw, checks)
    releases.publish(engine, first.id)
    second, _ = stage_and_audit(engine, catalogue, raw, checks, max_words=20)
    releases.publish(engine, second.id)
    service = RegulationService(engine, "mau")
    assert service.search("Thời điểm lập phiếu thu mẫu", date(2031, 6, 1))["release_id"] == second.id
    assert releases.rollback(engine, "mau")["active"] == first.id
    assert service.search("Thời điểm lập phiếu thu mẫu", date(2031, 6, 1))["release_id"] == first.id
    with pytest.raises(releases.ReleaseError):
        releases.audit(engine, first.id, catalogue, raw, checks)


def test_chunks_never_mix_validity(engine, setup):
    catalogue, raw, checks = setup
    built = build_release(catalogue, raw, get_chunker("fixed", 400), parsed=parsed(catalogue))
    base_chunks = [c for c in built.chunks if c.doc_key == "1/2030/NĐ-CP"]
    assert [(c.valid_from, c.valid_to) for c in base_chunks] == [
        (date(2031, 1, 1), date(2034, 1, 1)),
        (date(2031, 1, 1), date(2032, 1, 1)),
        (date(2031, 1, 1), date(2034, 1, 1)),
        (date(2031, 1, 1), date(2032, 1, 1)),
    ]


def test_chapter_heading_between_articles_is_never_quoted(engine, setup):
    """Regression: a chunk that carries a chapter heading crashed `search` when the heading matched best."""
    catalogue, raw, checks = setup
    heading = "Chương II\nLƯU TRỮ PHIẾU THU MẪU ĐIỆN TỬ CHUYỂN ĐỔI GIẤY\n"
    texts = {**TEXTS, "3/2034/NĐ-CP": TEXTS["3/2034/NĐ-CP"].replace("Điều 2. Xử lý", heading + "Điều 2. Xử lý")}
    built = build_release(catalogue, raw, get_chunker("recursive", 400), parsed=parsed(catalogue, texts))
    assert any("LƯU TRỮ PHIẾU THU" in c.text for c in built.chunks), "fixture must put the heading in a chunk"
    releases.stage(engine, built)
    releases.audit(engine, built.id, catalogue, raw, checks)
    releases.publish(engine, built.id)
    result = RegulationService(engine, "mau").search("lưu trữ phiếu thu mẫu điện tử chuyển đổi giấy", date(2035, 1, 1))
    assert all("LƯU TRỮ PHIẾU THU" not in h["quote"] for h in result["hits"])
