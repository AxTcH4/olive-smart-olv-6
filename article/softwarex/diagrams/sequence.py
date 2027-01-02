"""Sequence of one OliveSmart analysis, as SVG (English).

Etapes reprises du code (AnalysisJobController, RabbitAnalysisLauncher, AnalysisRequestedListener,
AnalysisOrchestrator, RiskEventPublisher). Durees : trace Jaeger reelle du 26/12/2026.
Run:  python sequence_fr.py  ->  sequence_fr.svg
"""
import re
from pathlib import Path

HERE = Path(__file__).parent
FONT = "Helvetica, Arial, sans-serif"
W = 1500

SYNC, ASYNC, CLIENT = "#2c5d8f", "#4f6b25", "#3a3f44"
GREY = "#5f6b76"
BRAND = {"nextdotjs": "#000000", "spring": "#6DB33F", "springboot": "#6DB33F", "fastapi": "#009688",
         "rabbitmq": "#FF6600"}

out = []


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def logo(name, x, y, size):
    d = re.search(r'<path d="([^"]+)"', (HERE / "logos" / f"{name}.svg").read_text(encoding="utf-8")).group(1)
    out.append(f'<g transform="translate({x},{y}) scale({size/24})"><path d="{d}" fill="{BRAND[name]}"/></g>')


def text(x, y, t, size=13, weight="normal", anchor="middle", color="#111"):
    out.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
               f'text-anchor="{anchor}" fill="{color}">{esc(t)}</text>')


P = [  # (key, label, logo)
    ("nav", "Web client", "nextdotjs"),
    ("gw", "API Gateway", "spring"),
    ("ca", "Change Analysis", "springboot"),
    ("us", "User Service", "springboot"),
    ("pw", "Python workers", "fastapi"),
    ("tt", "Tree Tracking", "springboot"),
    ("dr", "Decline Risk", "springboot"),
    ("mq", "RabbitMQ", "rabbitmq"),
]
X = {k: 95 + i * 187 for i, (k, _, _) in enumerate(P)}
TOP, BOTTOM = 72, 0  # BOTTOM set at the end


def arrow(x1, x2, y, color, dashed=False, env=False):
    da = ' stroke-dasharray="6 4"' if dashed else ""
    d = 1 if x2 > x1 else -1
    out.append(f'<line x1="{x1}" y1="{y}" x2="{x2 - 9*d}" y2="{y}" stroke="{color}" stroke-width="1.8"{da}/>')
    out.append(f'<polygon points="{x2},{y} {x2-10*d},{y-5} {x2-10*d},{y+5}" fill="{color}"/>')
    if env:
        ex = x2 - 42 * d
        out.append(f'<rect x="{ex-11}" y="{y-8}" width="22" height="16" rx="2" fill="#fff" stroke="{color}" stroke-width="1.4"/>'
                   f'<path d="M{ex-11},{y-8} L{ex},{y+1} L{ex+11},{y-8}" fill="none" stroke="{color}" stroke-width="1.4"/>')


def badge(x, y, n, color):
    out.append(f'<circle cx="{x}" cy="{y}" r="11" fill="{color}"/>')
    text(x, y + 4.5, str(n), 12, "bold", color="#fff")


def msg(n, a, b, y, label, sub=None, color=SYNC, dashed=False, env=False, hop=None, size=13):
    """hop: (label) for a second segment through the gateway to Change Analysis."""
    x1, x2 = X[a], X[b]
    arrow(x1, x2, y, color, dashed, env)
    text((x1 + x2) / 2 + (6 if x2 > x1 else -6), y - 8, label, size)
    if sub:
        text((x1 + x2) / 2, y + 17, sub, 11, color=GREY)
    if hop:
        arrow(X["gw"], X["ca"], y, color)
        text((X["gw"] + X["ca"]) / 2, y - 8, hop, 13)
    badge(x1, y, n, color)


def note(col, y, title, sub, color):
    w, h = 186, 40
    x = X[col] - w / 2
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="#fff" stroke="{color}" stroke-width="1.3"/>')
    text(X[col], y + 16, title, 12, "bold")
    text(X[col], y + 32, sub, 11, color=GREY)


def zone(y1, y2, fill, stroke, label, color):
    out.append(f'<rect x="20" y="{y1}" width="{W-40}" height="{y2-y1}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="1"/>')
    text(W - 34, y1 + 20, label, 13, "bold", "end", color)


# ---- zones (drawn first, under everything) ----
SY1, SY2 = 90, 392
AY1, AY2 = 410, 900
zone(SY1, SY2, "#eaf1f8", "#bccfe3", "Immediate answer (HTTP)", SYNC)
zone(AY1, AY2, "#f1f4e6", "#cfd9b0", "Background processing (RabbitMQ)", ASYNC)
BOTTOM = AY2 + 12

# ---- headers and lifelines ----
for k, label, lg in P:
    x = X[k]
    out.append(f'<line x1="{x}" y1="{TOP}" x2="{x}" y2="{BOTTOM}" stroke="#c3c9cf" stroke-width="1.2" stroke-dasharray="5 4"/>')
for k, label, lg in P:
    x = X[k]
    out.append(f'<rect x="{x-78}" y="18" width="156" height="42" rx="6" fill="#fff" stroke="#c3c9cf" stroke-width="1.2"/>')
    logo(lg, x - 68, 28, 22)
    text(x + 12, 44, label, 13, "bold")

# ---- synchronous part ----
msg(1, "nav", "gw", 135, "POST /api/tree-changes/jobs", "user JWT", CLIENT, hop="token checked, routed", size=11.5)
msg(2, "ca", "us", 185, "parcel geometry", "caller JWT relayed")
note("ca", 215, "Save job", "status PENDING", SYNC)
msg(3, "ca", "mq", 290, "publish AnalysisRequested", "carries the geometry; broker down: HTTP 503", SYNC, env=True)
msg(4, "ca", "nav", 350, "202 Accepted: jobId, Location", None, CLIENT, dashed=True)

# ---- asynchronous part ----
msg(5, "mq", "ca", 455, "deliver AnalysisRequested", "durable queue; unreadable message: dead-letter queue", ASYNC, dashed=True, env=True)
msg(6, "ca", "pw", 515, "POST /processing/jobs", "crown detection per acquisition", ASYNC)
msg(7, "ca", "tt", 570, "observations per date", "stable tree identities (service JWT)", ASYNC)
msg(8, "ca", "pw", 625, "POST /change-detection/jobs", "Siamese change score per tree", ASYNC)
msg(9, "ca", "dr", 680, "evaluate risk", "rule engine, inspection candidates", ASYNC)
msg(10, "dr", "mq", 735, "RiskAssessmentCompleted", "evaluated trees, candidates", ASYNC, dashed=True, size=12)
note("ca", 765, "Job COMPLETED", "Prometheus metrics, trace", ASYNC)
msg(11, "nav", "gw", 862, "GET /api/tree-changes/jobs/{id}", "status, then indicators", CLIENT, hop="route", size=11.5)

H = BOTTOM + 8
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
       f'<rect width="{W}" height="{H}" fill="#fff"/>' + "".join(out) + "</svg>")
(HERE / "sequence.svg").write_text(svg, encoding="utf-8")
print("sequence.svg", W, H)
