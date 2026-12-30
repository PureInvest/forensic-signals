"""Turn an xBRL-JSON report (ESEF / UKSEF, IFRS) into the annual fields used by metrics.py."""
from datetime import date, timedelta

TAGS = {
    "revenue": ["ifrs-full:Revenue", "ifrs-full:RevenueFromContractsWithCustomers"],
    "cogs": ["ifrs-full:CostOfSales"],
    "receivables": ["ifrs-full:TradeAndOtherCurrentReceivables", "ifrs-full:CurrentTradeReceivables",
                    "ifrs-full:TradeReceivables", "ifrs-full:TradeAndOtherReceivables"],
    "inventory": ["ifrs-full:Inventories"],
    "current_assets": ["ifrs-full:CurrentAssets"],
    "current_assets_ex_hfs": [
        "ifrs-full:CurrentAssetsOtherThanAssetsOrDisposalGroupsClassifiedAsHeldForSaleOrAsHeldForDistributionToOwners"],
    "assets_hfs": ["ifrs-full:NoncurrentAssetsOrDisposalGroupsClassifiedAsHeldForSale",
                   "ifrs-full:NoncurrentAssetsOrDisposalGroupsClassifiedAsHeldForSaleOrAsHeldForDistributionToOwners"],
    "current_liabilities_ex_hfs": [
        "ifrs-full:CurrentLiabilitiesOtherThanLiabilitiesIncludedInDisposalGroupsClassifiedAsHeldForSale"],
    "liabilities_hfs": ["ifrs-full:LiabilitiesIncludedInDisposalGroupsClassifiedAsHeldForSale"],
    "equity_and_liabilities": ["ifrs-full:EquityAndLiabilities"],
    "ppe": ["ifrs-full:PropertyPlantAndEquipment"],
    "assets": ["ifrs-full:Assets"],
    "noncurrent_assets": ["ifrs-full:NoncurrentAssets"],
    "noncurrent_liabilities": ["ifrs-full:NoncurrentLiabilities"],
    "depreciation": ["ifrs-full:DepreciationAndAmortisationExpense", "ifrs-full:DepreciationExpense",
                     "ifrs-full:AdjustmentsForDepreciationAndAmortisationExpense",
                     "ifrs-full:AdjustmentsForDepreciationExpense"],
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
    "pretax": ["ifrs-full:ProfitLossBeforeTax"],
    "acquisitions": ["ifrs-full:CashFlowsUsedInObtainingControlOfSubsidiariesOrOtherBusinessesClassifiedAsInvestingActivities"],
    "interest_expense": ["ifrs-full:InterestExpense", "ifrs-full:FinanceCosts",
                         "ifrs-full:InterestExpenseOnBorrowings", "ifrs-full:InterestPaidClassifiedAsOperatingActivities",
                         "ifrs-full:InterestPaidClassifiedAsFinancingActivities"],
    "cash": ["ifrs-full:CashAndCashEquivalents"],
    "short_term_debt": ["ifrs-full:CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings",
                        "ifrs-full:ShorttermBorrowings", "ifrs-full:CurrentBorrowings",
                        "ifrs-full:CurrentPortionOfLongtermBorrowings"],
}
DURATION = {"revenue", "cogs", "depreciation", "sga", "admin", "distribution", "net_income",
            "income_cont_ops", "cfo", "ebit", "acquisitions", "interest_expense", "pretax"}
POSITIVE_COSTS = ("cogs", "sga", "admin", "distribution", "depreciation", "acquisitions", "interest_expense")
ALLOWED_DIMS = {"concept", "entity", "period", "unit", "language"}


def _end(s: str) -> date:
    d = date.fromisoformat(s[:10])
    # xBRL-JSON writes the end of a day as midnight at the start of the next day.
    return d - timedelta(days=1) if s[11:19] == "00:00:00" else d


def plain_facts(doc: dict):
    """Yield (concept, start, end, value, currency) for facts without breakdown dimensions."""
    for fact in doc.get("facts", {}).values():
        dims = fact.get("dimensions", {})
        if set(dims) - ALLOWED_DIMS:
            continue
        unit = dims.get("unit", "")
        if not unit.startswith("iso4217:"):
            continue
        try:
            val = float(fact["value"])
        except (TypeError, ValueError, KeyError):
            continue
        p = dims.get("period", "")
        if "/" in p:
            a, b = p.split("/")
            start, end = date.fromisoformat(a[:10]), _end(b)
        else:
            start, end = None, _end(p)
        yield dims.get("concept"), start, end, val, unit.split(":")[1]


def fiscal_year_ends(doc: dict) -> list[date]:
    ends = set()
    for concept, start, end, _, _ in plain_facts(doc):
        if concept in ("ifrs-full:ProfitLoss", "ifrs-full:Revenue") and start and 340 <= (end - start).days <= 390:
            ends.add(end)
    return sorted(ends)


def _fill_by_name(row: dict, found: dict, field: str, duration: bool, patterns: tuple, exclude: tuple) -> None:
    """Fill a missing field from an extension concept whose name says what it is.

    Patterns are tried in order; within one pattern the shortest concept name wins,
    because longer names are usually a segment or a sub-part (e.g. "AtacadoLongtermBorrowings")."""
    if row.get(field) is not None:
        return
    for pattern in patterns:
        hits = []
        for concept, (val, _, is_duration) in found.items():
            local = concept.split(":")[-1].lower()
            if is_duration == duration and pattern in local and not any(x in local for x in exclude):
                hits.append((len(local), concept, val))
        if hits:
            row[field] = min(hits)[2]
            return


def row_for_year(doc: dict, year_end: date) -> dict:
    found = {}
    for concept, start, end, val, cur in plain_facts(doc):
        if abs((end - year_end).days) > 3:
            continue
        if start is not None and not 340 <= (end - start).days <= 390:
            continue
        found.setdefault(concept, (val, cur, start is not None))
    row = {"fiscal_year_end": year_end.isoformat(), "currency": None}
    for field, tags in TAGS.items():
        for t in tags:
            if t in found and found[t][2] == (field in DURATION):
                row[field] = found[t][0]
                row["currency"] = row["currency"] or found[t][1]
                break
    # Companies often use their own extension concepts. Fill the most important gaps
    # from IFRS subtotals, then from extension names that clearly say what they are.
    if row.get("current_assets") is None and row.get("current_assets_ex_hfs") is not None:
        row["current_assets"] = row["current_assets_ex_hfs"] + (row.get("assets_hfs") or 0)
    if row.get("current_assets") is None and row.get("assets") is not None and row.get("noncurrent_assets") is not None:
        row["current_assets"] = row["assets"] - row["noncurrent_assets"]
    if row.get("current_liabilities") is None and row.get("current_liabilities_ex_hfs") is not None:
        row["current_liabilities"] = row["current_liabilities_ex_hfs"] + (row.get("liabilities_hfs") or 0)
    if row.get("liabilities") is None and row.get("equity_and_liabilities") is not None:
        eq_total = found.get("ifrs-full:Equity", (None,))[0]
        if eq_total is not None:
            row["liabilities"] = row["equity_and_liabilities"] - eq_total
    if row.get("current_liabilities") is None and row.get("liabilities") is not None \
            and row.get("noncurrent_liabilities") is not None:
        row["current_liabilities"] = row["liabilities"] - row["noncurrent_liabilities"]
    for field, pattern in (("receivables", "tradereceivable"), ("receivables", "tradeandotherreceivable"),
                           ("retained_earnings", "retainedearnings")):
        if row.get(field) is None:
            for concept, (val, _, is_duration) in found.items():
                local = concept.split(":")[-1].lower()
                if pattern in local and not is_duration and "noncurrent" not in local:
                    row[field] = val
                    break
    # Debt and interest: French issuers usually tag "cost of net debt" and their borrowings
    # with their own concepts, so fall back to names that clearly mean the same thing.
    _fill_by_name(row, found, "interest_expense", True,
                  ("costofnetfinancialdebt", "netcostoffinancialdebt", "costofnetdebt", "costgainofnetdebt",
                   "financecost", "financialexpense", "interestexpense"),
                  ("lease", "adjust", "other", "income", "paid", "capitalised", "capitalized"))
    _fill_by_name(row, found, "short_term_debt", False,
                  ("currentborrowing", "currentinterestbearing", "currentfinancialdebt", "shorttermborrowing",
                   "shorttermdebt", "currentdebt"),
                  ("noncurrent", "lease", "derivative", "other", "proceeds", "repayment", "change"))
    _fill_by_name(row, found, "long_term_debt", False,
                  ("noncurrentborrowing", "noncurrentinterestbearing", "noncurrentfinancialdebt",
                   "longtermborrowing", "longtermdebt", "noncurrentdebt"),
                  ("lease", "derivative", "other", "proceeds", "repayment", "change", "current portion"))
    for k in POSITIVE_COSTS:
        if row.get(k) is not None:
            row[k] = abs(row[k])
    if row.get("ebit") is None and row.get("pretax") is not None and row.get("interest_expense") is not None:
        row["ebit"] = row["pretax"] + row["interest_expense"]
    if row.get("sga") is None and (row.get("admin") is not None or row.get("distribution") is not None):
        row["sga"] = (row.get("admin") or 0) + (row.get("distribution") or 0)
    if row.get("assets") is None and row.get("current_assets") is not None and row.get("noncurrent_assets") is not None:
        row["assets"] = row["current_assets"] + row["noncurrent_assets"]
    if row.get("liabilities") is None and row.get("current_liabilities") is not None \
            and row.get("noncurrent_liabilities") is not None:
        row["liabilities"] = row["current_liabilities"] + row["noncurrent_liabilities"]
    if row.get("liabilities") is None and row.get("assets") is not None and row.get("equity") is not None:
        row["liabilities"] = row["assets"] - row["equity"]
    if row.get("income_cont_ops") is None:
        row["income_cont_ops"] = row.get("net_income")
    return row
