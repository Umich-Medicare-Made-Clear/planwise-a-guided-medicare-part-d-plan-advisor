# Made with assistance from GitHub Copilot/Claude Sonnet 5.5.
import csv
from pathlib import Path

import streamlit as st

CSV_PATH = Path(__file__).resolve().parents[1] / "pharmacy_directory.csv"

# NOTICE
# The pharmacy list comes from a static file 
# (streamlitapp/pharmacy_directory.csv). Any changes to the pharmacy 
# directory require an updated file.


@st.cache_data(show_spinner=False)
def load_pharmacies(csv_path: str = str(CSV_PATH)) -> list[dict]:
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return sorted(rows, key=lambda r: (r["name"], r["city"]))


def pharmacy_label(p: dict) -> str:
    zip5 = (p["postal_code"] or p["source_network_zip"])[:5]
    return f"{p['name'].title()} — {p['address'].title()}, {p['city'].title()}, {p['state']} {zip5}"


def pharmacy_location_record(p: dict) -> dict:
    """Shape matching `pharmacy_location` in the synthetic intake profiles."""
    return {
        # required by cost engine
        "location_id": p["pharmacy_number"],
        "pharmacy_number": p["pharmacy_number"],
        "npi": p["npi"],
        "location_name": p["name"],
        "zip_code": (p["postal_code"] or p["source_network_zip"])[:5],

        # additional descriptive info to preserve
        "chain_name": p["name"],
        "organization_name": p["name"],
        "address": p["address"],
        "city": p["city"],
        "state": p["state"]
        "source_network_zip": p["source_network_zip"],
    }
