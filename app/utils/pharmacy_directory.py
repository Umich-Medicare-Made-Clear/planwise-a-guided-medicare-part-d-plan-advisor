# Made with assistance from GitHub Copilot/Claude Sonnet 5.5.
import streamlit as st

from utils.db import records

# The pharmacy list comes from clean.pharmacy_directory in planwise.duckdb
# (built by planwise_data/scripts/pharmacy_directory.py). Only active NPPES records.


@st.cache_data(show_spinner=False)
def load_pharmacies() -> list[dict]:
    return records("""
        SELECT pharmacy_number, npi, source_network_zip, name, address, city, state, postal_code
        FROM clean.pharmacy_directory
        WHERE nppes_status = 'A'
        ORDER BY name, city""")


def pharmacy_label(p: dict) -> str:
    zip5 = (p["postal_code"] or p["source_network_zip"])[:5]
    return f"{p['name'].title()} — {p['address'].title()}, {p['city'].title()}, {p['state']} {zip5}"


def pharmacy_location_record(p: dict) -> dict:
    """Shape matching `pharmacy_location` in the synthetic intake profiles."""
    return {
        "location_id": p["pharmacy_number"],
        "chain_name": p["name"],
        "location_name": p["name"],
        "address": p["address"],
        "city": p["city"],
        "zip_code": (p["postal_code"] or p["source_network_zip"])[:5],
    }
