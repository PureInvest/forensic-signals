"""French annual financial reports (ESEF packages) from the AMF regulated-information feed."""
import os
import re
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(__file__))
from ixbrl import facts_from_package  # noqa: E402
from xbrl_json import fiscal_year_ends, row_for_year  # noqa: E402

API = "https://www.info-financiere.gouv.fr/api/explore/v2.0/catalog/datasets/flux-amf-new-prod/records"
CACHE_DIR = os.environ.get("AMF_CACHE_DIR", os.path.expanduser("~/cache/amf"))
ANNUAL = re.compile(r"(rapport financier annuel|document d.enregistrement universel|\bdeu\b|\burd\b|"
                    r"universal registration|annual financial report|esef)", re.I)
NOT_ANNUAL = re.compile(r"(semestriel|half|interim|mise à disposition|modalités|avis rectificatif)", re.I)


def _query(where, limit=100):
    params = {"limit": limit, "where": where,
              "select": "identificationsociete_iso_nom_soc,identificationsociete_iso_cd_lei,url_de_recuperation,"
                        "informationdeposee_inf_tit_inf,uin_dat_amf"}
    for attempt in range(4):
        try:
            r = requests.get(API, params=params, timeout=90)
            if r.status_code == 200:
                return [x["record"]["fields"] for x in r.json().get("records", [])]
        except requests.RequestException:
            pass
        time.sleep(3 * (attempt + 1))
    raise RuntimeError("AMF API failed")


def find_lei(name: str):
    rows = _query(f'identificationsociete_iso_nom_soc like "{name.upper()}*" and (url_de_recuperation like "*.zip" or url_de_recuperation like "*.xbri")', 100)
    rows = [r for r in rows if r.get("identificationsociete_iso_cd_lei")]
    if not rows:
        return None
    # Prefer the shortest matching company name: "TOTALENERGIES SE" over "TOTALENERGIES EP GABON".
    best = min(rows, key=lambda r: len(r["identificationsociete_iso_nom_soc"]))
    return best["identificationsociete_iso_cd_lei"], best["identificationsociete_iso_nom_soc"]


def annual_packages(lei: str) -> list[dict]:
    rows = _query(f'identificationsociete_iso_cd_lei="{lei}" and '
                  f'(url_de_recuperation like "*.zip" or url_de_recuperation like "*.xbri")')
    keep = [r for r in rows if ANNUAL.search(r.get("informationdeposee_inf_tit_inf") or "")
            and not NOT_ANNUAL.search(r.get("informationdeposee_inf_tit_inf") or "")]
    return sorted(keep, key=lambda r: r["uin_dat_amf"])


def _download(url: str, lei: str) -> bytes:
    path = os.path.join(CACHE_DIR, lei, url.rsplit("/", 1)[-1])
    if not os.path.exists(path):
        r = requests.get(url, timeout=600)
        r.raise_for_status()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(r.content)
    with open(path, "rb") as f:
        return f.read()


def annual_table(lei: str) -> list[dict]:
    rows = {}
    for pkg in annual_packages(lei):
        try:
            doc = facts_from_package(_download(pkg["url_de_recuperation"], lei))
        except Exception as e:
            print(f"{lei} {pkg['url_de_recuperation']}: {e}", file=sys.stderr)
            continue
        if not doc:
            continue
        ends = fiscal_year_ends(doc)
        if not ends:
            continue
        cur = row_for_year(doc, ends[-1])
        if cur.get("revenue") is None and cur.get("assets") is None:
            continue
        cur["available_from"] = pkg["uin_dat_amf"][:10]
        if cur["fiscal_year_end"] in rows and rows[cur["fiscal_year_end"]].get("available_from"):
            continue  # keep the first publication of each year
        rows[cur["fiscal_year_end"]] = cur
        if len(ends) > 1:
            prev = row_for_year(doc, ends[-2])
            prev["available_from"] = None
            rows.setdefault(prev["fiscal_year_end"], prev)
    return [rows[k] for k in sorted(rows)]
