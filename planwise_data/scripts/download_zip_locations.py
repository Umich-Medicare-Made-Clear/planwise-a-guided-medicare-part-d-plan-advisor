"""Save the center point of every Michigan ZIP to reference.zip_locations, so the app can
find the pharmacies closest to someone's ZIP.

    python scripts/download_zip_locations.py

Uses the Census 2025 Gazetteer ZCTA file (about 1 MB). ZCTAs are the Census version of ZIP
codes, close enough for distance. ZIPs that are only PO boxes aren't in it. Michigan ZIPs
start with 48 or 49. The table gets rebuilt every run. Close the app before running this.
"""
import datetime
import io
import sys
import zipfile
from pathlib import Path

import duckdb
import requests

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "planwise.duckdb"
URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2025_Gazetteer/2025_Gaz_zcta_national.zip"


def main():
    if not DB.exists():
        sys.exit(f"No database at {DB}. Run python run.py data from the repo root first.")

    response = requests.get(URL, timeout=120)
    response.raise_for_status()
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        lines = archive.read(archive.namelist()[0]).decode("utf-8").splitlines()

    header = lines[0].split("|")
    zip_col, lat_col, lon_col = header.index("GEOID"), header.index("INTPTLAT"), header.index("INTPTLONG")
    rows = []
    for line in lines[1:]:
        fields = line.split("|")
        if fields[zip_col][:2] in ("48", "49"):
            rows.append((fields[zip_col], float(fields[lat_col]), float(fields[lon_col].strip()), URL, now))

    with duckdb.connect(str(DB)) as con:
        con.execute("CREATE SCHEMA IF NOT EXISTS reference")
        con.execute("""CREATE OR REPLACE TABLE reference.zip_locations (
            zip_code VARCHAR PRIMARY KEY, latitude DOUBLE, longitude DOUBLE,
            source_url VARCHAR, retrieved_utc TIMESTAMPTZ)""")
        con.executemany("INSERT INTO reference.zip_locations VALUES (?,?,?,?,?)", rows)
        missing = con.execute("""SELECT count(*) FROM reference.pharmacies p
            WHERE found AND zip_code NOT IN (SELECT zip_code FROM reference.zip_locations)""").fetchone()[0] \
            if con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='reference' "
                           "AND table_name='pharmacies'").fetchone()[0] else None
    print(f"reference.zip_locations: {len(rows)} Michigan ZIPs")
    if missing is not None:
        print(f"  {missing} pharmacies have a ZIP that isn't in the file")


if __name__ == "__main__":
    main()
