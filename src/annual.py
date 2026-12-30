"""Build a point-in-time annual table from SEC company facts.

Each value is taken "as originally reported": the first 10-K that disclosed it.
That is what an investor could actually see at the time, which keeps the
backtest free of later restatements (look-ahead bias).
"""
from datetime import date

TAGS = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
                "SalesRevenueGoodsNet", "SalesRevenueServicesNet"],
    "cogs": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold",
             "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization",
             "CostOfGoodsSoldExcludingDepreciationDepletionAndAmortization"],
    "receivables": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent",
                    "AccountsNotesAndLoansReceivableNetCurrent"],
    "inventory": ["InventoryNet", "InventoryFinishedGoodsNetOfReserves"],
    "current_assets": ["AssetsCurrent"],
    "ppe": ["PropertyPlantAndEquipmentNet",
            "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization"],
    "assets": ["Assets"],
    "depreciation": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
                     "DepreciationAmortizationAndAccretionNet", "Depreciation"],
    "sga": ["SellingGeneralAndAdministrativeExpense", "GeneralAndAdministrativeExpense"],
    "current_liabilities": ["LiabilitiesCurrent"],
    "long_term_debt": ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations",
                       "LongTermDebtAndFinanceLeaseObligationsNoncurrent" , "LongTermDebt"],
    "liabilities": ["Liabilities"],
    "equity": ["StockholdersEquity",
               "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "net_income": ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"],
    "income_cont_ops": ["IncomeLossFromContinuingOperations",
                        "IncomeLossFromContinuingOperationsIncludingPortionAttributableToNoncontrollingInterest"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "retained_earnings": ["RetainedEarningsAccumulatedDeficit"],
    "ebit": ["OperatingIncomeLoss"],
    "pretax": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
               "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
               "IncomeLossFromContinuingOperationsBeforeIncomeTaxesDomestic"],
    "acquisitions": ["PaymentsToAcquireBusinessesNetOfCashAcquired", "PaymentsToAcquireBusinessesGross"],
    "interest_expense": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt",
                         "InterestAndDebtExpense", "InterestExpenseNet"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue",
             "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "Cash"],
    "short_term_debt": ["DebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent", "LongTermDebtCurrent",
                        "ShortTermBorrowings", "CommercialPaper"],
}
DURATION = {"revenue", "cogs", "depreciation", "sga", "net_income", "income_cont_ops", "cfo", "ebit",
            "acquisitions", "interest_expense", "pretax"}


def _d(s):
    return date.fromisoformat(s)


def _series(gaap: dict, tag: str, duration: bool) -> dict:
    """end_date -> (value, filed) using the earliest 10-K filing of that value."""
    out = {}
    units = gaap.get(tag, {}).get("units", {})
    for row in units.get("USD", []):
        if not str(row.get("form", "")).startswith("10-K"):
            continue
        if duration:
            if "start" not in row:
                continue
            days = (_d(row["end"]) - _d(row["start"])).days
            if not 340 <= days <= 390:
                continue
        elif "start" in row:
            continue
        end, filed = row["end"], row["filed"]
        if end not in out or filed < out[end][1]:
            out[end] = (row["val"], filed)
    return out


def annual_table(facts: dict) -> list[dict]:
    gaap = facts.get("facts", {}).get("us-gaap", {})
    series = {}
    for field, tags in TAGS.items():
        merged = {}
        for tag in tags:  # earlier tags in the list win; later ones fill gaps
            for end, v in _series(gaap, tag, field in DURATION).items():
                merged.setdefault(end, v)
        series[field] = merged
    # Fiscal year ends = ends of annual net income or revenue periods.
    ends = sorted(set(series["net_income"]) | set(series["revenue"]))
    rows = []
    for end in ends:
        row = {"fiscal_year_end": end}
        filed = []
        for field, s in series.items():
            if end in s:
                row[field] = s[end][0]
                if field in DURATION:
                    filed.append(s[end][1])
        # The 10-K for this year is the earliest filing that reported its annual flows.
        row["available_from"] = min(filed) if filed else None
        if row.get("liabilities") is None and row.get("assets") is not None and row.get("equity") is not None:
            row["liabilities"] = row["assets"] - row["equity"]
        if row.get("income_cont_ops") is None:
            row["income_cont_ops"] = row.get("net_income")
        # Some filers (e.g. Rite Aid) report no operating income line: rebuild EBIT from pre-tax income.
        if row.get("ebit") is None and row.get("pretax") is not None and row.get("interest_expense") is not None:
            row["ebit"] = row["pretax"] + row["interest_expense"]
        rows.append(row)
    # Market value: the 10-K cover page states the public float (market value of shares held by
    # non-insiders) at the end of the second fiscal quarter. It is point-in-time and exists for
    # companies that later went bankrupt, which free price feeds usually drop.
    floats = [f for f in facts.get("facts", {}).get("dei", {}).get("EntityPublicFloat", {})
              .get("units", {}).get("USD", []) if str(f.get("form", "")).startswith("10-K")]
    for row in rows:
        if not row["available_from"]:
            continue
        fy_end = _d(row["fiscal_year_end"])
        cands = [f for f in floats if 0 <= (fy_end - _d(f["end"])).days <= 300
                 and f["filed"] >= row["available_from"]]
        if cands:
            best = min(cands, key=lambda f: f["filed"])
            row["market_value"] = best["val"]
            row["market_value_date"] = best["end"]
    # Drop stub ends that are not a real fiscal year (comparatives only, no filing date).
    return [r for r in rows if r["available_from"]]
