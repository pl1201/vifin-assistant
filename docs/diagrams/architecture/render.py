"""Render the ViFin architecture map from overview.toml to SVG, and optionally to PNG.

The map is data: every box has a kind, a status and, when it runs, the repo paths that prove it.
tests/test_architecture_map.py checks those paths and that the committed SVG matches this renderer.

    python docs/diagrams/architecture/render.py            # SVG only, standard library
    python docs/diagrams/architecture/render.py --png      # also PNG, needs Playwright and Edge
"""

from __future__ import annotations

import argparse
import html
import math
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "overview.toml"
OUT = HERE.parent.parent / "images"

SANS = "'Segoe UI', 'Noto Sans', system-ui, sans-serif"
MONO = "'Cascadia Mono', Consolas, 'DejaVu Sans Mono', monospace"
INK = "#1f2933"
MUTED = "#5f6b76"

KINDS = {
    "external": {"stroke": "#7b8794", "fill": "#ffffff", "label": "hệ thống bên ngoài"},
    "job": {"stroke": "#3f9a5a", "fill": "#eef7f0", "label": "pipeline hoặc job"},
    "service": {"stroke": "#52606d", "fill": "#ffffff", "label": "service"},
    "store": {"stroke": "#4f6fa8", "fill": "#eaf0fa", "label": "kho dữ liệu"},
    "queue": {"stroke": "#c08a1e", "fill": "#fff6dc", "label": "hàng đợi"},
    "gateway": {"stroke": "#7c5cc4", "fill": "#f3eefc", "label": "cổng vào"},
    "check": {"stroke": "#52606d", "fill": "#ffffff", "label": "kiểm tra hoặc guard"},
    "step": {"stroke": "#3f9a5a", "fill": "#f4faf5", "label": "bước"},
    "actor": {"stroke": "#52606d", "fill": "#ffffff", "label": "người"},
}
STATUS = {
    "running": "đang chạy, có code và bằng chứng",
    "partial": "có một phần",
    "planned": "kế hoạch",
}


def text_width(text: str, size: float, mono: bool = False) -> float:
    if mono:
        return len(text) * size * 0.6
    width = 0.0
    for char in text:
        if char in "il.,:;'|!()[]":
            width += 0.28
        elif char in "mwMW":
            width += 0.82
        elif char.isupper() or char.isdigit():
            width += 0.6
        elif char == " ":
            width += 0.28
        else:
            width += 0.52
    return width * size


def wrap(text: str, size: float, width: float, mono: bool = False) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split(" "):
            candidate = f"{line} {word}".strip()
            if line and text_width(candidate, size, mono) > width:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
    return lines


def esc(text: str) -> str:
    return html.escape(text, quote=True)


@dataclass
class Box:
    id: str
    kind: str
    x: float
    y: float
    w: float
    h: float = 0
    title: str = ""
    tech: str = ""
    bullets: list[str] = field(default_factory=list)
    code: list[str] = field(default_factory=list)
    status: str = "running"
    phase: str = ""
    novel: str = ""
    chip: str = ""
    group: str = ""

    def port(self, spec: str) -> tuple[float, float, str]:
        side, _, fraction = spec.partition(":")
        f = float(fraction) if fraction else 0.5
        if side == "l":
            return self.x, self.y + self.h * f, side
        if side == "r":
            return self.x + self.w, self.y + self.h * f, side
        if side == "t":
            return self.x + self.w * f, self.y, side
        if side == "b":
            return self.x + self.w * f, self.y + self.h, side
        raise ValueError(f"unknown side {spec!r} on {self.id}")


class Canvas:
    def __init__(self, data: dict):
        self.data = data
        self.parts: list[str] = []
        self.boxes: dict[str, Box] = {}
        self.flows = {flow["id"]: flow for flow in data["flow"]}

    # Layout --------------------------------------------------------------
    def measure(self, box: Box) -> float:
        if box.kind in {"step", "check"} and not box.bullets:
            inner = box.w - 28 - (text_width(box.chip, 10.5, True) + 22 if box.chip else 0)
            lines = wrap(box.title, 13, inner)
            return max(38, 14 + 17 * len(lines) + (14 if box.tech else 0))
        if box.kind == "actor":
            return 64
        inner = box.w - 28
        height = 16 + 20 * len(wrap(box.title, 15.5, inner - self.badge_width(box)))
        if box.tech:
            height += 15 * len(wrap(box.tech, 10.5, inner, True))
        height += 8
        for bullet in box.bullets:
            height += 16.5 * len(wrap(bullet, 12.3, inner - 12))
        if box.code:
            height += 6 + 14 * len(wrap(" · ".join(box.code), 10, inner, True))
        return height + 12

    def badge_width(self, box: Box) -> float:
        width = 0.0
        if box.novel:
            width += text_width(box.novel, 9, True) + 22
        if box.status == "planned" and box.phase:
            width += text_width(box.phase, 9, True) + 22
        elif box.status == "partial":
            width += text_width("MỘT PHẦN", 9, True) + 22
        return width

    def layout(self) -> None:
        for item in self.data.get("node", []):
            box = Box(**{key: value for key, value in item.items() if key in Box.__dataclass_fields__})
            if not box.h:
                box.h = self.measure(box)
            self.boxes[box.id] = box
        for item in self.data.get("group", []):
            stack = item.get("stack")
            if not stack:
                continue
            y = item["y"] + item.get("top", 62)
            for row in stack:
                ids = row if isinstance(row, list) else [row]
                height = max(self.boxes[i].h for i in ids)
                for i in ids:
                    self.boxes[i].y = y
                    self.boxes[i].h = height
                y += height + item.get("gap", 24)

    # Drawing -------------------------------------------------------------
    def add(self, svg: str) -> None:
        self.parts.append(svg)

    def text(self, x, y, content, size=12.3, weight=400, color=INK, mono=False, anchor="start", italic=False):
        family = MONO if mono else SANS
        style = ' font-style="italic"' if italic else ""
        self.add(
            f'<text x="{x:.1f}" y="{y:.1f}" font-family="{family}" font-size="{size}" font-weight="{weight}" '
            f'fill="{color}" text-anchor="{anchor}"{style}>{esc(content)}</text>'
        )

    def pill(self, x_right, y, label, fill, color="#ffffff", stroke=None) -> float:
        width = text_width(label, 9, True) + 14
        x = x_right - width
        line = f' stroke="{stroke}"' if stroke else ""
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="17" rx="8.5" fill="{fill}"{line}/>')
        self.text(x + width / 2, y + 12.2, label, 9, 700, color, mono=True, anchor="middle")
        return x - 6

    def header(self) -> None:
        c = self.data["canvas"]
        self.text(40, 58, c["title"], 30, 700)
        y = 92
        for line in wrap(c["subtitle"], 15, c.get("subtitle_width", 1500)):
            self.text(40, y, line, 15, 400, MUTED)
            y += 22
        x, y = 40, y + 20
        for kind in ("external", "job", "service", "store", "queue", "gateway"):
            style = KINDS[kind]
            self.add(f'<rect x="{x}" y="{y - 12}" width="26" height="16" rx="4" fill="{style["fill"]}" stroke="{style["stroke"]}" stroke-width="1.6"/>')
            self.text(x + 34, y + 1, style["label"], 12, 400, MUTED)
            x += 44 + text_width(style["label"], 12)
        self.add(f'<path d="{hexagon(x, y - 12, 30, 16, 6)}" fill="#fff" stroke="{KINDS["check"]["stroke"]}" stroke-width="1.6"/>')
        self.text(x + 38, y + 1, KINDS["check"]["label"], 12, 400, MUTED)
        x += 50 + text_width(KINDS["check"]["label"], 12)
        self.add(f'<rect x="{x}" y="{y - 12}" width="26" height="16" rx="4" fill="#fff" stroke="#52606d" stroke-width="1.6"/>')
        self.text(x + 34, y + 1, STATUS["running"], 12, 400, MUTED)
        x += 46 + text_width(STATUS["running"], 12)
        self.add(f'<rect x="{x}" y="{y - 12}" width="26" height="16" rx="4" fill="#fff" stroke="#9aa5b1" stroke-width="1.6" stroke-dasharray="5 4"/>')
        self.text(x + 34, y + 1, STATUS["planned"], 12, 400, MUTED)
        x += 46 + text_width(STATUS["planned"], 12)
        x = self.pill(x + text_width("MỘT PHẦN", 9, True) + 14, y - 13, "MỘT PHẦN", "#fdf0d5", "#8a5a00") + 6
        self.text(x + text_width("MỘT PHẦN", 9, True) + 22, y + 1, STATUS["partial"], 12, 400, MUTED)
        x += 40 + text_width("MỘT PHẦN", 9, True) + text_width(STATUS["partial"], 12)
        self.pill(x + text_width("Ý TƯỞNG MỚI", 9, True) + 14, y - 13, "Ý TƯỞNG MỚI", "#c81e4a")
        x += text_width("Ý TƯỞNG MỚI", 9, True) + 24
        self.text(x, y + 1, "khác repo tham chiếu", 12, 400, MUTED)

        about = c["about"]
        ax, ay, aw = c["about_x"], 24, c["width"] - c["about_x"] - 40
        lines = [line for bullet in about for line in wrap(bullet, 12.5, aw - 46)]
        ah = 48 + 18 * len(lines) + 6 * len(about)
        self.add(f'<rect x="{ax}" y="{ay}" width="{aw}" height="{ah}" rx="10" fill="#fbfbfd" stroke="#a99bd6" stroke-width="1.4" stroke-dasharray="6 4"/>')
        self.text(ax + 18, ay + 28, c["about_title"], 15, 700)
        ty = ay + 52
        for bullet in about:
            for index, line in enumerate(wrap(bullet, 12.5, aw - 46)):
                if index == 0:
                    self.add(f'<circle cx="{ax + 24}" cy="{ty - 4}" r="2.2" fill="{INK}"/>')
                self.text(ax + 34, ty, line, 12.5)
                ty += 18
            ty += 6

    def panel(self, item: dict) -> None:
        x, y, w, h = item["x"], item["y"], item["w"], item["h"]
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#f2f4f7" stroke="#d3d8de" stroke-width="1.2"/>')
        label = item["label"].upper()
        self.text(x + 18, y + 26, label, 11.5, 700, "#3e4c59", mono=True)
        if item.get("caption"):
            self.text(x + 30 + text_width(label, 11.5, True), y + 26, item["caption"], 11, 400, "#7b8794", mono=True)

    def group(self, item: dict) -> None:
        x, y, w, h = item["x"], item["y"], item["w"], item["h"]
        planned = item.get("status") == "planned"
        stroke = "#9aa5b1" if planned else "#6b7785"
        fill = "#fafbfc" if planned else "#ffffff"
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.3" stroke-dasharray="5 4"/>')
        self.text(x + 14, y + 22, item["label"].upper(), 11, 700, INK, mono=True)
        right = x + w - 10
        if item.get("novel"):
            right = self.pill(right, y + 9, item["novel"].upper(), "#c81e4a")
        if planned and item.get("phase"):
            self.pill(right, y + 9, item["phase"].upper(), "#eef1f4", "#52606d", "#c4cbd3")
        if item.get("caption"):
            for index, line in enumerate(wrap(item["caption"], 11.3, w - 28)):
                self.text(x + 14, y + 40 + index * 15, line, 11.3, 400, MUTED)

    def box(self, box: Box) -> None:
        style = KINDS[box.kind]
        planned = box.status == "planned"
        stroke = "#9aa5b1" if planned else style["stroke"]
        fill = "#fbfcfd" if planned and box.kind not in {"step", "check"} else style["fill"]
        dash = ' stroke-dasharray="6 4"' if planned else ""
        width = 1.5 if box.kind in {"step", "check"} else 1.7
        ink = "#52606d" if planned else INK
        if box.kind == "actor":
            cx, cy = box.x + box.w / 2, box.y
            self.add(f'<circle cx="{cx}" cy="{cy + 10}" r="8" fill="none" stroke="{ink}" stroke-width="1.8"/>')
            self.add(f'<path d="M{cx - 14} {cy + 38} q0 -18 14 -18 q14 0 14 18" fill="none" stroke="{ink}" stroke-width="1.8"/>')
            self.text(cx, cy + 58, box.title, 12.5, 600, ink, anchor="middle")
            return
        if box.kind == "check":
            self.add(f'<path d="{hexagon(box.x, box.y, box.w, box.h, 16 if not box.bullets else 9)}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"{dash}/>')
        else:
            self.add(f'<rect x="{box.x}" y="{box.y}" width="{box.w}" height="{box.h:.1f}" rx="{6 if box.kind == "step" else 8}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"{dash}/>')
        if box.kind in {"step", "check"} and not box.bullets:
            self.step_text(box, ink)
            return
        inner = box.w - 28
        right = box.x + box.w - 10
        if box.novel:
            right = self.pill(right, box.y + 10, box.novel.upper(), "#c81e4a")
        if planned and box.phase:
            self.pill(right, box.y + 10, box.phase.upper(), "#eef1f4", "#52606d", "#c4cbd3")
        elif box.status == "partial":
            self.pill(right, box.y + 10, "MỘT PHẦN", "#fdf0d5", "#8a5a00")
        y = box.y + 26
        for line in wrap(box.title, 15.5, inner - self.badge_width(box)):
            self.text(box.x + 14, y, line, 15.5, 700, ink)
            y += 20
        if box.tech:
            y -= 3
            for line in wrap(box.tech, 10.5, inner, True):
                self.text(box.x + 14, y, line, 10.5, 400, MUTED, mono=True)
                y += 15
            y += 3
        y += 9
        for bullet in box.bullets:
            for index, line in enumerate(wrap(bullet, 12.3, inner - 12)):
                if index == 0:
                    self.add(f'<circle cx="{box.x + 18}" cy="{y - 4}" r="2" fill="{ink}"/>')
                self.text(box.x + 26, y, line, 12.3, 400, ink)
                y += 16.5
        if box.code:
            y += 4
            for line in wrap(" · ".join(box.code), 10, inner, True):
                self.text(box.x + 14, y, line, 10, 400, "#3f7a5a" if not planned else "#7b8794", mono=True)
                y += 14

    def step_text(self, box: Box, ink: str) -> None:
        chip_width = text_width(box.chip, 10.5, True) + 14 if box.chip else 0
        inner = box.w - 28 - (chip_width + 8 if box.chip else 0)
        lines = wrap(box.title, 13, inner)
        total = 17 * len(lines) + (14 if box.tech else 0)
        y = box.y + (box.h - total) / 2 + 13
        cx = box.x + 14 + inner / 2
        for line in lines:
            self.text(cx, y, line, 13, 500, ink, anchor="middle")
            y += 17
        if box.tech:
            self.text(cx, y, box.tech, 10, 400, MUTED, mono=True, anchor="middle")
        if box.chip:
            cy = box.y + box.h / 2 - 9
            x = box.x + box.w - 10 - chip_width
            self.add(f'<rect x="{x:.1f}" y="{cy:.1f}" width="{chip_width:.1f}" height="18" rx="9" fill="#ffffff" stroke="#b7c0c9"/>')
            self.text(x + chip_width / 2, cy + 12.8, box.chip, 10.5, 400, "#3e4c59", mono=True, anchor="middle")

    def edge(self, item: dict) -> None:
        flow = self.flows[item["flow"]]
        source, _, source_port = item["from"].partition(".")
        target, _, target_port = item["to"].partition(".")
        sx, sy, sside = self.boxes[source].port(source_port or "r")
        tx, ty, tside = self.boxes[target].port(target_port or "l")
        points = route((sx, sy, sside), (tx, ty, tside), [tuple(p) for p in item.get("via", [])], item.get("mid"))
        color = flow["color"]
        planned = item.get("status") == "planned"
        dash = flow.get("dash", "")
        if planned and not dash:
            dash = "7 5"
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        opacity = 0.62 if planned else 1
        start = f' marker-start="url(#arrow-{flow["id"]})"' if item.get("both") else ""
        self.add(
            f'<path d="{rounded(points)}" fill="none" stroke="{color}" stroke-width="{flow.get("width", 2)}" '
            f'stroke-opacity="{opacity}"{dash_attr}{start} marker-end="url(#arrow-{flow["id"]})"/>'
        )
        if item.get("label"):
            self.label(points, item)

    def label(self, points, item) -> None:
        segment = item.get("lseg")
        if segment is None:
            lengths = [abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(points, points[1:])]
            segment = lengths.index(max(lengths))
        a, b = points[segment], points[segment + 1]
        t = item.get("lt", 0.5)
        x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        dx, dy = item.get("loff", [0, 0])
        x, y = x + dx, y + dy
        lines = item["label"].split("\n")
        width = max(text_width(line, 11.3) for line in lines) + 10
        height = 15 * len(lines) + 4
        self.add(f'<rect x="{x - width / 2:.1f}" y="{y - height / 2:.1f}" width="{width:.1f}" height="{height}" rx="3" fill="#f2f4f7" fill-opacity="0.94"/>')
        for index, line in enumerate(lines):
            self.text(x, y - height / 2 + 14 + index * 15, line, 11.3, 400, "#3e4c59", anchor="middle")

    def flows_panel(self) -> None:
        item = self.data["flows_panel"]
        x, y, w, h = item["x"], item["y"], item["w"], item["h"]
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#f2f4f7" stroke="#d3d8de" stroke-width="1.2"/>')
        self.text(x + 18, y + 26, "CÁC LUỒNG", 11.5, 700, "#3e4c59", mono=True)
        self.text(x + 112, y + 26, "màu mũi tên cho biết bước đó thuộc luồng nào; chữ trên mũi tên nói cái gì di chuyển", 11, 400, "#7b8794", mono=True)
        columns = item.get("columns", 3)
        col_width = (w - 40) / columns
        for index, flow in enumerate(self.data["flow"]):
            cx = x + 24 + (index % columns) * col_width
            cy = y + 58 + (index // columns) * 30
            dash = f' stroke-dasharray="{flow["dash"]}"' if flow.get("dash") else ""
            self.add(f'<path d="M{cx} {cy} h40" stroke="{flow["color"]}" stroke-width="2.4"{dash} marker-end="url(#arrow-{flow["id"]})"/>')
            self.text(cx + 54, cy + 4.5, flow["label"], 13, 600, INK)
            self.text(cx + 66 + text_width(flow["label"], 13) + 10, cy + 4.5, flow.get("caption", ""), 11.5, 400, MUTED)

    def render(self) -> str:
        self.layout()
        c = self.data["canvas"]
        defs = []
        for flow in self.data["flow"]:
            defs.append(
                f'<marker id="arrow-{flow["id"]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                f'<path d="M0 0 L10 5 L0 10 z" fill="{flow["color"]}"/></marker>'
            )
        self.add(f'<rect width="{c["width"]}" height="{c["height"]}" fill="#ffffff"/>')
        self.header()
        for item in self.data.get("panel", []):
            self.panel(item)
        for item in self.data.get("group", []):
            self.group(item)
        for box in self.boxes.values():
            self.box(box)
        for item in self.data.get("edge", []):
            self.edge(item)
        if "flows_panel" in self.data:
            self.flows_panel()
        body = "\n".join(self.parts)
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{c["width"]}" height="{c["height"]}" '
            f'viewBox="0 0 {c["width"]} {c["height"]}" role="img" aria-label="{esc(c["title"])}">\n'
            f'<title>{esc(c["title"])}</title>\n<defs>{"".join(defs)}</defs>\n{body}\n</svg>\n'
        )


def hexagon(x, y, w, h, cut) -> str:
    cut = min(cut, w / 4)
    return f"M{x + cut:.1f} {y:.1f} H{x + w - cut:.1f} L{x + w:.1f} {y + h / 2:.1f} L{x + w - cut:.1f} {y + h:.1f} H{x + cut:.1f} L{x:.1f} {y + h / 2:.1f} Z"


def route(start, end, via, mid=None) -> list[tuple[float, float]]:
    sx, sy, sside = start
    tx, ty, tside = end
    horizontal = {"l", "r"}
    if not via:
        if sside in horizontal and tside in horizontal:
            if abs(sy - ty) < 0.5:
                return [(sx, sy), (tx, ty)]
            mx = mid if mid is not None else (sx + tx) / 2
            return [(sx, sy), (mx, sy), (mx, ty), (tx, ty)]
        if sside not in horizontal and tside not in horizontal:
            if abs(sx - tx) < 0.5:
                return [(sx, sy), (tx, ty)]
            my = mid if mid is not None else (sy + ty) / 2
            return [(sx, sy), (sx, my), (tx, my), (tx, ty)]
        if sside in horizontal:
            return [(sx, sy), (tx, sy), (tx, ty)]
        return [(sx, sy), (sx, ty), (tx, ty)]
    points = [(sx, sy)]
    previous_horizontal = sside in horizontal
    targets = list(via) + [(tx, ty)]
    for index, (px, py) in enumerate(targets):
        cx, cy = points[-1]
        last = index == len(targets) - 1
        if abs(cx - px) > 0.5 and abs(cy - py) > 0.5:
            if last:
                horizontal_first = tside not in horizontal
            else:
                horizontal_first = previous_horizontal
            points.append((px, cy) if horizontal_first else (cx, py))
        points.append((px, py))
        a, b = points[-2], points[-1]
        previous_horizontal = abs(a[1] - b[1]) < 0.5
    return points


def rounded(points, radius=9) -> str:
    path = f"M{points[0][0]:.1f} {points[0][1]:.1f}"
    for index in range(1, len(points) - 1):
        (ax, ay), (bx, by), (cx, cy) = points[index - 1], points[index], points[index + 1]
        first = math.hypot(bx - ax, by - ay)
        second = math.hypot(cx - bx, cy - by)
        r = min(radius, first / 2, second / 2)
        if r < 1:
            path += f" L{bx:.1f} {by:.1f}"
            continue
        p1 = (bx - (bx - ax) / first * r, by - (by - ay) / first * r)
        p2 = (bx + (cx - bx) / second * r, by + (cy - by) / second * r)
        path += f" L{p1[0]:.1f} {p1[1]:.1f} Q{bx:.1f} {by:.1f} {p2[0]:.1f} {p2[1]:.1f}"
    path += f" L{points[-1][0]:.1f} {points[-1][1]:.1f}"
    return path


def load(source: Path = SOURCE) -> dict:
    with source.open("rb") as handle:
        return tomllib.load(handle)


def render_svg(source: Path = SOURCE) -> str:
    return Canvas(load(source)).render()


def write_png(svg_path: Path, png_path: Path, channel: str) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=channel, headless=True)
        page = browser.new_page(device_scale_factor=1.6)
        page.goto(svg_path.resolve().as_uri())
        page.locator("svg").first.screenshot(path=str(png_path))
        browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--png", action="store_true", help="also write a PNG with Playwright")
    parser.add_argument("--channel", default="msedge")
    args = parser.parse_args()
    data = load()
    name = data["canvas"]["name"]
    OUT.mkdir(exist_ok=True)
    svg_path = OUT / f"{name}.svg"
    svg_path.write_text(Canvas(data).render(), encoding="utf-8", newline="\n")
    print("wrote", svg_path)
    if args.png:
        png_path = OUT / f"{name}.png"
        write_png(svg_path, png_path, args.channel)
        print("wrote", png_path)


if __name__ == "__main__":
    main()
