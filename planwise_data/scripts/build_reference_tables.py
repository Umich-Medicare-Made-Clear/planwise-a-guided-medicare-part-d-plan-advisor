"""Load the reference json files into the database so the app and cost engine can read them.

    python scripts/build_reference_tables.py

Run after build_database.py and the download_*.py scripts. Tables get rebuilt every run.

reference.pharmacy_verified - from data/reference/pharmacy_verified.json
reference.dispensing_fee_classifications - from data/reference/dispensing_fee_classifications.json
reference.sources - where each dataset came from (url, version, download date)

We keep editing the json files (the pharmacy scripts write pharmacy_verified.json),
then rerun this. Close the app before running.
"""
import json
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "planwise.duckdb"
REF = ROOT / "data" / "reference"
EVIDENCE = ROOT / "evidence"


def load_pharmacy_verified(con):
    con.execute("""CREATE OR REPLACE TABLE reference.pharmacy_verified (
        location_id VARCHAR PRIMARY KEY, pharmacy_number VARCHAR, npi VARCHAR, organization_name VARCHAR,
        address VARCHAR, city VARCHAR, state VARCHAR, zip_code VARCHAR, source_network_zip VARCHAR,
        location_name VARCHAR, verified_aliases VARCHAR[], source_url VARCHAR, retrieved_utc TIMESTAMPTZ)""")
    rows = json.loads((REF / "pharmacy_verified.json").read_text(encoding="utf-8"))
    con.executemany("INSERT INTO reference.pharmacy_verified VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        (p["location_id"], p["pharmacy_number"], p["npi"], p["organization_name"], p["address"], p["city"],
         p["state"], p["zip_code"], p["source_network_zip"], p["location_name"], p.get("verified_aliases", []),
         p.get("source_url"), p.get("retrieved_utc")) for p in rows])
    return len(rows)


def load_fee_classifications(con):
    con.execute("""CREATE OR REPLACE TABLE reference.dispensing_fee_classifications (
        ndc VARCHAR PRIMARY KEY, rxcui VARCHAR, fee_class VARCHAR, basis VARCHAR)""")
    rows = json.loads((REF / "dispensing_fee_classifications.json").read_text(encoding="utf-8"))
    con.executemany("INSERT INTO reference.dispensing_fee_classifications VALUES (?,?,?,?)",
                    [(ndc, r["rxcui"], r["fee_class"], r["basis"]) for ndc, r in rows.items()])
    return len(rows)


def build_sources(con):
    con.execute("""CREATE OR REPLACE TABLE reference.sources (
        source VARCHAR PRIMARY KEY, description VARCHAR, url VARCHAR, version VARCHAR,
        retrieved_from TIMESTAMPTZ, retrieved_to TIMESTAMPTZ, records BIGINT, used_for VARCHAR)""")
    rows = []

    cms = json.loads((EVIDENCE / "download_manifest.json").read_text(encoding="utf-8"))
    rows.append(("cms_part_d_quarterly_files",
                 "CMS Prescription Drug Plan Formulary, Pharmacy Network and Pricing Information files",
                 cms[0]["source_url"], f"plan year {cms[0]['plan_year']}, {cms[0]['release']} release",
                 min(f["verified_utc"] for f in cms), max(f["verified_utc"] for f in cms), len(cms),
                 "raw.* and clean.* tables, files listed in evidence/download_manifest.json"))

    manifest = {m["file"]: m for m in json.loads((EVIDENCE / "reference_manifest.json").read_text(encoding="utf-8"))}
    products = manifest["rxnorm_products.json"]
    version = json.loads((REF / "rxnorm_version.json").read_text(encoding="utf-8"))
    rows.append(("nlm_rxnorm_catalog", "NLM RxNorm product names (SCD, SBD, GPCK, BPCK)", products["url"],
                 version["version"], products["retrieved_utc"], products["retrieved_utc"],
                 con.execute("SELECT count(*) FROM clean.drug_catalog").fetchone()[0], "clean.drug_catalog"))

    if con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='reference' "
                   "AND table_name='rxterms'").fetchone()[0]:
        first, last, count = con.execute(
            "SELECT min(retrieved_utc)::VARCHAR, max(retrieved_utc)::VARCHAR, count(*) FROM reference.rxterms").fetchone()
        rows.append(("nlm_rxterms", "NLM RxTerms strength and dose form per medication",
                     "https://rxnav.nlm.nih.gov/REST/RxTerms/rxcui/{rxcui}/allinfo.json", None,
                     first, last, count, "reference.rxterms"))

    if con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='reference' "
                   "AND table_name='brand_names'").fetchone()[0]:
        first, last, count = con.execute(
            "SELECT min(retrieved_utc)::VARCHAR, max(retrieved_utc)::VARCHAR, count(*) FROM reference.brand_names").fetchone()
        rows.append(("nlm_rxnorm_brand_names", "NLM RxNorm brand versions (SBD) of each generic in the catalog",
                     "https://rxnav.nlm.nih.gov/REST/rxcui/{rxcui}/related.json?tty=SBD", None,
                     first, last, count, "reference.brand_names, brand search in the app"))

    if con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='reference' "
                   "AND table_name='pharmacies'").fetchone()[0]:
        first, last, count = con.execute(
            "SELECT min(retrieved_utc)::VARCHAR, max(retrieved_utc)::VARCHAR, count(*) FROM reference.pharmacies").fetchone()
        rows.append(("nppes_network_pharmacies", "NPPES registry lookups for every Michigan retail pharmacy in the plans' networks",
                     "https://npiregistry.cms.hhs.gov/api/?version=2.1&number={npi}", None, first, last, count,
                     "reference.pharmacies, pharmacy search in the app"))

    if con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='reference' "
                   "AND table_name='zip_locations'").fetchone()[0]:
        url, first, last, count = con.execute("SELECT min(source_url), min(retrieved_utc)::VARCHAR, "
                                              "max(retrieved_utc)::VARCHAR, count(*) FROM reference.zip_locations").fetchone()
        rows.append(("census_zcta_gazetteer", "Census Gazetteer ZIP code tabulation areas, center point of each Michigan ZIP",
                     url, "2025", first, last, count, "reference.zip_locations, closest pharmacy"))

    if con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='reference' "
                   "AND table_name='plan_landscape'").fetchone()[0]:
        url, first, last, count = con.execute("SELECT min(source_url), min(retrieved_utc)::VARCHAR, "
                                              "max(retrieved_utc)::VARCHAR, count(*) FROM reference.plan_landscape").fetchone()
        rows.append(("cms_pdp_landscape", "CMS plan landscape file, benefit type, Extra Help premium and star rating per plan",
                     url, "CY2026 (202609)", first, last, count, "reference.plan_landscape, $2,100 cap in the cost engine"))

    first, last, count = con.execute(
        "SELECT min(retrieved_utc)::VARCHAR, max(retrieved_utc)::VARCHAR, count(*) FROM reference.pharmacy_verified").fetchone()
    rows.append(("nppes_verified_pharmacies", "NPPES registry lookups for verified pharmacy locations",
                 "https://npiregistry.cms.hhs.gov/api/?version=2.1", None, first, last, count,
                 "reference.pharmacy_verified, raw responses in data/reference/weekend/"))

    con.executemany("INSERT INTO reference.sources VALUES (?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def main():
    if not DB.exists():
        sys.exit(f"No database at {DB}. Run python run.py data from the repo root first.")
    with duckdb.connect(str(DB)) as con:
        con.execute("CREATE SCHEMA IF NOT EXISTS reference")
        print(f"reference.pharmacy_verified: {load_pharmacy_verified(con)} rows")
        print(f"reference.dispensing_fee_classifications: {load_fee_classifications(con)} rows")
        print(f"reference.sources: {build_sources(con)} rows")


if __name__ == "__main__":
    main()
