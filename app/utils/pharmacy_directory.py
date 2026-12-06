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


@st.cache_data(show_spinner=False)
def zip_location(zip_code: str) -> dict | None:
    rows = records("SELECT latitude, longitude FROM reference.zip_locations WHERE zip_code = ?", [zip_code])
    if not rows:
        # po box zips aren't in the census file, use the closest zip number in the same area
        # (48106 is ann arbor po boxes, 48105 is ann arbor)
        rows = records("""SELECT latitude, longitude FROM reference.zip_locations WHERE zip_code LIKE ?
            ORDER BY abs(zip_code::INTEGER - ?::INTEGER) LIMIT 1""", [zip_code[:3] + "%", zip_code])
    return rows[0] if rows else None


@st.cache_data(show_spinner=False)
def nearest_pharmacies(zip_code: str, limit: int = 5) -> list[dict]:
    """Closest pharmacies that are in all 12 plans' networks, by distance between ZIP centers."""
    here = zip_location(zip_code)
    if here is None:
        return []
    lat, lon = here["latitude"], here["longitude"]
    return records("""
        WITH all_plans AS (
            SELECT pharmacy_number FROM clean.pharmacy_network
            WHERE pharmacy_retail = 'Y' AND in_area_flag = 1
            GROUP BY pharmacy_number
            HAVING count(DISTINCT contract_id || plan_id || segment_id) = (SELECT count(*) FROM clean.plans)
        ), located AS (
            -- a few hospital pharmacies have a zip that's not in the census file, use the network zip
            SELECT p.*, coalesce(a.latitude, b.latitude) AS lat, coalesce(a.longitude, b.longitude) AS lon
            FROM reference.pharmacies p
            JOIN all_plans USING (pharmacy_number)
            LEFT JOIN reference.zip_locations a ON a.zip_code = p.zip_code
            LEFT JOIN reference.zip_locations b ON b.zip_code = p.network_zip
            WHERE p.found AND p.nppes_status = 'A'
        )
        SELECT pharmacy_number, npi, network_zip AS source_network_zip,
               coalesce(other_names[1], organization_name) AS name, organization_name,
               address, city, state, zip_code, phone,
               3959 * 2 * asin(sqrt(pow(sin(radians(lat - ?) / 2), 2)
                   + cos(radians(?)) * cos(radians(lat)) * pow(sin(radians(lon - ?) / 2), 2))) AS miles
        FROM located
        WHERE lat IS NOT NULL
        ORDER BY miles, name
        LIMIT ?""", [lat, lat, lon, limit])


def nearby_label(p: dict) -> str:
    distance = "in or near your ZIP" if p["miles"] < 1 else f"about {p['miles']:.0f} miles"
    return f"{pharmacy_label(p)} ({distance}, {p['phone']})"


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
