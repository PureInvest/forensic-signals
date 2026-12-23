"""UK annual financial reports from the FCA National Storage Mechanism (tagged ESEF/UKSEF filings)."""
import json
import os
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(__file__))
from xbrl_json import fiscal_year_ends, row_for_year  # noqa: E402

SEARCH = "https://api.data.fca.org.uk/search?index=nsm-search"
ARTEFACTS = "https://data.fca.org.uk/artefacts/"
CACHE_DIR = os.environ.get("FCA_CACHE_DIR", os.path.expanduser("~/cache/fca"))


def _search(criteria, keyword=None, size=100, start=0):
    body = {"from": start, "size": size, "sort": "publication_date", "sortorder": "asc", "keyword": keyword,
            "criteriaObj": {"criteria": criteria, "dateCriteria": []}}
    for attempt in range(4):
        try:
            r = requests.post(SEARCH, json=body, timeout=60)
            if r.status_code == 200:
                return r.json()["hits"]["hits"]
        except requests.RequestException:
            pass
        time.sleep(3 * (attempt + 1))
    raise RuntimeError("FCA NSM search failed")


def tagged_annual_reports(lei: str) -> list[dict]:
    hits = _search([{"name": "lei", "value": lei}, {"name": "tag_esef", "value": ["Tagged"]},
                    {"name": "latest_flag", "value": "Y"}])
    out = [h["_source"] for h in hits
           if h["_source"].get("json_link") and h["_source"].get("type") == "Annual Financial Report"]
    # One filing per period: keep the first published (as originally reported).
    by_period = {}
    for s in sorted(out, key=lambda s: s.get("publication_date", "")):
        by_period.setdefault(s.get("document_date"), s)
    return [by_period[k] for k in sorted(by_period)]


def find_lei(company: str) -> tuple[str, str] | None:
    hits = _search([{"name": "company", "value": company.lower()}, {"name": "tag_esef", "value": ["Tagged"]}], size=20)
    for h in hits:
        s = h["_source"]
        if s.get("lei") and s.get("json_link"):
            return s["lei"], s.get("company", "").rstrip(";")
    return None


def _doc(src: dict) -> dict:
    path = os.path.join(CACHE_DIR, src["lei"], f"{src['document_date']}.json")
    if not os.path.exists(path):
        r = requests.get(ARTEFACTS + src["json_link"], timeout=180)
        r.raise_for_status()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(r.content)
        time.sleep(0.5)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def annual_table(lei: str) -> list[dict]:
    """Rows sorted by year. Each filing gives its own year; the first filing also gives its comparative year."""
    rows = {}
    for i, src in enumerate(tagged_annual_reports(lei)):
        try:
            doc = _doc(src)
        except Exception as e:  # skip broken downloads, keep the rest
            print(f"{lei} {src.get('document_date')}: {e}", file=sys.stderr)
            continue
        ends = fiscal_year_ends(doc)
        if not ends:
            continue
        cur = row_for_year(doc, ends[-1])
        cur["available_from"] = src["publication_date"][:10]
        rows[cur["fiscal_year_end"]] = cur
        if len(ends) > 1:
            prev = row_for_year(doc, ends[-2])
            prev["available_from"] = None  # comparative only, not a signal of its own
            rows.setdefault(prev["fiscal_year_end"], prev)
    return [rows[k] for k in sorted(rows)]
