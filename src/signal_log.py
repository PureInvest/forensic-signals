"""Append-only signal log with a hash chain.

Every entry stores the hash of the entry before it, so changing or deleting any
past signal breaks every hash after it. Publishing the latest hash somewhere
public (for example once a day) proves the log existed in that form on that date.
That is what makes the track record credible to buyers.
"""
import hashlib
import json
import os
from datetime import datetime, timezone

# 0.1: 2026-12-21 (SAD) i 2026-12-23 (SAD, UK, FR, NL; od 23.12. uključen signal kašnjenja izvještaja).
# Povećati broj pri svakoj promjeni pravila ocjenjivanja.
# 0.3: 2026-12-30, dodani signali duga, kamata i likvidnosti, za SAD i tržišna vrijednost (public float).
MODEL_VERSION = "0.3"


def _hash(entry: dict) -> str:
    body = json.dumps(entry, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def last_hash(path: str) -> str:
    if not os.path.exists(path):
        return "0" * 64
    last = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                last = json.loads(line)
    return last["hash"] if last else "0" * 64


def append(path: str, signals: list[dict]) -> str:
    prev = last_hash(path)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(path, "a", encoding="utf-8") as f:
        for s in signals:
            entry = {"logged_at": now, "model_version": MODEL_VERSION, **s, "prev_hash": prev}
            entry["hash"] = _hash(entry)
            f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
            prev = entry["hash"]
    return prev


def verify(path: str) -> bool:
    prev = "0" * 64
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            e = json.loads(line)
            h = e.pop("hash")
            if e["prev_hash"] != prev or _hash(e) != h:
                return False
            prev = h
    return True
