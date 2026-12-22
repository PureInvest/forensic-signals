"""Build the scored company-year table for the universe."""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from sec_fetch import company_facts  # noqa: E402
from annual import annual_table  # noqa: E402
from metrics import compute  # noqa: E402
from score import score  # noqa: E402


def load_universe(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def score_company(row):
    facts = company_facts(int(row["cik"]))
    years = annual_table(facts)
    out = []
    for prev, cur in zip(years, years[1:]):
        m = compute(cur, prev)
        pts, reasons = score(m)
        out.append({
            "ticker": row["ticker"], "name": row["name"], "group": row["group"],
            "event_year": row.get("event_year") or "", "event": row.get("event") or "",
            "fiscal_year_end": cur["fiscal_year_end"], "available_from": cur["available_from"],
            "risk_score": pts, "reasons": " | ".join(reasons), **m,
        })
    return out


def build(universe_path):
    rows = []
    for u in load_universe(universe_path):
        try:
            rows.extend(score_company(u))
        except Exception as e:  # keep going; report the gap
            print(f"{u['ticker']}: {e}", file=sys.stderr)
    return rows
