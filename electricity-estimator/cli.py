"""Terminal menu for the Electricity Usage Estimator. Run: python cli.py"""
import os, uuid
import server as core

B, G, Y, R, C, X = "\033[1m", "\033[92m", "\033[93m", "\033[91m", "\033[96m", "\033[0m"

def ask(label, default=None):
    while True:
        v = input(f"{label}{f' [{default}]' if default is not None else ''}: ").strip()
        if v == "" and default is not None: return str(default)
        if v: return v
        print(f"{R}Value cannot be blank.{X}")

def table(recs, size=10):
    if not recs: print(f"{Y}No records found.{X}"); return
    for p in range(0, len(recs), size):
        print(f"{B}{'Appliance':<24}{'Category':<15}{'Month':<9}{'kWh':>9}{'Cost':>11}{X}")
        for r in recs[p:p + size]:
            print(f"{r['name'][:23]:<24}{r['category']:<15}{r['month']:<9}{r['kwh']:>9.2f}{r['cost']:>11.2f}")
        if p + size < len(recs) and input(f"-- {min(p+size, len(recs))}/{len(recs)} shown, Enter for more, q to stop: ").lower() == "q": break

def add():
    while True:
        d = {"name": ask("Appliance name"), "category": ask("Category (" + ", ".join(core.CATS) + ")"),
             "watts": ask("Power in watts"), "hours": ask("Hours per day"), "days": ask("Days used", 30),
             "quantity": ask("Quantity", 1), "rate": ask("Rate per kWh", core.DEFAULT_RATE)}
        c, errs = core.validate(d)
        if not errs: break
        print(f"{R}Please fix:{X}"); [print("  -", e) for e in errs]
    c["id"] = uuid.uuid4().hex[:8]; recs = core.load(); recs.append(c); core.save(recs)
    e = core.enrich(c); print(f"{G}Saved. {e['kwh']} kWh costing {e['cost']}{X}")

def summary():
    s = core.summary(core.load())
    print(f"{B}Records{X} {s['count']}  {B}kWh{X} {s['total_kwh']}  {B}Cost{X} {s['total_cost']}  {B}Avg{X} {s['avg_cost']}")
    print(f"{B}Status{X} {s['status']}  {B}Trend{X} {s['trend']}\n{B}By category{X}")
    for k, v in s["by_category"].items(): print(f"  {k:<15}{v:>10.2f} {'#' * int(v / max(s['by_category'].values()) * 30)}")
    print(f"{B}Warnings{X}"); [print(f"  {Y}! {w}{X}") for w in s["warnings"]] or None
    if not s["warnings"]: print(f"  {G}None{X}")

def export():
    recs = core.load(); os.makedirs("reports", exist_ok=True)
    open("reports/usage_report.csv", "w").write(core.to_csv(recs))
    open("reports/audit_log.txt", "w").write(core.audit_log(recs))
    print(f"{G}Saved reports/usage_report.csv and reports/audit_log.txt{X}")
    try: open("reports/charts.png", "wb").write(core.chart_png(recs)); print(f"{G}Saved reports/charts.png{X}")
    except ImportError: print(f"{Y}Install matplotlib for charts: pip install matplotlib{X}")

def imp():
    p = ask("Path to CSV file")
    try: added, errs = core.import_csv(open(p, encoding="utf-8").read())
    except OSError as e: print(f"{R}Cannot read file: {e}{X}"); return
    if added: r = core.load(); r.extend(added); core.save(r)
    print(f"{G}Imported {len(added)} rows.{X}"); [print(f"{R}  {e}{X}") for e in errs]

def main():
    print(f"{C}{B}\n  ELECTRICITY USAGE ESTIMATOR\n  Know what your appliances cost.{X}\n")
    core.load()
    menu = {"1": ("Add appliance", add), "2": ("List records", lambda: table([core.enrich(r) for r in core.load()])),
            "3": ("Search by name or category", lambda: table([core.enrich(r) for r in core.load() if (k := ask("Keyword").lower()) in r["name"].lower() or k in r["category"].lower()])),
            "4": ("Summary", summary), "5": ("Export reports and chart", export), "6": ("Import CSV", imp)}
    while True:
        print(f"\n{B}Menu{X}"); [print(f"  {k}. {v[0]}") for k, v in menu.items()]; print("  0. Exit")
        try: ch = input("Choose: ").strip()
        except (EOFError, KeyboardInterrupt): print("\nGoodbye."); break
        if ch == "0": print("Goodbye."); break
        if ch in menu:
            try: menu[ch][1]()
            except (KeyboardInterrupt, EOFError): print()
        else: print(f"{R}Enter a number from the menu.{X}")

if __name__ == "__main__": main()
