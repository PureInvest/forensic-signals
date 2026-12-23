"""Minimal Inline XBRL (iXBRL) reader for ESEF report packages.

Turns the numeric facts of an .xhtml report into the same shape as xBRL-JSON,
so xbrl_json.py can map them to annual fields. Only what the forensic metrics
need is handled: ix:nonFraction facts, their contexts, units, scale and sign.
"""
import io
import re
import zipfile
from datetime import date, timedelta

from lxml import etree

IX = "http://www.xbrl.org/2013/inlineXBRL"
XBRLI = "http://www.xbrl.org/2003/instance"
XBRLDI = "http://xbrl.org/2006/xbrldi"


def _short_concept(qname: str, nsmap: dict) -> str:
    prefix, _, local = qname.partition(":")
    ns = nsmap.get(prefix, "")
    if "ifrs.org" in ns and "ifrs-full" in ns:
        return f"ifrs-full:{local}"
    return qname


def _day_after(s: str) -> str:
    return (date.fromisoformat(s.strip()[:10]) + timedelta(days=1)).isoformat() + "T00:00:00"


def _number(text: str, fmt: str):
    t = (text or "").strip()
    fmt = (fmt or "").lower()
    if "zero" in fmt or t in ("-", "—", "–", ""):
        return 0.0 if ("zero" in fmt or t in ("-", "—", "–")) else None
    comma_decimal = "comma" in fmt and "decimal" in fmt and "numcommadecimal" in fmt.replace("-", "")
    if comma_decimal:
        t = re.sub(r"[^\d,]", "", t).replace(",", ".")
    else:
        t = re.sub(r"[^\d.]", "", t)
    try:
        return float(t)
    except ValueError:
        return None


def facts_from_xhtml(data: bytes) -> dict:
    parser = etree.XMLParser(recover=True, huge_tree=True)
    root = etree.parse(io.BytesIO(data), parser).getroot()
    contexts = {}
    for c in root.iter(f"{{{XBRLI}}}context"):
        period = c.find(f"{{{XBRLI}}}period")
        inst = period.find(f"{{{XBRLI}}}instant")
        if inst is not None:
            p = _day_after(inst.text)
        else:
            sd, ed = period.find(f"{{{XBRLI}}}startDate"), period.find(f"{{{XBRLI}}}endDate")
            p = f"{sd.text.strip()[:10]}T00:00:00/{_day_after(ed.text)}"
        dims = {}
        for m in c.iter(f"{{{XBRLDI}}}explicitMember", f"{{{XBRLDI}}}typedMember"):
            dims[m.get("dimension")] = (m.text or "").strip()
        contexts[c.get("id")] = (p, dims)
    units = {}
    for u in root.iter(f"{{{XBRLI}}}unit"):
        measures = [m.text.strip() for m in u.iter(f"{{{XBRLI}}}measure")]
        if len(measures) == 1:
            units[u.get("id")] = measures[0].split(":")[-1]
    facts = {}
    for i, el in enumerate(root.iter(f"{{{IX}}}nonFraction")):
        ctx = contexts.get(el.get("contextRef"))
        cur = units.get(el.get("unitRef"))
        if not ctx or not cur or len(cur) != 3:
            continue
        val = _number("".join(el.itertext()), el.get("format"))
        if val is None:
            continue
        val *= 10 ** int(el.get("scale") or 0)
        if el.get("sign") == "-":
            val = -val
        period, dims = ctx
        d = {"concept": _short_concept(el.get("name", ""), el.nsmap), "period": period, "unit": f"iso4217:{cur}"}
        d.update(dims)
        facts[f"f{i}"] = {"value": repr(val), "dimensions": d}
    return {"facts": facts}


def facts_from_package(zip_bytes: bytes) -> dict | None:
    """Read the main report of an ESEF zip package. Returns None if the zip holds no iXBRL report."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        names = [n for n in z.namelist() if n.lower().endswith((".xhtml", ".html"))
                 and "/reports/" in n.replace("\\", "/").lower()]
        if not names:
            names = [n for n in z.namelist() if n.lower().endswith(".xhtml")]
        best, best_count = None, 0
        for n in names:
            doc = facts_from_xhtml(z.read(n))
            if len(doc["facts"]) > best_count:
                best, best_count = doc, len(doc["facts"])
        return best
