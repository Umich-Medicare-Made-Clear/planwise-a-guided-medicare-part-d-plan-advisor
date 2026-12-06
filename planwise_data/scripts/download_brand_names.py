"""Fetch brand names for every generic (SCD) drug in clean.drug_catalog and save them to
reference.brand_names. The app search uses this for brands that aren't on the formularies.

    python scripts/download_brand_names.py

Uses RxNav related.json?tty=SBD, which gives the brand versions of a generic at the same
strength and form. One row per generic and brand pair. Generics with no brand get one row with brand_name null,
so reruns know they were already checked. Drugs already in the table are skipped.
NLM allows 20 requests/sec, we use 8. Close the app before running this.
"""
import datetime
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import duckdb
import requests

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "planwise.duckdb"
URL = "https://rxnav.nlm.nih.gov/REST/rxcui/{}/related.json?tty=SBD"
MAX_PER_SECOND = 8
WORKERS = 4

TABLE = """
CREATE SCHEMA IF NOT EXISTS reference;
CREATE TABLE IF NOT EXISTS reference.brand_names (
    rxcui VARCHAR,           -- generic (SCD) in clean.drug_catalog
    brand_name VARCHAR,      -- e.g. Lipitor, null if no brand
    brand_rxcui VARCHAR,     -- the brand product (SBD), may not be on our formularies
    brand_full_name VARCHAR,
    source_url VARCHAR,
    retrieved_utc TIMESTAMPTZ
);
"""

_lock = threading.Lock()
_last = [0.0]


def throttle():
    with _lock:
        wait = _last[0] + 1 / MAX_PER_SECOND - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()


def fetch(rxcui):
    url = URL.format(rxcui)
    for attempt in range(4):
        throttle()
        try:
            response = requests.get(url, timeout=30)
            if response.status_code == 429 or response.status_code >= 500:
                raise requests.HTTPError(f"HTTP {response.status_code}")
            response.raise_for_status()
            return rxcui, url, response.json()
        except (requests.RequestException, ValueError):
            if attempt < 3:
                time.sleep(2 ** attempt)
    return rxcui, url, None


def rows(rxcui, url, payload):
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    found = []
    for group in payload.get("relatedGroup", {}).get("conceptGroup", []):
        for concept in group.get("conceptProperties", []):
            brand = re.search(r"\[([^\]]+)\]$", concept["name"])  # "atorvastatin 20 MG Oral Tablet [Lipitor]"
            if brand:
                found.append((rxcui, brand[1], concept["rxcui"], concept["name"], url, now))
    return found or [(rxcui, None, None, None, url, now)]


def main():
    if not DB.exists():
        sys.exit(f"No database at {DB}. Run python run.py data from the repo root first.")

    with duckdb.connect(str(DB)) as con:
        con.execute(TABLE)
        generics = {r[0] for r in con.execute("SELECT rxcui FROM clean.drug_catalog WHERE tty = 'SCD'").fetchall()}
        have = {r[0] for r in con.execute("SELECT DISTINCT rxcui FROM reference.brand_names").fetchall()}
        missing = sorted(generics - have)
        print(f"{len(generics)} generic medications, {len(generics & have)} already checked, {len(missing)} to fetch",
              flush=True)

        failed, batch = [], []
        with ThreadPoolExecutor(WORKERS) as pool:
            futures = [pool.submit(fetch, rxcui) for rxcui in missing]
            for done, future in enumerate(as_completed(futures), 1):
                rxcui, url, payload = future.result()
                if payload is None:
                    failed.append(rxcui)
                else:
                    batch += rows(rxcui, url, payload)
                if len(batch) >= 250 or done == len(missing):
                    if batch:
                        con.executemany("INSERT INTO reference.brand_names VALUES (?,?,?,?,?,?)", batch)
                    batch = []
                    print(f"  {done}/{len(missing)} fetched, {len(failed)} failed", flush=True)

        checked, branded, names = con.execute("""SELECT count(DISTINCT rxcui),
            count(DISTINCT rxcui) FILTER (WHERE brand_name IS NOT NULL), count(DISTINCT brand_name)
            FROM reference.brand_names""").fetchone()
        print(f"reference.brand_names: {checked} generics checked, {branded} have a brand, {names} brand names")
    if failed:
        sys.exit(f"{len(failed)} requests failed, run again to retry them.")


if __name__ == "__main__":
    main()
