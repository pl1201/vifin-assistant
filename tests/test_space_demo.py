"""The static demo must answer exactly like the served path: JSON-loaded index == database-loaded index."""

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from tests.rag_fixtures import TEXTS, write_sources
from vifin.rag import release as releases
from vifin.rag.build import build_release
from vifin.rag.chunking import get_chunker
from vifin.rag.parse import parse_text
from vifin.rag.search import RegulationIndex
from vifin.schema import metadata

SPACE = Path(__file__).resolve().parent.parent / "space"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"space_{name}", SPACE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def index(tmp_path) -> RegulationIndex:
    engine = create_engine("sqlite://", poolclass=StaticPool)
    metadata.create_all(engine)
    catalogue = write_sources(tmp_path / "raw")
    parsed = {d.key: parse_text(d.key, TEXTS[d.key], d.body_start, d.body_end) for d in catalogue.indexed()}
    built = build_release(catalogue, tmp_path / "raw", get_chunker("recursive", 40), parsed=parsed)
    releases.stage(engine, built)
    yield RegulationIndex.load(engine, built.id)
    engine.dispose()


@pytest.mark.parametrize(("query", "on"), [
    ("Thời điểm lập phiếu thu mẫu đối với cung cấp dịch vụ", date(2031, 6, 1)),
    ("Thời điểm lập phiếu thu mẫu đối với cung cấp dịch vụ", date(2033, 6, 1)),
    ("nội dung phiếu thu mẫu tên người bán mẫu", date(2033, 6, 1)),
    ("Thời điểm lập phiếu thu điện tử mẫu đối với cung cấp dịch vụ", date(2035, 1, 1)),
    ("Thời điểm lập phiếu thu mẫu", date(2029, 1, 1)),
    ("lãi suất tiền gửi tiết kiệm", date(2031, 6, 1)),
])
def test_exported_index_answers_like_the_database_index(index, query, on):
    exported = json.loads(json.dumps(load("build").export_index(index), ensure_ascii=False))
    rebuilt = load("demo").index_from(exported)
    assert rebuilt.search(query, on) == index.search(query, on)


def test_page_lists_only_files_that_exist():
    build = load("build")
    root = SPACE.parent
    assert all((root / m).is_file() for m in build.MODULES)
    assert all((SPACE / name).is_file() for name in build.PAGE + ["SPACE_README.md"])
    assert f"pyodide/v{build.PYODIDE}/" in (SPACE / "app.js").read_text(encoding="utf-8")
