"""Dutch annual financial reports (ESEF packages) from the AFM register of financial reporting."""
import html
import os
import re
import sys
import time
from datetime import date

import requests

sys.path.insert(0, os.path.dirname(__file__))
from ixbrl import facts_from_package  # noqa: E402
from xbrl_json import fiscal_year_ends, row_for_year  # noqa: E402

BASE = "https://www.afm.nl"
LIST = BASE + "/en/sector/registers/meldingenregisters/financiele-verslaggeving"
CACHE_DIR = os.environ.get("AFM_CACHE_DIR", os.path.expanduser("~/cache/afm"))
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "mrt": 3, "apr": 4, "may": 5, "mei": 5, "jun": 6, "jul": 7,
          "aug": 8, "sep": 9, "oct": 10, "okt": 10, "nov": 11, "dec": 12}


def _get(url, params=None):
    for attempt in range(4):
        try:
            r = requests.get(url, params=params, timeout=300)
            if r.status_code == 200:
                return r
        except requests.RequestException:
            pass
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"AFM request failed: {url}")


def _date(s):
    d, m, y = s.split()
    return date(int(y), MONTHS[m.lower()[:3]], int(d)).isoformat()


def search(keyword: str) -> list[dict]:
    page = _get(LIST, {"KeyWords": keyword}).text
    out = []
    for row in re.findall(r'<tr class="jq_registers_register-paged-list_results_tr">(.*?)</tr>', page, re.S):
        cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td>(.*?)</td>", row, re.S)]
        m = re.search(r"details\?id=([A-Za-z0-9-]+)", row)
        if m and len(cells) == 4:
            out.append({"id": m.group(1), "filed": _date(cells[0]), "issuer": cells[1], "year": cells[2],
                        "type": cells[3]})
    return out


def find_lei(name: str):
    """AFM lists no LEI; the issuer name is the key."""
    rows = [r for r in search(name) if r["issuer"].lower().startswith(name.lower())]
    if not rows:
        return None
    issuer = min((r["issuer"] for r in rows), key=len)
    return issuer, issuer


def _package(detail_id: str, issuer: str) -> bytes | None:
    safe = re.sub(r"[^A-Za-z0-9]+", "_", issuer)
    path = os.path.join(CACHE_DIR, safe, f"{detail_id}.zip")
    if os.path.exists(path):
        with open(path, "rb") as f:
            return f.read()
    page = _get(f"{LIST}/details", {"id": detail_id}).text
    links = [(html.unescape(h), re.sub(r"<[^>]+>", "", t).strip())
             for h, t in re.findall(r'href="(/downloadregisterfile[^"]+)"[^>]*>(.*?)</a>', page, re.S)]
    # ESEF packages are .zip; newer XBRL report packages use .xbri (also a zip).
    zips = [h for h, t in links if t.lower().endswith((".zip", ".xbri"))]
    if not zips:
        return None
    data = _get(BASE + zips[0]).content
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    time.sleep(1)
    return data


def annual_table(issuer: str) -> list[dict]:
    filings = [r for r in search(issuer) if r["issuer"] == issuer and r["type"].lower().startswith("jaarlijkse")
               and r["year"].isdigit() and int(r["year"]) >= 2020]
    rows = {}
    for f in sorted(filings, key=lambda r: r["filed"]):
        try:
            data = _package(f["id"], issuer)
            doc = facts_from_package(data) if data else None
        except Exception as e:
            print(f"{issuer} {f['id']}: {e}", file=sys.stderr)
            continue
        if not doc:
            continue
        ends = fiscal_year_ends(doc)
        if not ends:
            continue
        cur = row_for_year(doc, ends[-1])
        cur["available_from"] = f["filed"]
        if cur["fiscal_year_end"] in rows and rows[cur["fiscal_year_end"]].get("available_from"):
            continue
        rows[cur["fiscal_year_end"]] = cur
        if len(ends) > 1:
            prev = row_for_year(doc, ends[-2])
            prev["available_from"] = None
            rows.setdefault(prev["fiscal_year_end"], prev)
    return [rows[k] for k in sorted(rows)]
