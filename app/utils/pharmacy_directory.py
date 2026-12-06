# Made with assistance from GitHub Copilot/Claude Sonnet 5.5.
import streamlit as st

from utils.db import records

# The pharmacy list comes from reference.pharmacies in planwise.duckdb
# (built by planwise_data/scripts/download_pharmacies.py). Every Michigan retail
# pharmacy in our plans' networks, active NPPES records only.


@st.cache_data(show_spinner=False)
def load_pharmacies() -> list[dict]:
    # name is the doing business as name when there is one (CVS PHARMACY #08136),
    # organization_name is the registry name the cost engine checks against
    return records("""
        SELECT pharmacy_number, npi, network_zip AS source_network_zip,
               coalesce(other_names[1], organization_name) AS name, organization_name,
               address, city, state, zip_code, phone
        FROM reference.pharmacies
        WHERE found AND nppes_status = 'A'
        ORDER BY name, city""")


def pharmacy_label(p: dict) -> str:
    return f"{p['name'].title()} — {p['address'].title()}, {p['city'].title()}, {p['state']} {p['zip_code']}"


def pharmacy_location_record(p: dict) -> dict:
    """Shape matching `pharmacy_location` in the synthetic intake profiles."""
    return {
        "location_id": p["pharmacy_number"],
        "pharmacy_number": p["pharmacy_number"],
        "npi": p["npi"],
        "chain_name": p["name"],
        "location_name": p["organization_name"],
        "address": p["address"],
        "city": p["city"],
        "zip_code": p["zip_code"],
    }
