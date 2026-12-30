"""Run the prototype: score the universe, test on historical cases, log current signals, write a report.

Usage: python3 run.py
"""
import os
import sys
from datetime import date

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "src"))
from pipeline import build  # noqa: E402
import signal_log  # noqa: E402

# Signals go into the permanent log only with --log, so test runs leave it untouched.
WRITE_LOG = "--log" in sys.argv

THRESHOLD = 40
MANIPULATION = {"KHC", "UAA", "MDXG", "BHC", "GE", "SMCI", "CGI"}


def backtest(df):
    cs = df[df.group == "case"].copy()
    cs["ey"] = cs.event_year.astype(int)
    pre = cs[(cs.avail_year < cs.ey) & (cs.avail_year >= cs.ey - 3)]
    best = pre.sort_values("risk_score").groupby("ticker").tail(1).set_index("ticker")
    ctl = df[df.group == "control"].sort_values("fiscal_year_end")
    windows = []
    for _, g in ctl.groupby("ticker"):
        s = g.risk_score.values
        windows += [s[i:i + 3].max() >= THRESHOLD for i in range(len(s) - 2)]
    return best, float(np.mean(windows))


def main():
    df = pd.DataFrame(build(os.path.join(HERE, "config", "universe.csv")))
    df["avail_year"] = df.available_from.str[:4].astype(int)
    today = date.today().isoformat()
    df.to_csv(os.path.join(HERE, "izvjestaji", f"{today}_us_sve_ocjene.csv"), index=False)

    best, ctl_rate = backtest(df)
    # Current signals: the latest year of every company whose report came out in the last 15 months.
    latest = df.sort_values("fiscal_year_end").groupby("ticker").tail(1)
    cutoff = (pd.Timestamp(today) - pd.DateOffset(months=15)).date().isoformat()
    current = latest[latest.available_from >= cutoff].sort_values("risk_score", ascending=False)
    log_path = os.path.join(HERE, "signali", "dnevnik_signala.jsonl")
    entries = [{"market": "US", **{k: r[k] for k in ("ticker", "name", "fiscal_year_end", "available_from",
                                                      "risk_score", "reasons")}}
               for _, r in current.iterrows()]
    head = signal_log.append(log_path, entries) if WRITE_LOG else signal_log.last_hash(log_path)
    assert signal_log.verify(log_path)

    lines = [f"# Prototip {signal_log.MODEL_VERSION}: SAD ({today})", "",
             "## Test na povijesnim slučajevima", "",
             f"Za svaki slučaj gledamo najvišu ocjenu iz izvještaja objavljenih u 3 godine prije događaja. Prag za upozorenje je {THRESHOLD}.", "",
             "| Kompanija | Događaj | Najviša ocjena prije događaja | Izvještaj objavljen | Upozorenje | Glavni razlozi |",
             "| --- | --- | --- | --- | --- | --- |"]
    for t, r in best.sort_values("risk_score", ascending=False).iterrows():
        flag = "DA" if r.risk_score >= THRESHOLD else "ne"
        lines.append(f"| {r['name']} | {r.event_year}: {r.event} | {r.risk_score} | {r.available_from} | {flag} | {r.reasons or '-'} |")
    man = [t for t in best.index if t in MANIPULATION]
    man_hit = sum(best.loc[t, "risk_score"] >= THRESHOLD for t in man)
    oth = [t for t in best.index if t not in MANIPULATION]
    oth_hit = sum(best.loc[t, "risk_score"] >= THRESHOLD for t in oth)
    lines += ["", f"- Računovodstvene manipulacije: upozorenje za {man_hit} od {len(man)} slučajeva.",
              f"- Stečajevi: upozorenje za {oth_hit} od {len(oth)} slučajeva.",
              f"- Kontrolna skupina (velike stabilne kompanije): upozorenje u {ctl_rate:.0%} trogodišnjih razdoblja (lažne uzbune).", "",
              "## Trenutni signali (zadnji godišnji izvještaji)", "",
              "| Kompanija | Fiskalna godina | Objavljeno | Ocjena | Razlozi |", "| --- | --- | --- | --- | --- |"]
    for _, r in current.head(20).iterrows():
        lines.append(f"| {r['name']} | {r.fiscal_year_end} | {r.available_from} | {r.risk_score} | {r.reasons or '-'} |")
    lines += ["", f"Signali su upisani u dnevnik `signali/dnevnik_signala.jsonl`. Zadnji hash lanca: `{head}`."]
    path = os.path.join(HERE, "izvjestaji", f"{today}_us_izvjestaj.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(path)


if __name__ == "__main__":
    main()
