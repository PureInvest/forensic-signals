"""Turn metrics into a 0-100 risk score with plain-language reasons (Croatian).

Weights and thresholds are a first draft for Marko to tune; they are not fitted to data.
"""

def _stressed(m: dict) -> bool:
    cov = m.get("interest_coverage")
    return bool(m["loss_and_cfo_negative"] or (cov is not None and cov < 1.5))


RULES = [
    # (points, test, reason)
    (25, lambda m: m["beneish_m"] > -1.78 and m["beneish_missing"] <= 2,
     "Beneish M-score {beneish_m:.2f} je iznad praga -1,78 (moguća manipulacija dobiti)"),
    (12, lambda m: -2.22 < m["beneish_m"] <= -1.78 and m["beneish_missing"] <= 2,
     "Beneish M-score {beneish_m:.2f} je u sivoj zoni (-2,22 do -1,78)"),
    (15, lambda m: m["accruals"] is not None and m["accruals"] > 0.10,
     "Obračunske stavke {accruals:.1%} imovine: dobit znatno veća od novčanog toka"),
    (7, lambda m: m["accruals"] is not None and 0.05 < m["accruals"] <= 0.10,
     "Povišene obračunske stavke ({accruals:.1%} imovine)"),
    (20, lambda m: m["ni_positive_cfo_negative"],
     "Dobit je pozitivna, a operativni novčani tok negativan"),
    (12, lambda m: not m["ni_positive_cfo_negative"] and m["cfo_to_ni"] is not None and m["cfo_to_ni"] < 0.5,
     "Samo {cfo_to_ni:.0%} dobiti pretvoreno je u operativni novac"),
    # Buybacks can push Z'' below 1.1 at healthy companies, but they do not shrink operating profit.
    # So a low Z'' together with a loss or weak interest cover is treated as real distress.
    (20, lambda m: m["altman_z2"] is not None and m["altman_z2"] < 1.1 and _stressed(m),
     "Altman Z'' {altman_z2:.2f} je u zoni financijskog stresa (ispod 1,1), uz gubitak ili slabo pokriće kamata"),
    (10, lambda m: m["altman_z2"] is not None and m["altman_z2"] < 1.1 and not _stressed(m),
     "Altman Z'' {altman_z2:.2f} je ispod 1,1 (provjeriti: kod kompanija s velikim otkupom dionica često je lažna uzbuna)"),
    (4, lambda m: m["altman_z2"] is not None and 1.1 <= m["altman_z2"] < 2.6,
     "Altman Z'' {altman_z2:.2f} je u sivoj zoni (1,1 do 2,6)"),
    (15, lambda m: m["loss_and_cfo_negative"],
     "Kompanija je u gubitku i troši novac iz poslovanja (negativan operativni novčani tok)"),
    (10, lambda m: m["dso_change"] is not None and m["dso_change"] > 0.20,
     "Dani naplate potraživanja porasli su {dso_change:.0%} u godinu dana"),
    (5, lambda m: m["dio_change"] is not None and m["dio_change"] > 0.20,
     "Dani vezivanja zaliha porasli su {dio_change:.0%} u godinu dana"),
    (15, lambda m: m["days_to_publish"] is not None and m["days_to_publish"] > 130,
     "Godišnji izvještaj objavljen tek {days_to_publish} dana nakon kraja godine (kašnjenje)"),
    (10, lambda m: m["interest_coverage"] is not None and m["interest_coverage"] < 1.0,
     "Poslovna dobit ne pokriva kamate (pokriće {interest_coverage:.1f}x)"),
    (5, lambda m: m["interest_coverage"] is not None and 1.0 <= m["interest_coverage"] < 1.5,
     "Slabo pokriće kamata ({interest_coverage:.1f}x)"),
    # One bad year is often a write-down; two in a row means the debt is too heavy for the business.
    (10, lambda m: m["interest_coverage"] is not None and m["interest_coverage"] < 1.5
         and m["interest_coverage_prev"] is not None and m["interest_coverage_prev"] < 1.5,
     "Pokriće kamata slabo je drugu godinu zaredom (prošle godine {interest_coverage_prev:.1f}x)"),
    # Negative EBITDA (stored as 99) already trips the interest-cover rule; count that weakness once.
    (15, lambda m: m["net_debt_to_ebitda"] is not None and m["net_debt_to_ebitda"] > 6
         and not (m["net_debt_to_ebitda"] == 99.0 and m["interest_coverage"] is not None
                  and m["interest_coverage"] < 1.0),
     "Neto dug je vrlo visok u odnosu na EBITDA (više od 6x ili negativna EBITDA)"),
    (7, lambda m: m["net_debt_to_ebitda"] is not None and 4 < m["net_debt_to_ebitda"] <= 6,
     "Visok neto dug ({net_debt_to_ebitda:.1f}x EBITDA)"),
    (10, lambda m: m["liquidity_gap"],
     "Kratkoročni dug veći je od gotovine i operativnog novčanog toka (rizik refinanciranja)"),
    (10, lambda m: m["market_value_change"] is not None and m["market_value_change"] < -0.5,
     "Tržišna vrijednost dionica pala je {market_value_change:.0%} u godinu dana"),
    # Public float leaves out insiders' shares, so the bar is set high (debt above twice the float).
    (10, lambda m: m["debt_to_market_value"] is not None and m["debt_to_market_value"] > 2,
     "Dug je {debt_to_market_value:.1f} puta veći od tržišne vrijednosti dionica"),
    (5, lambda m: m["sales_growth"] is not None and m["sales_growth"] > 1.5,
     "Prihodi narasli {sales_growth:.1f} puta: brzi rast povećava pritisak na brojke"),
]


NOTES = [
    (lambda m: m["big_acquisition"],
     "Napomena: velika akvizicija ove godine ({acquisition_share:.0%} imovine), pokazatelji mogu biti iskrivljeni"),
]


def score(metrics: dict):
    points, reasons = 0, []
    for pts, test, text in RULES:
        try:
            hit = test(metrics)
        except (TypeError, KeyError):
            hit = False
        if hit:
            points += pts
            reasons.append(text.format(**metrics))
    for test, text in NOTES:
        try:
            if test(metrics):
                reasons.append(text.format(**metrics))
        except (TypeError, KeyError):
            pass
    return min(points, 100), reasons
