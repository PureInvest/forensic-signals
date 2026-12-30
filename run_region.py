"""UK and EU version of the prototype, same metrics and score as the US.

Usage: python3 run_region.py uk|fr
"""
import csv
import os
import sys
from datetime import date

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "src"))
import afm  # noqa: E402
import amf  # noqa: E402
import fca  # noqa: E402
from metrics import compute  # noqa: E402
from score import score  # noqa: E402
import signal_log  # noqa: E402

# Signals go into the permanent log only with --log, so test runs leave it untouched.
WRITE_LOG = "--log" in sys.argv

THRESHOLD = 40
REGIONS = {
    "uk": {"source": fca, "label": "Ujedinjeno Kraljevstvo", "version": "0.2",
           "about": "Izvor: FCA National Storage Mechanism, označeni (ESEF/UKSEF) godišnji izvještaji. "
                    "Povijest počinje 2021., pa je test kratak."},
    "fr": {"source": amf, "label": "Francuska", "version": "0.3",
           "about": "Izvor: AMF (info-financiere.gouv.fr), ESEF paketi godišnjih izvještaja. "
                    "Povijest počinje 2021., pa je test kratak."},
    "nl": {"source": afm, "label": "Nizozemska", "version": "0.4",
           "about": "Izvor: AFM registar financijskog izvještavanja, ESEF paketi. "
                    "Povijest počinje 2021. Za Nizozemsku još nemamo povijesnih slučajeva, samo kontrolnu skupinu."},
}


def main(region):
    cfg = REGIONS[region]
    src = cfg["source"]
    rows = []
    with open(os.path.join(HERE, "config", f"universe_{region}.csv"), newline="", encoding="utf-8") as f:
        universe = list(csv.DictReader(f))
    for u in universe:
        found = src.find_lei(u["search_name"])
        if not found:
            print(f"{u['name']}: no tagged reports found", file=sys.stderr)
            continue
        lei, matched = found
        print(f"{u['name']} -> {matched} ({lei})", file=sys.stderr)
        years = src.annual_table(lei)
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
    df.to_csv(os.path.join(HERE, "izvjestaji", f"{today}_{region}_sve_ocjene.csv"), index=False)

    latest = df.sort_values("fiscal_year_end").groupby("name").tail(1)
    latest = latest.sort_values("risk_score", ascending=False)
    log_path = os.path.join(HERE, "signali", "dnevnik_signala.jsonl")
    cutoff = (pd.Timestamp(today) - pd.DateOffset(months=15)).date().isoformat()
    current = latest[latest.available_from >= cutoff]
    entries = [{"market": region.upper(), "ticker": r["lei"], "name": r["name"],
                "fiscal_year_end": r["fiscal_year_end"], "available_from": r["available_from"],
                "risk_score": r["risk_score"], "reasons": r["reasons"]} for _, r in current.iterrows()]
    head = signal_log.append(log_path, entries) if WRITE_LOG else signal_log.last_hash(log_path)
    assert signal_log.verify(log_path)

    cases = df[df.group == "case"] if "group" in df else df.iloc[0:0]
    ctl = df[df.group == "control"]
    lines = [f"# Prototip {signal_log.MODEL_VERSION}: {cfg['label']} ({today})", "", cfg["about"], "",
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
    path = os.path.join(HERE, "izvjestaji", f"{today}_{region}_izvjestaj.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(path)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0] if args else "uk")
