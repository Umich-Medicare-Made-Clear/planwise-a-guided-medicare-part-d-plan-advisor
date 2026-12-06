"""Look up every Michigan retail pharmacy in our plans' networks in the NPPES registry and
save them to reference.pharmacies.

    python scripts/download_pharmacies.py

The network files only have a pharmacy number and ZIP. The number is "10" + the NPI, so we
look up each NPI to get the name, street address and phone. other_names has the doing
business as names (the registry name is often the legal one, like WOODWARD DETROIT CVS, L.L.C.
for a CVS PHARMACY #08136).

Pharmacies the registry doesn't have, or that have no Michigan location address, are saved
with found = false so reruns skip them. Close the app before running this.
"""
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
URL = "https://npiregistry.cms.hhs.gov/api/?version=2.1&number={}"
MAX_PER_SECOND = 5
WORKERS = 4

TABLE = """
CREATE SCHEMA IF NOT EXISTS reference;
CREATE TABLE IF NOT EXISTS reference.pharmacies (
    pharmacy_number VARCHAR PRIMARY KEY,  -- same as clean.pharmacy_network
    npi VARCHAR,
    found BOOLEAN,              -- false if NPPES had no record with a Michigan location
    organization_name VARCHAR,
    other_names VARCHAR[],      -- doing business as names
    address VARCHAR,
    address_2 VARCHAR,
    city VARCHAR,
    state VARCHAR,
    zip_code VARCHAR,           -- 5 digit
    postal_code VARCHAR,        -- as NPPES has it, sometimes 9 digit
    phone VARCHAR,
    nppes_status VARCHAR,
    network_zip VARCHAR,        -- zip in the CMS network file
    source_url VARCHAR,
    retrieved_utc TIMESTAMPTZ,
    payload JSON
);
"""

# in-area retail pharmacies in any of our 12 plans
NETWORK = """
SELECT pharmacy_number, min(pharmacy_zipcode) AS network_zip
FROM clean.pharmacy_network
WHERE pharmacy_retail = 'Y' AND in_area_flag = 1
GROUP BY pharmacy_number
"""

_lock = threading.Lock()
_last = [0.0]


def throttle():
    with _lock:
        wait = _last[0] + 1 / MAX_PER_SECOND - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()


def fetch(npi):
    url = URL.format(npi)
    for attempt in range(4):
        throttle()
        try:
            response = requests.get(url, timeout=30)
            if response.status_code == 429 or response.status_code >= 500:
                raise requests.HTTPError(f"HTTP {response.status_code}")
            response.raise_for_status()
            return npi, url, response.json()
        except (requests.RequestException, ValueError):
            if attempt < 3:
                time.sleep(2 ** attempt)
    return npi, url, None


def row(number, network_zip, url, payload):
    npi = number[2:]
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    result = next((r for r in payload.get("results", []) if str(r.get("number")) == npi), None)
    location = None
    if result:
        location = next((a for a in result.get("addresses", [])
                         if a.get("address_purpose") == "LOCATION" and a.get("state") == "MI"), None)
    if not location:
        return (number, npi, False, None, [], None, None, None, None, None, None, None, None,
                network_zip, url, now, json.dumps(payload))
    basic = result.get("basic", {})
    other = [o["organization_name"] for o in result.get("other_names", []) if o.get("organization_name")]
    postal = location.get("postal_code") or ""
    return (number, npi, True, basic.get("organization_name"), other, location.get("address_1"),
            location.get("address_2") or None, location.get("city"), location.get("state"), postal[:5], postal,
            location.get("telephone_number"), basic.get("status"), network_zip, url, now, json.dumps(payload))


def main():
    if not DB.exists():
        sys.exit(f"No database at {DB}. Run python run.py data from the repo root first.")

    with duckdb.connect(str(DB)) as con:
        con.execute(TABLE)
        network = dict(con.execute(NETWORK).fetchall())
        have = {r[0] for r in con.execute("SELECT pharmacy_number FROM reference.pharmacies").fetchall()}
        missing = sorted(set(network) - have)
        print(f"{len(network)} Michigan network pharmacies, {len(have)} already saved, {len(missing)} to fetch",
              flush=True)

        failed, batch = [], []
        with ThreadPoolExecutor(WORKERS) as pool:
            futures = {pool.submit(fetch, number[2:]): number for number in missing}
            for done, future in enumerate(as_completed(futures), 1):
                number = futures[future]
                _, url, payload = future.result()
                if payload is None:
                    failed.append(number)
                else:
                    batch.append(row(number, network[number], url, payload))
                if len(batch) >= 250 or done == len(missing):
                    if batch:
                        con.executemany("INSERT OR REPLACE INTO reference.pharmacies VALUES "
                                        "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", batch)
                    batch = []
                    print(f"  {done}/{len(missing)} fetched, {len(failed)} failed", flush=True)

        total, found, active = con.execute("""SELECT count(*), count(*) FILTER (WHERE found),
            count(*) FILTER (WHERE found AND nppes_status = 'A') FROM reference.pharmacies""").fetchone()
        print(f"reference.pharmacies: {total} pharmacies, {found} found in NPPES, {active} active")
    if failed:
        sys.exit(f"{len(failed)} requests failed, run again to retry them.")


if __name__ == "__main__":
    main()
