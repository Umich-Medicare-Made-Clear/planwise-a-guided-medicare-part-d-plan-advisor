"""Save the CMS 2026 landscape rows for the Michigan stand-alone drug plans to
reference.plan_landscape.

    python scripts/download_landscape.py

The cost engine needs the drug benefit type to apply the $2,100 cap (basic and enhanced plans
count different amounts toward it). The file also has the Extra Help premium and star rating
for each plan. Downloads the CY2026 landscape zip (about 14 MB). The table gets rebuilt every
run. Close the app before running this.
"""
import csv
import datetime
import io
import sys
import zipfile
from decimal import Decimal
from pathlib import Path

import duckdb
import requests

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "planwise.duckdb"
URL = "https://www.cms.gov/files/zip/cy2026-landscape-202609.zip"


def money(text):
    # "$1,234.00", "($19.20)" for negative, blank
    text = text.strip().replace("$", "").replace(",", "")
    if not text:
        return None
    if text.startswith("("):
        return -Decimal(text.strip("()"))
    return Decimal(text)


def main():
    if not DB.exists():
        sys.exit(f"No database at {DB}. Run python run.py data from the repo root first.")

    response = requests.get(URL, timeout=300)
    response.raise_for_status()
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        name = next(n for n in archive.namelist() if n.endswith(".csv"))
        text = archive.read(name).decode("utf-8-sig", "replace")

    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        if r["State Territory Abbreviation"] != "MI" or r["Contract Category Type"] != "PDP":
            continue
        rows.append((r["Contract ID"].strip(), r["Plan ID"].strip().zfill(3), r["Segment ID"].strip().zfill(3),
                     r["Plan Name"].strip(), r["Drug Benefit Type"].strip(), r["Drug Benefit Category"].strip(),
                     money(r["Annual Part D Deductible Amount"]), money(r["Part D Basic Premium"]),
                     money(r["Part D Supplemental Premium"]), money(r["Part D Total Premium"]),
                     money(r["Low Income Premium Subsidy (LIPS) Amount"]),
                     money(r["Part D Low Income Beneficiary Premium Amount"]),
                     r["Part D Basic Premium At or Below Regional Benchmark"].strip(),
                     money(r["Part D Out-of-Pocket (OOP) Threshold"]),
                     r["Part D Summary Star Rating"].strip(), URL, now))

    with duckdb.connect(str(DB)) as con:
        con.execute("CREATE SCHEMA IF NOT EXISTS reference")
        con.execute("""CREATE OR REPLACE TABLE reference.plan_landscape (
            contract_id VARCHAR, plan_id VARCHAR, segment_id VARCHAR, plan_name VARCHAR,
            drug_benefit_type VARCHAR,       -- Enhanced Alternative, Basic Alternative, Actuarially Equivalent Standard
            drug_benefit_category VARCHAR,   -- Enhanced or Basic
            deductible DECIMAL(10,2), basic_premium DECIMAL(10,2), supplemental_premium DECIMAL(10,2),
            total_premium DECIMAL(10,2),
            lis_premium_subsidy DECIMAL(10,2),  -- what Extra Help pays toward the premium
            lis_premium DECIMAL(10,2),          -- monthly premium with full Extra Help
            below_lis_benchmark VARCHAR, oop_threshold DECIMAL(10,2), star_rating VARCHAR,
            source_url VARCHAR, retrieved_utc TIMESTAMPTZ,
            PRIMARY KEY (contract_id, plan_id, segment_id))""")
        con.executemany("INSERT INTO reference.plan_landscape VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        # every plan we price should have a benefit type, and the premium and deductible should match
        missing = con.execute("""SELECT p.plan_name FROM clean.plans p LEFT JOIN reference.plan_landscape l
            USING (contract_id, plan_id, segment_id) WHERE l.drug_benefit_type IS NULL""").fetchall()
        differ = con.execute("""SELECT p.plan_name FROM clean.plans p JOIN reference.plan_landscape l
            USING (contract_id, plan_id, segment_id)
            WHERE p.premium <> l.total_premium OR p.deductible <> l.deductible""").fetchall()
    print(f"reference.plan_landscape: {len(rows)} Michigan stand-alone drug plans")
    if missing:
        sys.exit(f"No landscape row for: {', '.join(m[0] for m in missing)}")
    if differ:
        print(f"  premium or deductible differs from clean.plans for: {', '.join(d[0] for d in differ)}")


if __name__ == "__main__":
    main()
