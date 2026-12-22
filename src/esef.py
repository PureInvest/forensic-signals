"""UK and EU (IFRS) annual reports from filings.xbrl.org, mapped to the same fields as annual.py.

Each ESEF/UKSEF filing has an xBRL-JSON file. We read only facts without extra
dimensions (the consolidated totals), take current-year values from each year's
own filing (as originally reported), and reuse metrics.py and score.py unchanged.
"""
import json
import os
import time
from datetime import date, timedelta

import requests

BASE = "https://filings.xbrl.org"
CACHE_DIR = os.environ.get("ESEF_CACHE_DIR", os.path.expanduser("~/cache/esef"))

TAGS = {
    "revenue": ["ifrs-full:Revenue", "ifrs-full:RevenueFromContractsWithCustomers"],
    "cogs": ["ifrs-full:CostOfSales"],
    "receivables": ["ifrs-full:TradeAndOtherCurrentReceivables", "ifrs-full:CurrentTradeReceivables",
                    "ifrs-full:TradeReceivables"],
    "inventory": ["ifrs-full:Inventories", "ifrs-full:CurrentInventoriesHeldForSale"],
    "current_assets": ["ifrs-full:CurrentAssets"],
    "ppe": ["ifrs-full:PropertyPlantAndEquipment"],
    "assets": ["ifrs-full:Assets"],
    "depreciation": ["ifrs-full:DepreciationAndAmortisationExpense", "ifrs-full:DepreciationExpense",
                     "ifrs-full:AdjustmentsForDepreciationAndAmortisationExpense"],
    "sga": ["ifrs-full:SellingGeneralAndAdministrativeExpense"],
    "admin": ["ifrs-full:AdministrativeExpense"],
    "distribution": ["ifrs-full:DistributionCosts", "ifrs-full:SellingExpense"],
    "current_liabilities": ["ifrs-full:CurrentLiabilities"],
    "long_term_debt": ["ifrs-full:NoncurrentBorrowings", "ifrs-full:LongtermBorrowings",
                       "ifrs-full:NoncurrentPortionOfNoncurrentBorrowings"],
    "liabilities": ["ifrs-full:Liabilities"],
    "equity": ["ifrs-full:EquityAttributableToOwnersOfParent", "ifrs-full:Equity"],
    "net_income": ["ifrs-full:ProfitLossAttributableToOwnersOfParent", "ifrs-full:ProfitLoss"],
    "income_cont_ops": ["ifrs-full:ProfitLossFromContinuingOperations"],
    "cfo": ["ifrs-full:CashFlowsFromUsedInOperatingActivities"],
    "retained_earnings": ["ifrs-full:RetainedEarnings"],
    "ebit": ["ifrs-full:ProfitLossFromOperatingActivities"],
    "acquisitions": ["ifrs-full:CashFlowsUsedInObtainingControlOfSubsidiariesOrOtherBusinessesClassifiedAsInvestingActivities"],
}


def _get(url, path=None):
    if path and os.path.exists(path):
        with open(path, "rb") as f:
            return f.read()
    for attempt in range(4):
        try:
            r = requests.get(url, timeout=120)
            if r.status_code == 200:
                if path:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "wb") as f:
                        f.write(r.content)
                time.sleep(0.5)
                return r.content
        except requests.RequestException:
            pass
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Download failed: {url}")


def entity_filings(lei: str) -> list[dict]:
    raw = _get(f"{BASE}/api/entities/{lei}/filings?page[size]=100")
    out = []
    for f in json.loads(raw)["data"]:
        a = f["attributes"]
        if a.get("json_url") and a.get("error_count", 0) == 0:
            out.append(a)
    # Several filings per year (languages, corrections): keep the first one added.
    by_year = {}
    for a in sorted(out, key=lambda a: a.get("date_added") or ""):
        by_year.setdefault(a["period_end"], a)
    return [by_year[k] for k in sorted(by_year)]


def _period(p: str):
    """xBRL-JSON period -> (start, end) dates; instants give (None, end). End is inclusive."""
    def d(s):
        dt = date.fromisoformat(s[:10])
        # xBRL-JSON uses midnight at the start of the next day for period ends.
        return dt - timedelta(days=1) if s[11:19] == "00:00:00" else dt
    if "/" in p:
        a, b = p.split("/")
        return date.fromisoformat(a[:10]), d(b)
    return None, d(p)


def facts_for_year(filing: dict) -> dict:
    lei_dir = filing["fxo_id"].split("-")[0]
    path = os.path.join(CACHE_DIR, lei_dir, filing["period_end"] + ".json")
    doc = json.loads(_get(BASE + filing["json_url"], path))
    end = date.fromisoformat(filing["period_end"])
    found = {}
    for fact in doc.get("facts", {}).values():
        dims = fact.get("dimensions", {})
        if set(dims) - {"concept", "entity", "period", "unit", "language"}:
            continue  # breakdowns by segment, component of equity, etc.
        unit = dims.get("unit", "")
        if not unit.startswith("iso4217:"):
            continue
        start, pend = _period(dims.get("period", ""))
        if pend != end:
            continue
        if start is not None and not 340 <= (pend - start).days <= 390:
            continue
        try:
            val = float(fact["value"])
        except (TypeError, ValueError, KeyError):
            continue
        found.setdefault(dims["concept"], (val, unit))
    row = {"fiscal_year_end": filing["period_end"], "currency": None}
    for field, tags in TAGS.items():
        for t in tags:
            if t in found:
                row[field] = found[t][0]
                row["currency"] = row["currency"] or found[t][1].split(":")[1]
                break
    if row.get("sga") is None and (row.get("admin") is not None or row.get("distribution") is not None):
        row["sga"] = (row.get("admin") or 0) + (row.get("distribution") or 0)
    if row.get("liabilities") is None and row.get("assets") is not None and row.get("equity") is not None:
        row["liabilities"] = row["assets"] - row["equity"]
    if row.get("income_cont_ops") is None:
        row["income_cont_ops"] = row.get("net_income")
    # IFRS cost of sales is a negative number in some filings; metrics expect positive costs.
    for k in ("cogs", "sga", "depreciation", "acquisitions"):
        if row.get(k) is not None:
            row[k] = abs(row[k])
    # Publication date is not in the index; EU rules require annual reports within 4 months.
    row["available_from"] = (end + timedelta(days=121)).isoformat()
    return row


def annual_table(lei: str) -> list[dict]:
    rows = []
    for f in entity_filings(lei):
        try:
            rows.append(facts_for_year(f))
        except Exception:
            continue
    return rows
