"""Download SEC EDGAR company facts (XBRL) with a local cache."""
import json
import os
import time
import requests

USER_AGENT = os.environ.get("SEC_USER_AGENT", "ForensicPrototype research@example.org")
CACHE_DIR = os.environ.get("SEC_CACHE_DIR", os.path.expanduser("~/cache/companyfacts"))
URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"


def company_facts(cik: int, refresh: bool = False) -> dict:
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = os.path.join(CACHE_DIR, f"CIK{int(cik):010d}.json")
    if os.path.exists(path) and not refresh:
        with open(path) as f:
            return json.load(f)
    for attempt in range(4):
        r = requests.get(URL.format(cik=int(cik)), headers={"User-Agent": USER_AGENT}, timeout=120)
        if r.status_code == 200:
            with open(path, "wb") as f:
                f.write(r.content)
            time.sleep(0.25)  # stay well under SEC's 10 requests/second
            return r.json()
        if r.status_code == 404:
            raise FileNotFoundError(f"No XBRL company facts for CIK {cik}")
        time.sleep(2 * (attempt + 1))
    r.raise_for_status()
