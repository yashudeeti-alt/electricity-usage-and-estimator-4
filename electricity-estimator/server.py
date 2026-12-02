"""Electricity Usage Estimator - Python backend (standard library only).
Run:  python server.py   then open http://localhost:8000
"""
import csv, io, json, os, re, threading, uuid
from datetime import datetime
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data", "records.json")
LOCK = threading.Lock()
CATS = ["Cooling", "Heating", "Lighting", "Kitchen", "Entertainment", "Computing", "Laundry", "Other"]
DEFAULT_RATE = 7.0          # currency per kWh
COST_WARN = 1500            # per-record monthly cost warning
BUDGET = 8000               # total monthly budget limit
FIELDS = ["name", "category", "watts", "hours", "days", "quantity", "rate", "month"]

# ---------- business logic ----------
def calc(r):
    kwh = r["watts"] * r["quantity"] * r["hours"] * r["days"] / 1000
    return round(kwh, 3), round(kwh * r["rate"], 2)

def validate(d):
    """Return (clean_record, errors)."""
    e, c = [], {}
    name = str(d.get("name", "")).strip()
    if not name or len(name) > 60: e.append("Name is required (max 60 characters).")
    c["name"] = name
    cat = str(d.get("category", "")).strip().title()
    if cat not in CATS: e.append("Category must be one of: " + ", ".join(CATS) + ".")
    c["category"] = cat
    for key, lo, hi, integer in [("watts", 1, 10000, False), ("hours", 0, 24, False),
                                 ("days", 1, 31, True), ("quantity", 1, 100, True), ("rate", 0.01, 100, False)]:
        raw = d.get(key, DEFAULT_RATE if key == "rate" and d.get(key) in (None, "") else d.get(key))
        try:
            v = float(raw)
            if v != v or v in (float("inf"), float("-inf")): raise ValueError
            if integer and v != int(v): raise ValueError
            if not lo <= v <= hi: e.append(f"{key.title()} must be between {lo} and {hi}.")
            c[key] = int(v) if integer else v
        except (TypeError, ValueError):
            e.append(f"{key.title()} must be a valid {'whole ' if integer else ''}number.")
            c[key] = 0
    m = str(d.get("month") or datetime.now().strftime("%Y-%m")).strip()
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", m): e.append("Month must look like 2026-11.")
    c["month"] = m
    return c, e

# ---------- persistence ----------
def seed():
    base = [("Ceiling Fan","Cooling",75,10),("Air Conditioner 1.5T","Cooling",1500,6),("LED Bulb","Lighting",9,8),
            ("Tube Light","Lighting",36,6),("Refrigerator","Kitchen",150,24),("Microwave","Kitchen",1200,0.5),
            ("Mixer Grinder","Kitchen",750,0.4),("Electric Kettle","Kitchen",1500,0.5),("LED TV 43in","Entertainment",90,4),
            ("Laptop","Computing",65,8),("Desktop PC","Computing",300,6),("Wi-Fi Router","Computing",12,24),
            ("Washing Machine","Laundry",500,1),("Iron Box","Laundry",1000,0.7),("Water Heater","Heating",2000,0.8),
            ("Water Pump","Other",750,1),("Room Heater","Heating",1800,2),("Phone Charger","Other",10,3)]
    out = []
    for i in range(40):
        n, c, w, h = base[i % len(base)]
        out.append({"id": uuid.uuid4().hex[:8], "name": n, "category": c, "watts": w,
                    "hours": round(h * (0.8 + 0.1 * (i % 5)), 2) if h < 24 else h,
                    "days": 30 if i % 7 else 28, "quantity": 1 + (i % 11 == 0) * 2,
                    "rate": DEFAULT_RATE, "month": f"2026-{6 + i // 8:02d}"})
    return out

def save(recs):
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    tmp = DATA + ".tmp"
    with open(tmp, "w") as f: json.dump(recs, f, indent=2)
    os.replace(tmp, DATA)

def load():
    try:
        with open(DATA) as f:
            recs = json.load(f)
        if not isinstance(recs, list): raise ValueError
        return recs
    except (FileNotFoundError, json.JSONDecodeError, ValueError):
        recs = seed(); save(recs); return recs   # corrupted/missing -> fresh template

def enrich(r):
    r = dict(r); r["kwh"], r["cost"] = calc(r); return r

def summary(recs):
    recs = [enrich(r) for r in recs]
    tk, tc = sum(r["kwh"] for r in recs), sum(r["cost"] for r in recs)
    cat, mon = {}, {}
    for r in recs:
        cat[r["category"]] = cat.get(r["category"], 0) + r["cost"]
        mon[r["month"]] = mon.get(r["month"], 0) + r["cost"]
    warn = []
    for r in recs:
        if r["cost"] > COST_WARN: warn.append(f"High cost: {r['name']} ({r['month']}) costs {r['cost']:.0f}.")
        if r["watts"] > 3000: warn.append(f"Anomalous wattage: {r['name']} is {r['watts']:.0f} W.")
    for m, v in mon.items():
        if v > BUDGET: warn.append(f"Budget limit exceeded in {m}: {v:.0f} of {BUDGET}.")
    months = sorted(mon)
    trend = "Not enough data"
    if len(months) > 1:
        d = mon[months[-1]] - mon[months[-2]]
        trend = f"{'Up' if d > 0 else 'Down'} {abs(d):.0f} vs {months[-2]}"
    return {"count": len(recs), "total_kwh": round(tk, 2), "total_cost": round(tc, 2),
            "avg_cost": round(tc / len(recs), 2) if recs else 0,
            "by_category": {k: round(v, 2) for k, v in sorted(cat.items(), key=lambda x: -x[1])},
            "by_month": {m: round(mon[m], 2) for m in months},
            "top": sorted(recs, key=lambda r: -r["cost"])[:5], "warnings": warn[:15], "trend": trend,
            "status": "Over budget" if any(v > BUDGET for v in mon.values()) else "Within budget"}

def to_csv(recs):
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["id"] + FIELDS + ["kwh", "cost"])
    for r in map(enrich, recs): w.writerow([r["id"]] + [r[k] for k in FIELDS] + [r["kwh"], r["cost"]])
    return buf.getvalue()

def import_csv(text):
    added, errors = [], []
    rd = csv.DictReader(io.StringIO(text))
    if not rd.fieldnames or not {"name", "category", "watts", "hours"} <= set(rd.fieldnames):
        return [], ["Header must include: name, category, watts, hours (optional: days, quantity, rate, month)."]
    for i, row in enumerate(rd, start=2):
        row = {k: v for k, v in row.items() if k}
        row.setdefault("days", 30); row.setdefault("quantity", 1)
        for k in ("days", "quantity"):
            if row.get(k) in (None, ""): row[k] = 30 if k == "days" else 1
        c, e = validate(row)
        if e: errors.append(f"Row {i}: " + " ".join(e))
        else: c["id"] = uuid.uuid4().hex[:8]; added.append(c)
    return added, errors

def audit_log(recs):
    s = summary(recs)
    L = ["ELECTRICITY USAGE AUDIT LOG", "Generated: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "=" * 60,
         f"Records: {s['count']}   Total kWh: {s['total_kwh']}   Total cost: {s['total_cost']}",
         f"Average cost/record: {s['avg_cost']}   Status: {s['status']}   Trend: {s['trend']}", "-" * 60,
         "Cost by category:"] + [f"  {k:<15}{v:>12.2f}" for k, v in s["by_category"].items()]
    L += ["-" * 60, "Warnings:"] + (["  " + w for w in s["warnings"]] or ["  None"])
    return "\n".join(L) + "\n"

def chart_png(recs):
    """Matplotlib report chart (PNG bytes). Raises ImportError if matplotlib is missing."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    s = summary(recs)
    fig, ax = plt.subplots(1, 3, figsize=(15, 4.2))
    ax[0].bar(list(s["by_category"]), list(s["by_category"].values()), color="#0f7f82")
    ax[0].set_title("Cost by category"); ax[0].tick_params(axis="x", rotation=45)
    ax[1].plot(list(s["by_month"]), list(s["by_month"].values()), marker="o", color="#f2a900")
    ax[1].set_title("Monthly cost trend"); ax[1].tick_params(axis="x", rotation=45)
    top = s["top"][::-1]
    ax[2].barh([r["name"] for r in top], [r["cost"] for r in top], color="#0f4c4e")
    ax[2].set_title("Top 5 costliest appliances")
    for a in ax: a.set_ylabel("Cost") if a is not ax[2] else a.set_xlabel("Cost")
    fig.tight_layout(); buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=110); plt.close(fig)
    return buf.getvalue()

# ---------- HTTP ----------
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, ctype="application/json", extra=None):
        b = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)
    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(min(n, 5_000_000)).decode("utf-8", "replace")

    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            with open(os.path.join(BASE, "static", "index.html"), "rb") as f: return self.send(200, f.read(), "text/html; charset=utf-8")
        with LOCK: recs = load()
        if u.path == "/api/meta": return self.send(200, {"categories": CATS, "default_rate": DEFAULT_RATE, "budget": BUDGET})
        if u.path == "/api/records":
            kw = q.get("q", [""])[0].strip().lower(); cat = q.get("category", [""])[0]
            out = [enrich(r) for r in recs if (not kw or kw in r["name"].lower()) and (not cat or r["category"] == cat)]
            return self.send(200, out)
        if u.path == "/api/summary": return self.send(200, summary(recs))
        if u.path == "/api/export.csv":
            return self.send(200, to_csv(recs), "text/csv", {"Content-Disposition": "attachment; filename=usage_report.csv"})
        if u.path == "/api/export.md":
            s = summary(recs)
            md = f"# Electricity usage report\n\n- Records: {s['count']}\n- Total energy: {s['total_kwh']} kWh\n- Total cost: {s['total_cost']}\n- Average cost per record: {s['avg_cost']}\n- Status: {s['status']}\n- Trend: {s['trend']}\n\n## Cost by category\n" + "".join(f"- {k}: {v}\n" for k, v in s["by_category"].items()) + "\n## Warnings\n" + ("".join(f"- {w}\n" for w in s["warnings"]) or "- None\n")
            return self.send(200, md, "text/markdown", {"Content-Disposition": "attachment; filename=usage_report.md"})
        if u.path == "/api/export.txt":
            return self.send(200, audit_log(recs), "text/plain; charset=utf-8", {"Content-Disposition": "attachment; filename=audit_log.txt"})
        if u.path == "/api/chart.png":
            try: return self.send(200, chart_png(recs), "image/png")
            except ImportError: return self.send(501, {"error": "matplotlib not installed. Run: pip install matplotlib"})
        self.send(404, {"error": "Not found"})

    def do_POST(self):
        u = urlparse(self.path)
        raw = self.body()
        if u.path == "/api/records":
            try: d = json.loads(raw)
            except json.JSONDecodeError: return self.send(400, {"errors": ["Invalid JSON."]})
            c, e = validate(d if isinstance(d, dict) else {})
            if e: return self.send(400, {"errors": e})
            c["id"] = uuid.uuid4().hex[:8]
            with LOCK: recs = load(); recs.append(c); save(recs)
            return self.send(201, enrich(c))
        if u.path == "/api/import":
            added, errors = import_csv(raw)
            with LOCK:
                if added: recs = load(); recs.extend(added); save(recs)
            return self.send(200, {"imported": len(added), "errors": errors})
        if u.path == "/api/reset":
            with LOCK: save(seed())
            return self.send(200, {"ok": True})
        self.send(404, {"error": "Not found"})

    def do_DELETE(self):
        m = re.fullmatch(r"/api/records/([0-9a-f]+)", urlparse(self.path).path)
        if not m: return self.send(404, {"error": "Not found"})
        with LOCK:
            recs = load(); new = [r for r in recs if r["id"] != m.group(1)]
            if len(new) == len(recs): return self.send(404, {"error": "Record not found"})
            save(new)
        self.send(200, {"ok": True})

if __name__ == "__main__":
    load()
    port = int(os.environ.get("PORT", 8000))
    print(f"Electricity Usage Estimator running at http://localhost:{port}  (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
