"""The architecture map must describe the repo as it is.

A box drawn with a solid border claims the component runs; these tests require that claim to point at real
files, that every planned box names its phase, and that the committed SVG is what the renderer produces.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAP_DIR = ROOT / "docs" / "diagrams" / "architecture"

spec = importlib.util.spec_from_file_location("architecture_render", MAP_DIR / "render.py")
render = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = render
spec.loader.exec_module(render)

DATA = render.load()
NODES = {node["id"]: node for node in DATA["node"]}
FLOWS = {flow["id"] for flow in DATA["flow"]}


def test_node_ids_are_unique():
    ids = [node["id"] for node in DATA["node"]]
    assert len(ids) == len(set(ids))


def test_kinds_and_statuses_are_known():
    for node in DATA["node"]:
        assert node["kind"] in render.KINDS, node["id"]
        assert node.get("status", "running") in render.STATUS, node["id"]


@pytest.mark.parametrize("node", [n for n in DATA["node"] if n.get("status", "running") != "planned" and n["kind"] not in {"step", "check", "actor"}], ids=lambda n: n["id"])
def test_running_boxes_point_at_existing_files(node):
    assert node.get("code"), f"{node['id']} is drawn as running but lists no evidence"
    for path in node["code"]:
        assert (ROOT / path).exists(), f"{node['id']} cites missing {path}"


def test_running_pipeline_steps_name_existing_modules():
    rag = ROOT / "vifin" / "rag"
    for node in DATA["node"]:
        chip = node.get("chip", "")
        if node.get("status", "running") == "running" and chip.endswith(".py"):
            assert (rag / chip).exists(), f"{node['id']} chip {chip} is not in vifin/rag"


def test_planned_boxes_name_their_phase():
    for node in DATA["node"]:
        if node.get("status") == "planned" and node["kind"] not in {"step", "check"}:
            assert node.get("phase"), node["id"]
    for group in DATA["group"]:
        if group.get("status") == "planned":
            assert group.get("phase"), group["id"]


def test_edges_join_known_boxes_and_flows():
    for edge in DATA["edge"]:
        assert edge["flow"] in FLOWS
        for end in (edge["from"], edge["to"]):
            node, _, port = end.partition(".")
            assert node in NODES, end
            assert port.split(":")[0] in {"l", "r", "t", "b"}, end


def test_a_running_box_has_no_planned_inputs_drawn_as_running():
    for edge in DATA["edge"]:
        ends = [NODES[edge[key].split(".")[0]] for key in ("from", "to")]
        if any(node.get("status") == "planned" for node in ends):
            assert edge.get("status") == "planned", f"{edge['from']} → {edge['to']} touches a planned box"


def test_committed_svg_matches_the_map():
    committed = (ROOT / "docs" / "images" / f"{DATA['canvas']['name']}.svg").read_text(encoding="utf-8")
    assert committed.replace("\r\n", "\n") == render.render_svg(), "run python docs/diagrams/architecture/render.py --png"
