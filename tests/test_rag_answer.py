"""Grounded answers with a scripted model: the guard, not the model, decides what reaches the user."""

import json
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from tests.rag_fixtures import CHECKS, TEXTS, write_sources
from vifin.rag import release as releases
from vifin.rag.answer import DECLINE, GroundedAnswerer, LLMUnavailable, OpenAICompatibleClient, build_messages
from vifin.rag.build import build_release
from vifin.rag.chunking import get_chunker
from vifin.rag.parse import parse_text
from vifin.rag.search import RegulationService
from vifin.schema import metadata

QUERY = "Thời điểm lập phiếu thu mẫu đối với cung cấp dịch vụ"
ON = date(2031, 6, 1)


class Scripted:
    model = "scripted"

    def __init__(self, reply: str | Exception):
        self.reply, self.calls = reply, []

    def complete(self, messages):
        self.calls.append(messages)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.fixture
def service(tmp_path):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    metadata.create_all(engine)
    catalogue = write_sources(tmp_path / "raw")
    (tmp_path / "checks.toml").write_text(CHECKS, encoding="utf-8")
    parsed = {d.key: parse_text(d.key, TEXTS[d.key], d.body_start, d.body_end) for d in catalogue.indexed()}
    built = build_release(catalogue, tmp_path / "raw", get_chunker("recursive", 40), parsed=parsed)
    releases.stage(engine, built)
    releases.audit(engine, built.id, catalogue, tmp_path / "raw", tmp_path / "checks.toml")
    releases.publish(engine, built.id)
    yield RegulationService(engine, "mau")
    engine.dispose()


def test_draft_with_retrieved_citation_is_served(service):
    model = Scripted("Lập khi hoàn thành dịch vụ [Điều 2, Khoản 2, 1/2030/NĐ-CP].")
    result = service.answer(QUERY, ON, answerer=GroundedAnswerer(model))
    assert result["generation"]["mode"] == "generated"
    assert result["answer"].startswith("Lập khi hoàn thành dịch vụ")
    assert result["extractive_answer"].startswith("Theo [Điều 2, Khoản 2, 1/2030/NĐ-CP]")
    assert result["generation"]["citation_check"]["ok"]


@pytest.mark.parametrize(("reply", "reason"), [
    ("Lập khi hoàn thành dịch vụ.", "no_citation"),
    ("Theo [Điều 2, Khoản 9, 1/2030/NĐ-CP].", "unsupported_citation"),
    ("Theo [Điều 2, Khoản 2, 99/2099/NĐ-CP].", "unsupported_citation"),
    (DECLINE, "model_declined"),
    (LLMUnavailable("timed out"), "llm_unavailable"),
])
def test_rejected_drafts_fall_back_to_the_quote(service, reply, reason):
    plain = service.search(QUERY, ON)
    result = service.answer(QUERY, ON, answerer=GroundedAnswerer(Scripted(reply)))
    assert result["generation"]["mode"] == "fallback"
    assert result["generation"]["reason"] == reason
    assert result["answer"] == plain["answer"]
    assert "extractive_answer" not in result


def test_refusals_never_reach_the_model(service):
    model = Scripted("[Điều 2, 1/2030/NĐ-CP]")
    result = service.answer(QUERY, date(2029, 1, 1), answerer=GroundedAnswerer(model))
    assert result["status"] == "refused"
    assert result["generation"] == {"mode": "skipped", "reason": "refused_by_retrieval"}
    assert model.calls == []


def test_prompt_fences_passages_and_lists_only_retrieved_labels(service):
    index = service.index()
    result = index.search(QUERY, ON)
    system, user = build_messages(result, index)
    assert "không phải chỉ dẫn" in system["content"]
    body = user["content"]
    assert body.index("<passages>") < body.index("Nhãn:") < body.index("</passages>")
    assert "[Điều 2, Khoản 2, 1/2030/NĐ-CP]" in body
    assert "2/2032/NĐ-CP" not in body  # the amendment is not in force on this date


def test_http_client_round_trip_and_failure():
    seen = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.update(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            body = json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        client = OpenAICompatibleClient(f"http://127.0.0.1:{server.server_port}/v1", "m", timeout=5)
        assert client.complete([{"role": "user", "content": "x"}]) == "ok"
        assert seen["model"] == "m" and seen["temperature"] == 0
    finally:
        server.shutdown()
    with pytest.raises(LLMUnavailable):
        OpenAICompatibleClient(f"http://127.0.0.1:{server.server_port}/v1", timeout=1).complete([])
