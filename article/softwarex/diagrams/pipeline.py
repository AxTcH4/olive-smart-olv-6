"""Jenkins pipeline of OliveSmart (jenkins/ci.groovy), drawn from the pipeline source, with the
results of the local run of 2 January 2027 (build of branch integration, 9/9 jobs, 7 min 38 s)."""
from pathlib import Path
HERE = Path(__file__).parent
FONT = "Helvetica, Arial, sans-serif"
W, H = 1500, 640
out = []
def esc(t): return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
def text(x, y, t, size=13, weight="normal", anchor="start", color="#111"):
    out.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" fill="{color}">{esc(t)}</text>')
def box(x, y, w, h, fill, stroke, r=6, sw=1.3):
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
def arrow(x1, y1, x2, y2, color="#444"):
    out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2-8}" y2="{y2}" stroke="{color}" stroke-width="1.5"/>'
               f'<polygon points="{x2},{y2} {x2-9},{y2-4.5} {x2-9},{y2+4.5}" fill="{color}"/>')
def check(x, y):
    out.append(f'<circle cx="{x}" cy="{y}" r="9" fill="#2e7d32"/><path d="M{x-4.5},{y} L{x-1},{y+3.8} L{x+5},{y-4}" stroke="#fff" stroke-width="2" fill="none"/>')

out.append(f'<rect width="{W}" height="{H}" fill="#fff"/>')
# trigger
box(20, 250, 190, 140, "#f5f5f5", "#666")
text(115, 278, "Trigger", 14, "bold", "middle")
for i, l in enumerate(["push or pull request", "to main / integration", "(other branches:", "stage skipped)", "abort previous build"]):
    text(115, 300 + i * 16, l, 11, anchor="middle")
# checkout
box(245, 265, 170, 110, "#dae8fc", "#6c8ebf")
text(330, 292, "Checkout", 14, "bold", "middle")
for i, l in enumerate(["checkout scm", "load actions.groovy", "load backend-ci.groovy"]):
    text(330, 314 + i * 16, l, 11, anchor="middle")
arrow(210, 320, 243, 320)

jobs = [
    ("frontend", "node:22", "npm ci · lint · typecheck · test · build:mock", "42 tests (Vitest)", False),
    ("python-worker", "python:3.12", "pip install · pytest", "116 passed, 1 skipped", False),
    ("backend / eureka-server", "maven · JDK 25", "mvnw verify", "1 test", False),
    ("backend / gateway", "maven · JDK 25", "install api-contract · mvnw verify", "19 tests", False),
    ("backend / user-service", "maven · JDK 25", "install api-contract · mvnw verify", "1 test", True),
    ("backend / tree-tracking", "maven · JDK 25", "install api-contract · mvnw verify", "12 tests", True),
    ("backend / field-inspection", "maven · JDK 17", "api-contract (release 17) · mvnw verify", "122 tests", True),
    ("backend / change-analysis", "maven · JDK 25", "install api-contract · mvnw verify", "25 tests", False),
    ("backend / decline-risk", "maven · JDK 25", "install api-contract · mvnw verify", "23 tests", False),
]
X0, Y0, BW, BH, GAP = 470, 30, 760, 56, 8
text(X0, Y0 - 10, "parallel — one Docker container per job (docker.image().inside), named cache volume per job", 12, "bold", color="#333")
for i, (name, img, steps, res, mysql) in enumerate(jobs):
    y = Y0 + i * (BH + GAP)
    box(X0, y, BW, BH, "#d5e8d4", "#82b366")
    text(X0 + 14, y + 23, name, 13, "bold")
    text(X0 + 14, y + 43, img, 11, color="#444")
    text(X0 + 230, y + 23, steps, 11.5)
    if mysql:
        box(X0 + 230, y + 31, 205, 18, "#fff2cc", "#d6b656", r=3, sw=1)
        text(X0 + 238, y + 44, "MySQL 8.4 sidecar, health-checked", 10.5)
    text(X0 + BW - 40, y + 33, res, 12, "bold", "end", "#1b5e20")
    check(X0 + BW - 20, y + 28)
    out.append(f'<path d="M415,320 C440,320 440,{y+BH/2} {X0-8},{y+BH/2}" fill="none" stroke="#444" stroke-width="1.3"/>'
               f'<polygon points="{X0},{y+BH/2} {X0-9},{y+BH/2-4.5} {X0-9},{y+BH/2+4.5}" fill="#444"/>')
    out.append(f'<path d="M{X0+BW},{y+BH/2} C{X0+BW+25},{y+BH/2} {X0+BW+25},320 {1272},320" fill="none" stroke="#444" stroke-width="1.3"/>')
box(1272, 255, 210, 130, "#e8f5e9", "#2e7d32", sw=1.8)
text(1377, 285, "SUCCESS", 16, "bold", "middle", "#1b5e20")
for i, l in enumerate(["9 / 9 jobs green", "7 min 38 s (first run,", "dependency caches empty)", "203 Java · 116 Python", "· 42 web tests"]):
    text(1377, 308 + i * 16, l, 11.5, anchor="middle")
svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">' + "".join(out) + "</svg>"
(HERE / "pipeline.svg").write_text(svg, encoding="utf-8")
print("pipeline.svg")
