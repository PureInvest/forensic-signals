"""Forensic accounting metrics for one company-year versus the prior year."""


def _div(a, b):
    if a is None or b in (None, 0):
        return None
    return a / b


def _avg(a, b):
    if a is None or b is None:
        return a if b is None else b
    return (a + b) / 2


def beneish(cur: dict, prev: dict):
    """Beneish (1999) 8-variable M-score. Missing indices are set to 1 (neutral)."""
    s, sp = cur.get("revenue"), prev.get("revenue")
    idx, missing = {}, []

    def ratio(name, value):
        if value is None:
            missing.append(name)
            value = 1.0
        idx[name] = value

    ratio("DSRI", _div(_div(cur.get("receivables"), s), _div(prev.get("receivables"), sp)))
    gm = _div((s - cur["cogs"]) if s is not None and cur.get("cogs") is not None else None, s)
    gmp = _div((sp - prev["cogs"]) if sp is not None and prev.get("cogs") is not None else None, sp)
    ratio("GMI", _div(gmp, gm) if gm and gm > 0 and gmp is not None else None)

    def aq(r):
        ta = r.get("assets")
        if ta in (None, 0) or r.get("current_assets") is None or r.get("ppe") is None:
            return None
        return 1 - (r["current_assets"] + r["ppe"]) / ta

    ratio("AQI", _div(aq(cur), aq(prev)) if aq(prev) else None)
    ratio("SGI", _div(s, sp))

    def dep_rate(r):
        d, p = r.get("depreciation"), r.get("ppe")
        return _div(d, (d + p)) if d is not None and p is not None else None

    ratio("DEPI", _div(dep_rate(prev), dep_rate(cur)))
    ratio("SGAI", _div(_div(cur.get("sga"), s), _div(prev.get("sga"), sp)))

    def lev(r):
        if r.get("current_liabilities") is None:
            return None
        return _div(r["current_liabilities"] + (r.get("long_term_debt") or 0), r.get("assets"))

    ratio("LVGI", _div(lev(cur), lev(prev)))
    tata = None
    if cur.get("income_cont_ops") is not None and cur.get("cfo") is not None:
        tata = _div(cur["income_cont_ops"] - cur["cfo"], cur.get("assets"))
    if tata is None:
        missing.append("TATA")
        tata = 0.0
    idx["TATA"] = tata
    # Clip extreme ratios so one tiny denominator cannot dominate the score.
    for k in idx:
        if k != "TATA":
            idx[k] = max(0.0, min(idx[k], 5.0))
    m = (-4.84 + 0.92 * idx["DSRI"] + 0.528 * idx["GMI"] + 0.404 * idx["AQI"] + 0.892 * idx["SGI"]
         + 0.115 * idx["DEPI"] - 0.172 * idx["SGAI"] + 4.679 * idx["TATA"] - 0.327 * idx["LVGI"])
    return m, idx, missing


def altman_z2(cur: dict):
    """Altman Z'' (book-value version, usable for non-manufacturers and without share prices)."""
    ta, tl = cur.get("assets"), cur.get("liabilities")
    if not ta or not tl or cur.get("current_assets") is None or cur.get("current_liabilities") is None:
        return None
    x1 = (cur["current_assets"] - cur["current_liabilities"]) / ta
    re_ = cur.get("retained_earnings") or 0
    eq = cur.get("equity")
    # Heavy buybacks leave retained earnings far above book equity (treasury stock),
    # which inflates Z''. Cap retained earnings at book equity.
    if eq is not None:
        re_ = min(re_, eq)
    x2 = re_ / ta
    x3 = (cur.get("ebit") or 0) / ta
    x4 = (cur.get("equity") or (ta - tl)) / tl
    return 6.56 * x1 + 3.26 * x2 + 6.72 * x3 + 1.05 * x4


def compute(cur: dict, prev: dict) -> dict:
    m, idx, missing = beneish(cur, prev)
    out = {"beneish_m": m, "beneish_missing": len(missing), **{f"b_{k}": v for k, v in idx.items()}}
    ni, cfo = cur.get("net_income"), cur.get("cfo")
    out["accruals"] = _div((ni - cfo) if ni is not None and cfo is not None else None,
                           _avg(cur.get("assets"), prev.get("assets")))
    out["cfo_to_ni"] = _div(cfo, ni) if ni and ni > 0 else None
    out["ni_positive_cfo_negative"] = bool(ni is not None and cfo is not None and ni > 0 and cfo < 0)
    out["altman_z2"] = altman_z2(cur)
    out["loss_and_cfo_negative"] = bool(ni is not None and cfo is not None and ni < 0 and cfo < 0)
    eq = cur.get("equity")
    out["negative_equity"] = bool(eq is not None and eq < 0)

    def days(num, den, r):
        v = _div(r.get(num), r.get(den))
        return v * 365 if v is not None else None

    dso, dso_p = days("receivables", "revenue", cur), days("receivables", "revenue", prev)
    out["dso"] = dso
    out["dso_change"] = _div(dso - dso_p, dso_p) if dso is not None and dso_p else None
    dio, dio_p = days("inventory", "cogs", cur), days("inventory", "cogs", prev)
    out["dio_change"] = _div(dio - dio_p, dio_p) if dio is not None and dio_p else None
    out["sales_growth"] = _div(cur.get("revenue"), prev.get("revenue"))
    # A large acquisition changes receivables, assets and sales at once and can trip
    # the Beneish ratios without any manipulation. Flag it so the analyst checks.
    acq = _div(cur.get("acquisitions"), prev.get("assets"))
    out["acquisition_share"] = acq
    out["big_acquisition"] = bool(acq is not None and acq > 0.10)
    # Debt service and liquidity: can the company pay interest and roll over its short-term debt?
    ebit, interest = cur.get("ebit"), cur.get("interest_expense")
    out["interest_coverage"] = _div(ebit, interest) if interest and interest > 0 else None
    p_ebit, p_int = prev.get("ebit"), prev.get("interest_expense")
    out["interest_coverage_prev"] = _div(p_ebit, p_int) if p_int and p_int > 0 else None
    debt = (cur.get("long_term_debt") or 0) + (cur.get("short_term_debt") or 0)
    has_debt_data = cur.get("long_term_debt") is not None or cur.get("short_term_debt") is not None
    cash = cur.get("cash")
    ebitda = (ebit + (cur.get("depreciation") or 0)) if ebit is not None else None
    out["net_debt"] = (debt - cash) if has_debt_data and cash is not None else None
    if out["net_debt"] is not None and ebitda is not None:
        out["net_debt_to_ebitda"] = _div(out["net_debt"], ebitda) if ebitda > 0 else (99.0 if out["net_debt"] > 0 else None)
    else:
        out["net_debt_to_ebitda"] = None
    std = cur.get("short_term_debt")
    out["liquidity_gap"] = bool(std and cash is not None and std > cash + max(cfo or 0, 0) and std > 0.05 * (cur.get("assets") or 0))
    # Market signals (only where a market value is known; for now the SEC public float).
    mv, pmv = cur.get("market_value"), prev.get("market_value")
    out["market_value_change"] = _div(mv - pmv, pmv) if mv is not None and pmv else None
    out["debt_to_market_value"] = _div(debt, mv) if has_debt_data and mv else None
    prev_debt = (prev.get("long_term_debt") or 0) + (prev.get("short_term_debt") or 0)
    out["debt_growth"] = _div(debt - prev_debt, prev_debt) if prev_debt else None
    # Days from fiscal year end to publication of the annual report.
    try:
        from datetime import date
        out["days_to_publish"] = (date.fromisoformat(cur["available_from"][:10])
                                  - date.fromisoformat(cur["fiscal_year_end"][:10])).days
    except (KeyError, TypeError, ValueError):
        out["days_to_publish"] = None
    return out
