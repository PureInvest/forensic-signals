"""Što se dogodilo s tržišnom vrijednošću nakon signala (SAD).

Ishod je promjena "public floata" s naslovnice 10-K između sljedeća dva godišnja izvještaja,
dakle u razdoblju koje počinje nakon što je signal bio javan. Kompanija koja je otišla u stečaj
i više nije predala 10-K računa se kao gubitak od 100%.

Pokretanje: python3 analiza_ishoda.py [putanja do *_us_sve_ocjene.csv]
"""
import glob
import os
import sys
from datetime import date

import pandas as pd

THRESHOLD = 40


def outcomes(path):
    u = pd.read_csv(path).sort_values(["ticker", "fiscal_year_end"])
    bankrupt = u.event.fillna("").str.contains("tečaj")
    g = u.groupby("ticker")
    u["ishod"] = g.market_value_change.shift(-2)
    last = g.cumcount(ascending=False)
    u.loc[u.ishod.isna() & bankrupt & (last <= 1), "ishod"] = -1.0
    u["signal"] = u.risk_score >= THRESHOLD
    return u.dropna(subset=["ishod"])


def table(x):
    s = x.groupby("signal").ishod.agg(
        n="size", med="median",
        pad50=lambda v: (v < -0.5).mean(), rast=lambda v: (v > 0).mean())
    rows = []
    for flag, label in ((True, f"Ocjena {THRESHOLD}+ (signal)"), (False, f"Ocjena ispod {THRESHOLD}")):
        if flag in s.index:
            r = s.loc[flag]
            rows.append(f"| {label} | {int(r.n)} | {r.pad50:.1%} | {r.med:+.0%} | {r.rast:.0%} |")
    return ["| Skupina | Kompanija-godina | Pad tržišne vrijednosti veći od 50% | Medijan promjene | Udio s rastom |",
            "| --- | --- | --- | --- | --- |", *rows]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else sorted(glob.glob("izvjestaji/*_us_sve_ocjene.csv"))[-1]
    x = outcomes(path)
    ctl = x[x.group == "control"]
    lines = [f"# Što se dogodilo nakon signala: SAD ({date.today().isoformat()})", "",
             f"Izvor ocjena: `{os.path.basename(path)}`. Ishod je promjena tržišne vrijednosti dionica "
             "(public float iz 10-K) u godini nakon što je signal postao javan. Stečaj bez daljnjih izvještaja "
             "računa se kao gubitak od 100%.", "",
             "## Sve kompanije", "", *table(x), "",
             "## Samo kontrolna skupina (bez povijesnih slučajeva, koji su birani jer su propali)", "",
             *table(ctl), "",
             "## Kako čitati", "",
             "- Signal ne predviđa prosječan prinos: među signaliziranim kompanijama ima i brzorastućih "
             "dionica koje su nakon toga jako narasle (npr. Tesla, Netflix).",
             "- Signal višestruko povećava vjerojatnost sloma: pad veći od 50% puno je češći nakon signala.",
             "- Zato je najkorisniji kao filter rizika u portfelju: izbjegavanje ili smanjivanje pozicija sa "
             "signalom štiti od rijetkih, ali vrlo velikih gubitaka.", "",
             "## Ograničenja", "",
             "- Public float nije cijena: mijenja se i kad kompanija izda nove dionice ili kad insajderi prodaju.",
             "- Mali uzorak; kontrolna skupina sadrži i rizične kompanije (Carvana, Plug Power, Tesla u ranim godinama).",
             ]
    out = f"izvjestaji/{date.today().isoformat()}_us_ishod_signala.md"
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(out)


if __name__ == "__main__":
    main()
