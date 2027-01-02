"""Résumé des paliers JMeter : on garde le plateau (après montée 10 s + stabilisation 10 s)."""
import csv, gzip, json, statistics, sys
from pathlib import Path
R = Path(__file__).parent / "resultats"
def pct(v, p):
    v = sorted(v); k = (len(v) - 1) * p / 100; f = int(k); c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)
rows = []
for f in sorted(R.glob("*.jtl*")):
    plan, users = f.name.split(".")[0].split("_")
    fh = gzip.open(f, "rt", encoding="utf-8") if f.suffix == ".gz" else open(f, encoding="utf-8")
    data = [r for r in csv.DictReader(fh) if not r["label"].startswith("POST")]
    t0 = min(int(r["timeStamp"]) for r in data); t_end = max(int(r["timeStamp"]) + int(r["elapsed"]) for r in data)
    start = t0 + 20_000
    plat = [r for r in data if int(r["timeStamp"]) >= start]
    dur = (t_end - start) / 1000
    el = [int(r["elapsed"]) for r in plat]
    err = sum(r["success"] != "true" for r in plat)
    http_err = sum(r["responseCode"] != "200" for r in plat)
    row = dict(plan=plan, users=int(users), plateau_s=round(dur), requests=len(plat), rps=round(len(plat) / dur, 1),
               mean_ms=round(statistics.mean(el), 1), p50_ms=round(pct(el, 50)), p95_ms=round(pct(el, 95)),
               p99_ms=round(pct(el, 99)), max_ms=max(el), failed_assertions=err, http_errors=http_err,
               per_route={})
    for lab in sorted({r["label"] for r in plat}):
        e = [int(r["elapsed"]) for r in plat if r["label"] == lab]
        row["per_route"][lab] = dict(n=len(e), mean_ms=round(statistics.mean(e), 1), p95_ms=round(pct(e, 95)))
    rows.append(row)
rows.sort(key=lambda r: (r["plan"], r["users"]))
json.dump(rows, open(R / "resume.json", "w"), indent=1)
for r in rows:
    print({k: v for k, v in r.items() if k != "per_route"})
    for lab, s in r["per_route"].items(): print("   ", lab, s)
