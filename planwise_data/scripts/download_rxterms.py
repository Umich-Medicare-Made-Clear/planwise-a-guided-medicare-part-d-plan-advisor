"""Save NLM RxTerms details for every catalog medication in reference.rxterms.

The cost engine prices a medication only when its structured strength and dose form are
known (medication_details() in intake_data.py). This script stores those details for every
medication in clean.drug_catalog, so the app and engine never need the network at run time.

    python scripts/download_rxterms.py                       # fetch what is missing
    python scripts/download_rxterms.py --from-dir FOLDER     # first load saved <rxcui>.json files

Saved files from the original handoff (data/reference/rxterms/) are always loaded first, keeping
their original retrieval time. Medications already in the table are skipped, so the script can be
stopped and rerun. Source: https://lhncbc.nlm.nih.gov/RxNav/APIs/RxTermsAPIs.html (public; NLM
asks for at most 20 requests per second per IP, and this script stays under that).
Close the app before running: DuckDB allows one writer at a time.
"""
import argparse
import datetime
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import duckdb
import requests

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "planwise.duckdb"
SAVED_FILES = ROOT / "data" / "reference" / "rxterms"
URL = "https://rxnav.nlm.nih.gov/REST/RxTerms/rxcui/{}/allinfo.json"
MAX_PER_SECOND = 8
WORKERS = 4

TABLE = """
CREATE SCHEMA IF NOT EXISTS reference;
CREATE TABLE IF NOT EXISTS reference.rxterms (
    rxcui VARCHAR PRIMARY KEY,
    has_details BOOLEAN,          -- false when RxTerms returned no rxtermsProperties
    full_name VARCHAR,
    full_generic_name VARCHAR,
    brand_name VARCHAR,
    display_name VARCHAR,
    strength VARCHAR,
    rxnorm_dose_form VARCHAR,
    route VARCHAR,
    term_type VARCHAR,
    suppress VARCHAR,
    source_url VARCHAR,
    retrieved_utc TIMESTAMPTZ,
    payload JSON                  -- unchanged API response, read by medication_details()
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
            return rxcui, {"source_url": url,
                           "retrieved_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                           "payload": response.json()}
        except (requests.RequestException, ValueError):
            if attempt < 3:
                time.sleep(2 ** attempt)
    return rxcui, None


def row(rxcui, record):
    props = record["payload"].get("rxtermsProperties") or {}
    return (rxcui, bool(props), props.get("fullName"), props.get("fullGenericName"), props.get("brandName"),
            props.get("displayName"), props.get("strength"), props.get("rxnormDoseForm"), props.get("route"),
            props.get("termType"), props.get("suppress"), record["source_url"], record["retrieved_utc"],
            json.dumps(record["payload"]))


def insert(con, rows):
    if rows:
        con.executemany("INSERT OR REPLACE INTO reference.rxterms VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)


def load_saved(con, folder, wanted):
    rows = []
    for path in sorted(Path(folder).glob("*.json")):
        if path.stem in wanted:
            rows.append(row(path.stem, json.loads(path.read_text())))
    insert(con, rows)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from-dir", type=Path, help="also load saved <rxcui>.json files from this folder")
    args = parser.parse_args()
    if not DB.exists():
        sys.exit(f"Database not found: {DB}. From the repository root run: python run.py data")

    with duckdb.connect(str(DB)) as con:
        con.execute(TABLE)
        catalog = {r[0] for r in con.execute("SELECT rxcui FROM clean.drug_catalog").fetchall()}
        loaded = load_saved(con, SAVED_FILES, catalog)
        if args.from_dir:
            # Previously saved files from the original handoff win over --from-dir copies.
            have = {r[0] for r in con.execute("SELECT rxcui FROM reference.rxterms").fetchall()}
            loaded += load_saved(con, args.from_dir, catalog - have)
        have = {r[0] for r in con.execute("SELECT rxcui FROM reference.rxterms").fetchall()}
        missing = sorted(catalog - have)
        print(f"{len(catalog)} catalog medications: {loaded} loaded from saved files, "
              f"{len(have)} in table, {len(missing)} to fetch", flush=True)

        failed, batch = [], []
        with ThreadPoolExecutor(WORKERS) as pool:
            futures = [pool.submit(fetch, rxcui) for rxcui in missing]
            for done, future in enumerate(as_completed(futures), 1):
                rxcui, record = future.result()
                if record is None:
                    failed.append(rxcui)
                else:
                    batch.append(row(rxcui, record))
                if len(batch) >= 250 or done == len(missing):
                    insert(con, batch)
                    batch = []
                    print(f"  {done}/{len(missing)} fetched, {len(failed)} failed", flush=True)

        total, details = con.execute(
            "SELECT count(*), count(*) FILTER (WHERE has_details) FROM reference.rxterms").fetchone()
        print(f"reference.rxterms: {total} medications, {details} with strength/form details")
    if failed:
        sys.exit(f"{len(failed)} requests failed; rerun to retry them.")


if __name__ == "__main__":
    main()
