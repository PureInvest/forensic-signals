"""UK version of the prototype: FCA NSM tagged annual reports, same metrics and score as the US.

Usage: python3 run_uk.py
"""
import csv
import os
import sys
from datetime import date

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "src"))
import fca  # noqa: E402
from metrics import compute  # noqa: E402
from score import score  # noqa: E402
import signal_log  # noqa: E402

THRESHOLD = 40


def main():
    rows = []
    with open(os.path.join(HERE, "config", "universe_uk.csv"), newline="", encoding="utf-8") as f:
        universe = list(csv.DictReader(f))
    for u in universe:
        found = fca.find_lei(u["search_name"])
        if not found:
            print(f"{u['name']}: no tagged reports found", file=sys.stderr)
            continue
        lei, _ = found
        years = fca.annual_table(lei)
        for prev, cur in zip(years, years[1:]):
            if not cur.get("available_from"):
                continue
            m = compute(cur, prev)
            pts, reasons = score(m)
            rows.append({"lei": lei, "name": u["name"], "group": u["group"], "event_year": u["event_year"],
                         "event": u["event"], "fiscal_year_end": cur["fiscal_year_end"],
                         "available_from": cur["available_from"], "currency": cur.get("currency"),
                         "risk_score": pts, "reasons": " | ".join(reasons), **m})
    df = pd.DataFrame(rows)
    today = date.today().isoformat()
    df.to_csv(os.path.join(HERE, "izvjestaji", f"{today}_uk_sve_ocjene.csv"), index=False)

    latest = df.sort_values("fiscal_year_end").groupby("name").tail(1)
    latest = latest.sort_values("risk_score", ascending=False)
    log_path = os.path.join(HERE, "signali", "dnevnik_signala.jsonl")
    cutoff = (pd.Timestamp(today) - pd.DateOffset(months=15)).date().isoformat()
    current = latest[latest.available_from >= cutoff]
    head = signal_log.append(log_path, [
        {"market": "UK", "ticker": r["lei"], "name": r["name"], "fiscal_year_end": r["fiscal_year_end"],
         "available_from": r["available_from"], "risk_score": r["risk_score"], "reasons": r["reasons"]}
        for _, r in current.iterrows()])
    assert signal_log.verify(log_path)

    cases = df[df.group == "case"]
    ctl = df[df.group == "control"]
    lines = [f"# Prototip 0.2: Ujedinjeno Kraljevstvo ({today})", "",
             "Izvor: FCA National Storage Mechanism, označeni (ESEF/UKSEF) godišnji izvještaji. "
             "Povijest počinje 2021., pa je test kratak.", "",
             "## Povijesni slučajevi", "",
             "| Kompanija | Događaj | Fiskalna godina | Objavljeno | Ocjena | Razlozi |", "| --- | --- | --- | --- | --- | --- |"]
    for _, r in cases.sort_values(["name", "fiscal_year_end"]).iterrows():
        lines.append(f"| {r['name']} | {r.event_year}: {r.event} | {r.fiscal_year_end} | {r.available_from} | "
                     f"{r.risk_score} | {r.reasons or '-'} |")
    lines += ["", f"- Kontrolna skupina: {ctl.name.nunique()} kompanija, {len(ctl)} kompanija-godina, "
                  f"ocjena {THRESHOLD}+ u {(ctl.risk_score >= THRESHOLD).mean():.0%} godina.", "",
              "## Trenutni signali", "", "| Kompanija | Fiskalna godina | Objavljeno | Ocjena | Razlozi |",
              "| --- | --- | --- | --- | --- |"]
    for _, r in current.head(15).iterrows():
        lines.append(f"| {r['name']} | {r.fiscal_year_end} | {r.available_from} | {r.risk_score} | {r.reasons or '-'} |")
    lines += ["", f"Zadnji hash dnevnika signala: `{head}`."]
    path = os.path.join(HERE, "izvjestaji", f"{today}_uk_izvjestaj.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(path)


if __name__ == "__main__":
    main()
