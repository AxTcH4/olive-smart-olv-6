"""OliveSmart architecture diagram (draw.io look), written as SVG.

Run:  python architecture.py   ->  architecture.svg
Then  render.ps1 turns it into architecture.pdf (vector) with headless Chrome.
Logos: Simple Icons (CC0), files in logos/.
"""
import re
import sys
from pathlib import Path

LANG = sys.argv[1] if len(sys.argv) > 1 else "en"
TR = {
    "Agronomist / inspector": "Agronome / inspecteur", "Web application": "Application web",
    "Leaflet maps": "cartes Leaflet", "Edge": "Entrée", "JWT check · CORS · routing": "contrôle JWT · CORS · routage",
    "service registry": "annuaire des services", "lookup": "recherche",
    "Spring Boot 4 microservices  (Java 17)": "Microservices Spring Boot 4  (Java 17)",
    "accounts, login (JWT), parcels": "comptes, connexion (JWT), parcelles",
    "stable tree identity, snapshots": "identité stable des arbres, historique",
    "missions, field observations": "missions, observations de terrain",
    "risk score, inspection candidates": "score de risque, arbres à inspecter",
    "orchestrates an analysis job": "orchestre une analyse", "register": "inscription",
    "Messaging": "Messagerie", "Python workers  (FastAPI :8000)": "Workers Python  (FastAPI :8000)",
    "Image processing": "Traitement d'image", "crown detection": "détection des couronnes",
    "OpenCV fallback": "OpenCV en secours", "Change detection": "Changements",
    "Siamese network": "réseau siamois", "(ONNX), per tree": "(ONNX), par arbre", "between two dates": "entre deux dates",
    "Image sources": "Sources d'images", "STAC search": "recherche STAC", "Uploaded drone": "Images de drone",
    "images": "déposées", "imagery search": "recherche d'images", "Observability": "Observabilité",
    "OTLP traces": "traces OTLP", "(Jaeger as": "(Jaeger comme", "collector)": "collecteur)",
    "metrics · traces (instrumented services, workers)": "métriques · traces (services et workers)",
    "Legend": "Légende", "REST call": "appel REST", "OpenFeign, service JWT": "OpenFeign, jeton de service",
    "discovery / telemetry": "découverte / télémétrie", "AMQP event": "événement AMQP",
    "One MySQL schema per": "Un schéma MySQL par", "service; no foreign key": "service, sans clé",
    "across services.": "étrangère entre services.", "RabbitMQ event bus": "Bus d'événements RabbitMQ",
    "exchange olivesmart.events": "échange olivesmart.events",
} if LANG == "fr" else {}

HERE = Path(__file__).parent
W, H = 1500, 880
FONT = "Helvetica, Arial, sans-serif"

BRAND = {
    "springboot": "#6DB33F", "spring": "#6DB33F", "mysql": "#4479A1", "rabbitmq": "#FF6600",
    "python": "#3776AB", "fastapi": "#009688", "nextdotjs": "#000000", "react": "#149ECA",
    "onnx": "#005CED", "opencv": "#5C3EE8", "prometheus": "#E6522C", "opentelemetry": "#425CC7",
    "jaeger": "#60C6D8", "leaflet": "#199900", "jsonwebtokens": "#000000", "swagger": "#85EA2D",
    "typescript": "#3178C6", "docker": "#2496ED",
}

# draw.io default palette
BLUE = ("#dae8fc", "#6c8ebf")
GREEN = ("#d5e8d4", "#82b366")
RED = ("#f8cecc", "#b85450")
PURPLE = ("#e1d5e7", "#9673a6")
YELLOW = ("#fff2cc", "#d6b656")
ORANGE = ("#ffe6cc", "#d79b00")
GREY = ("#f5f5f5", "#666666")

out = []
hsegs = []  # horizontal connector segments, for line jumps: (y, x1, x2)
vsegs = []  # vertical connector segments: (x, y1, y2)


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def logo(name, x, y, size=22):
    svg = (HERE / "logos" / f"{name}.svg").read_text(encoding="utf-8")
    d = re.search(r'<path d="([^"]+)"', svg).group(1)
    s = size / 24
    out.append(f'<g transform="translate({x},{y}) scale({s})"><path d="{d}" fill="{BRAND[name]}"/></g>')


def text(x, y, t, size=13, weight="normal", anchor="start", color="#000", italic=False):
    t = TR.get(t, t)
    st = ' font-style="italic"' if italic else ""
    out.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
               f'text-anchor="{anchor}" fill="{color}"{st}>{esc(t)}</text>')


def box(x, y, w, h, colors, r=8, dashed=False, sw=1.3):
    fill, stroke = colors
    da = ' stroke-dasharray="6 4"' if dashed else ""
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" '
               f'stroke-width="{sw}"{da}/>')


def group(x, y, w, h, title):
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" stroke="#333" '
               f'stroke-width="1.2" stroke-dasharray="7 5"/>')
    text(x + 10, y + 20, title, 14, "bold")


def cylinder(x, y, w, h, colors, label, sub, icon="mysql"):
    fill, stroke = colors
    ry = 7
    out.append(f'<path d="M{x},{y+ry} A{w/2},{ry} 0 0 1 {x+w},{y+ry} L{x+w},{y+h-ry} '
               f'A{w/2},{ry} 0 0 1 {x},{y+h-ry} Z" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>')
    out.append(f'<path d="M{x},{y+ry} A{w/2},{ry} 0 0 0 {x+w},{y+ry}" fill="none" stroke="{stroke}" stroke-width="1.3"/>')
    logo(icon, x + w / 2 - 14, y + 14, 28)
    text(x + w / 2, y + h - 12, sub, 11, anchor="middle")


def arrow_head(x, y, direction, color="#000"):
    s = 8
    pts = {
        "right": f"{x},{y} {x-s},{y-s/2} {x-s},{y+s/2}",
        "left": f"{x},{y} {x+s},{y-s/2} {x+s},{y+s/2}",
        "down": f"{x},{y} {x-s/2},{y-s} {x+s/2},{y-s}",
        "up": f"{x},{y} {x-s/2},{y+s} {x+s/2},{y+s}",
    }[direction]
    out.append(f'<polygon points="{pts}" fill="{color}"/>')


def line(points, color="#000", dashed=False, width=1.4, head_end=True, head_start=False, record=True):
    """Orthogonal polyline. Records segments so that later horizontal lines jump over earlier vertical ones."""
    da = ' stroke-dasharray="6 4"' if dashed else ""
    d = f"M{points[0][0]},{points[0][1]}"
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        if y1 == y2:  # horizontal: add jumps over recorded vertical segments
            xs = sorted((vx for vx, a, b in vsegs if min(a, b) + 1 < y1 < max(a, b) - 1
                         and min(x1, x2) + 8 < vx < max(x1, x2) - 8), reverse=x2 < x1)
            sgn = 1 if x2 > x1 else -1
            for vx in xs:
                d += f" L{vx - 5*sgn},{y1} A5,5 0 0 {1 if sgn > 0 else 0} {vx + 5*sgn},{y1}"
            d += f" L{x2},{y2}"
            if record:
                hsegs.append((y1, x1, x2))
        else:
            d += f" L{x2},{y2}"
            if record:
                vsegs.append((x1, y1, y2))
    out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}"{da}/>')

    def direction(a, b):
        (xa, ya), (xb, yb) = a, b
        if ya == yb:
            return "right" if xb > xa else "left"
        return "down" if yb > ya else "up"

    if head_end:
        arrow_head(*points[-1], direction(points[-2], points[-1]), color)
    if head_start:
        arrow_head(*points[0], direction(points[1], points[0]), color)


def envelope(x, y):
    out.append(f'<rect x="{x-9}" y="{y-6}" width="18" height="12" fill="#fff" stroke="#333" stroke-width="1"/>'
               f'<path d="M{x-9},{y-6} L{x},{y+1} L{x+9},{y-6}" fill="none" stroke="#333" stroke-width="1"/>')


def person(x, y):
    out.append(f'<circle cx="{x}" cy="{y}" r="11" fill="#fff" stroke="#333" stroke-width="1.5"/>'
               f'<path d="M{x-20},{y+42} Q{x-20},{y+16} {x},{y+16} Q{x+20},{y+16} {x+20},{y+42} Z" '
               f'fill="#fff" stroke="#333" stroke-width="1.5"/>')


# ----------------------------------------------------------------------------------------------
out.append(f'<rect width="{W}" height="{H}" fill="#fff"/>')

# Client
group(20, 50, 230, 560, "Client")
person(135, 120)
text(135, 190, "Agronomist / inspector", 12, anchor="middle")
box(40, 250, 190, 140, GREEN)
text(135, 278, "Web application", 14, "bold", "middle")
text(135, 298, "Next.js 16 · React · TypeScript", 11, anchor="middle")
text(135, 314, "Leaflet maps", 11, anchor="middle")
for i, n in enumerate(["nextdotjs", "react", "typescript", "leaflet"]):
    logo(n, 70 + i * 36, 340, 24)
line([(135, 205), (135, 248)])

# Edge
group(280, 50, 250, 560, "Edge")
box(300, 255, 210, 130, RED)
text(405, 282, "API Gateway  :8080", 14, "bold", "middle")
text(405, 302, "Spring Cloud Gateway", 11, anchor="middle")
text(405, 318, "JWT check · CORS · routing", 11, anchor="middle")
logo("spring", 360, 338, 26)
logo("jsonwebtokens", 424, 338, 26)
box(300, 455, 210, 95, PURPLE)
text(405, 482, "Eureka  :8761", 14, "bold", "middle")
text(405, 502, "service registry", 11, anchor="middle")
logo("spring", 392, 514, 24)
line([(230, 320), (298, 320)])
text(265, 312, "JWT", 10, anchor="middle")
line([(405, 387), (405, 453)], dashed=True, head_start=True)
text(412, 425, "lookup", 10)

# Microservices
group(560, 50, 590, 560, "Spring Boot 4 microservices  (Java 17)")
ROW_X, ROW_W, ROW_H = 690, 440, 86
rows = [
    ("User Service", 8081, "accounts, login (JWT), parcels", "user_db"),
    ("Tree Tracking", 8086, "stable tree identity, snapshots", "tree_tracking_db"),
    ("Field Inspection", 8085, "missions, field observations", "field_inspection_db"),
    ("Decline Risk", 8084, "risk score, inspection candidates", "decline_risk_db"),
    ("Change Analysis", 8082, "orchestrates an analysis job", "change_analysis_db"),
]
row_y = [78 + i * (ROW_H + 18) for i in range(len(rows))]
for (name, port, role, db), y in zip(rows, row_y):
    box(ROW_X, y, ROW_W, ROW_H, BLUE)
    logo("springboot", ROW_X + 12, y + 14, 26)
    text(ROW_X + 48, y + 33, f"{name}  :{port}", 14, "bold")
    text(ROW_X + 48, y + 53, role, 11)
    text(ROW_X + 48, y + 70, "REST · OpenFeign · Swagger", 10, color="#444")
    cylinder(ROW_X + 305, y + 8, 125, ROW_H - 16, ("#ffffff", "#4479A1"), "MySQL", db)
    line([(ROW_X + 268, y + ROW_H / 2), (ROW_X + 303, y + ROW_H / 2)], record=False)

# gateway -> microservices group
line([(510, 300), (558, 300)])
text(534, 290, "/api/**", 10, anchor="middle")

# synchronous calls between services (OpenFeign, service JWT), lanes on the left of the rows
idx = {r[0]: i for i, r in enumerate(rows)}
calls = [  # caller -> callee, ordered from widest span (outer lane) to narrowest
    ("Change Analysis", "User Service"),
    ("Change Analysis", "Tree Tracking"),
    ("Decline Risk", "Tree Tracking"),
    ("Field Inspection", "Tree Tracking"),
    ("Change Analysis", "Decline Risk"),
    ("Field Inspection", "Decline Risk"),
]
slots = {i: [] for i in range(len(rows))}
for k, (a, b) in enumerate(calls):
    slots[idx[a]].append(k)
    slots[idx[b]].append(k)


def attach_y(row, k):
    ks = slots[row]
    n = len(ks)
    return row_y[row] + ROW_H * (ks.index(k) + 1) / (n + 1)


for k, (a, b) in enumerate(calls):
    lx = 584 + k * 16
    ya, yb = attach_y(idx[a], k), attach_y(idx[b], k)
    line([(ROW_X, ya), (lx, ya), (lx, yb), (ROW_X - 2, yb)], color="#555", width=1.2)

# register with Eureka
line([(560, 520), (512, 520)], dashed=True)
text(528, 536, "register", 10, anchor="middle")

# Messaging
group(1170, 50, 160, 560, "Messaging")
bx, bw = 1255, 60
by, bh = 110, 470
out.append(f'<path d="M{bx},{by+8} A{bw/2},8 0 0 1 {bx+bw},{by+8} L{bx+bw},{by+bh-8} '
           f'A{bw/2},8 0 0 1 {bx},{by+bh-8} Z" fill="#ffe6cc" stroke="#d79b00" stroke-width="1.3"/>'
           f'<path d="M{bx},{by+8} A{bw/2},8 0 0 0 {bx+bw},{by+8}" fill="none" stroke="#d79b00" stroke-width="1.3"/>')
logo("rabbitmq", bx + 16, by + 22, 28)
out.append(f'<text transform="translate({bx+bw/2+5},{by+bh/2+40}) rotate(-90)" font-family="{FONT}" '
           f'font-size="14" font-weight="bold" text-anchor="middle">{esc(TR.get("RabbitMQ event bus", "RabbitMQ event bus"))}</text>')
out.append(f'<text transform="translate({bx+bw/2+20},{by+bh/2+40}) rotate(-90)" font-family="{FONT}" '
           f'font-size="11" text-anchor="middle">{esc(TR.get('exchange olivesmart.events', 'exchange olivesmart.events'))}</text>')

ca, dr = idx["Change Analysis"], idx["Decline Risk"]
y_ca, y_dr = row_y[ca] + ROW_H / 2, row_y[dr] + ROW_H / 2
line([(ROW_X + ROW_W, y_ca), (bx - 2, y_ca)], head_start=True)
envelope(1192, y_ca)
text(1192, y_ca - 24, "Analysis", 10, anchor="middle")
text(1192, y_ca - 12, "Requested", 10, anchor="middle")
line([(ROW_X + ROW_W, y_dr), (bx - 2, y_dr)])
envelope(1192, y_dr)
text(1192, y_dr - 24, "RiskAssessment", 10, anchor="middle")
text(1192, y_dr - 12, "Completed", 10, anchor="middle")

# Python workers
group(560, 650, 400, 210, "Python workers  (FastAPI :8000)")
WB = [(572, "Crown detection", ["YOLO11n drone", "and satellite,", "OpenCV fallback"], ["onnx", "opencv"]),
      (698, "Change detection", ["Siamese CNN", "per tree,", "two dates"], ["onnx", "python"]),
      (824, "Live detection", ["satellite parcel,", "drone photos/video,", "two-date compare"], ["fastapi", "python"])]
for x0, title, lines_, logos_ in WB:
    box(x0, 685, 124, 150, YELLOW)
    text(x0 + 62, 708, title, 12, "bold", "middle")
    for j, l in enumerate(lines_):
        text(x0 + 62, 728 + j * 15, l, 10.5, anchor="middle")
    for i, n in enumerate(logos_):
        logo(n, x0 + 30 + i * 40, 786, 24)
line([(700, row_y[ca] + ROW_H), (700, 648)])
text(706, 632, "HTTP", 10)
# gateway -> live detection (streamed NDJSON), routed outside the Java services
line([(510, 372), (545, 372), (545, 760), (558, 760)])
text(540, 700, "/api/live/**", 10, anchor="end")

# Image sources
group(980, 650, 170, 210, "Image sources")
box(990, 680, 150, 56, GREY)
text(1065, 700, "Esri World Imagery", 11, "bold", "middle")
text(1065, 714, "and Wayback archive", 11, "bold", "middle")
text(1065, 728, "tiles ~0.5 m, attribution", 9.5, anchor="middle")
box(990, 742, 150, 52, GREY)
text(1065, 763, "Drone photos, video", 11, "bold", "middle")
text(1065, 779, "GeoTIFF · JPEG + GPS", 9.5, anchor="middle")
box(990, 800, 150, 50, GREY)
text(1065, 820, "Sentinel-2 (STAC)", 11, "bold", "middle")
text(1065, 836, "refused: 10 m > a crown", 9.5, anchor="middle")
line([(960, 708), (988, 708)])
line([(1110, row_y[ca] + ROW_H), (1110, 648)])
text(1004, 632, "imagery search", 10)

# Observability
group(1200, 650, 280, 210, "Observability")
box(1215, 685, 120, 150, ORANGE)
logo("prometheus", 1260, 698, 30)
text(1275, 750, "Prometheus", 12, "bold", "middle")
text(1275, 768, "/actuator/", 10, anchor="middle")
text(1275, 781, "prometheus", 10, anchor="middle")
text(1275, 799, "/metrics", 10, anchor="middle")
box(1345, 685, 120, 150, ORANGE)
logo("opentelemetry", 1372, 698, 30)
logo("jaeger", 1408, 698, 30)
text(1405, 750, "OpenTelemetry", 12, "bold", "middle")
text(1405, 768, "OTLP traces", 10, anchor="middle")
text(1405, 784, "(Jaeger as", 10, anchor="middle")
text(1405, 798, "collector)", 10, anchor="middle")
line([(1135, 610), (1135, 630), (1340, 630), (1340, 648)], dashed=True, color="#d79b00")
text(1180, 624, "metrics · traces (instrumented services, workers)", 10)

# legend
lg = 20
text(lg, 650, "Legend", 12, "bold")
line([(lg, 672), (lg + 50, 672)], record=False)
text(lg + 58, 676, "REST call", 11)
line([(lg, 694), (lg + 50, 694)], color="#555", width=1.2, record=False)
text(lg + 58, 698, "OpenFeign, service JWT", 11)
line([(lg, 716), (lg + 50, 716)], dashed=True, record=False)
text(lg + 58, 720, "discovery / telemetry", 11)
envelope(lg + 25, 742)
text(lg + 58, 746, "AMQP event", 11)
text(lg, 776, "One MySQL schema per", 11)
text(lg, 791, "service; no foreign key", 11)
text(lg, 806, "across services.", 11)

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
       + "".join(out) + "</svg>")
name = "architecture_fr.svg" if LANG == "fr" else "architecture.svg"
(HERE / name).write_text(svg, encoding="utf-8")
print(name, "written")
