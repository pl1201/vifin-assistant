"""Render docs/diagrams/*.mmd to docs/images/<name>.svg and .png.

Needs Playwright with a local Chromium-family browser (Edge is used by default) and network access to load
Mermaid from jsDelivr. It is a documentation helper, not a project dependency:

    pip install playwright
    python docs/diagrams/render.py
"""

import html
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

MERMAID = "https://cdn.jsdelivr.net/npm/mermaid@11.12.0/dist/mermaid.min.js"
HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "images"
PAGE = """<!doctype html><html><head><meta charset="utf-8">
<style>body{{margin:0;padding:24px;background:#fff;font-family:'Segoe UI',system-ui,sans-serif}}</style>
<script src="{mermaid}"></script></head><body><pre class="mermaid">{source}</pre>
<script>mermaid.initialize({{startOnLoad:true, theme:'base', fontFamily:'Segoe UI, system-ui, sans-serif',
themeVariables:{{primaryColor:'#e6f2ec',primaryBorderColor:'#438873',primaryTextColor:'#173b32',
lineColor:'#5b7069',critBkgColor:'#f6dfb0',critBorderColor:'#b7791f',activeTaskBkgColor:'#cfe7dc',activeTaskBorderColor:'#17634f',doneTaskBkgColor:'#e4e9e7',doneTaskBorderColor:'#9aa9a4',secondaryColor:'#fff6e8',tertiaryColor:'#f2f8f5',fontSize:'15px'}},
gantt:{{barHeight:26,fontSize:13,sectionFontSize:13,leftPadding:200}}}});</script></body></html>"""


def main(channel: str = "msedge") -> None:
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=channel, headless=True)
        page = browser.new_page(viewport={"width": 1500, "height": 900}, device_scale_factor=2)
        for source in sorted(HERE.glob("*.mmd")):
            page.set_content(PAGE.format(mermaid=MERMAID, source=html.escape(source.read_text(encoding="utf-8"))))
            page.wait_for_selector(".mermaid svg", timeout=30000)
            svg = page.locator(".mermaid svg").first
            (OUT / f"{source.stem}.svg").write_text(svg.evaluate("e => e.outerHTML"), encoding="utf-8")
            svg.screenshot(path=str(OUT / f"{source.stem}.png"))
            print("rendered", source.stem)
        browser.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
