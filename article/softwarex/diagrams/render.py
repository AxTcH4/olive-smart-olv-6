"""SVG -> PDF (vector) with headless Edge, page size = SVG size."""
import re, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
HERE = Path(__file__).parent
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=EDGE, headless=True)
    pg = b.new_page()
    for name in sys.argv[1:]:
        svg = (HERE / f"{name}.svg").read_text(encoding="utf-8")
        w, h = re.search(r'width="(\d+)" height="(\d+)"', svg).groups()
        pg.set_content(f'<html><head><style>@page{{size:{w}px {h}px;margin:0}}html,body{{margin:0}}</style></head><body>{svg}</body></html>')
        pg.pdf(path=str(HERE.parent / "figures" / f"{name}.pdf"), width=f"{w}px", height=f"{h}px", print_background=True)
        pg.set_viewport_size({"width": int(w), "height": int(h)})
        pg.screenshot(path=str(HERE / f"{name}_preview.png"))
        print(name, w, h)
    b.close()
