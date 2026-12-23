"""Turn metrics into a 0-100 risk score with plain-language reasons (Croatian).

Weights and thresholds are a first draft for Marko to tune; they are not fitted to data.
"""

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
    (20, lambda m: m["altman_z2"] is not None and m["altman_z2"] < 1.1 and m["loss_and_cfo_negative"],
     "Altman Z'' {altman_z2:.2f} je u zoni financijskog stresa (ispod 1,1), uz gubitak"),
    (10, lambda m: m["altman_z2"] is not None and m["altman_z2"] < 1.1 and not m["loss_and_cfo_negative"],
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
