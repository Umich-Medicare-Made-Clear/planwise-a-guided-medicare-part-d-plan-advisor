"""Drug search for the medications page.

Uses reference.rxterms (built by download_rxterms.py), reference.brand_names
(download_brand_names.py) and clean.formulary, so only drugs
on our 12 plans' formularies show up, and each strength comes with the NDC the plans use.
Search by name first (e.g. "Atorvastatin (Oral Pill)"), then pick a strength.
"""
import streamlit as st

from utils.db import records


@st.cache_data(show_spinner=False)
def search_drugs(query, limit=10):
    text = query.strip()
    if len(text) < 2:
        return []
    rows = records("""
        SELECT display_name, min(CASE WHEN display_name ILIKE ? THEN 0 ELSE 1 END) AS starts_with
        FROM reference.rxterms
        WHERE has_details AND (display_name ILIKE ? OR brand_name ILIKE ? OR full_generic_name ILIKE ?
            -- brands that aren't on the formularies
            OR rxcui IN (SELECT rxcui FROM reference.brand_names WHERE brand_name ILIKE ?))
        GROUP BY display_name
        ORDER BY starts_with, display_name
        LIMIT ?""", [f"{text}%", f"%{text}%", f"%{text}%", f"%{text}%", f"%{text}%", limit])
    return [row["display_name"] for row in rows]


@st.cache_data(show_spinner=False)
def all_drugs():
    """Every drug name on our 12 plans for the dropdown, with its brand names so typing "Lipitor"
    finds atorvastatin. About 2,000 names."""
    return records("""
        SELECT display_name, coalesce(list_sort(list_distinct(list(brand) FILTER (WHERE coalesce(brand, '') <> ''))), []) AS brands
        FROM (
            SELECT display_name, brand_name AS brand FROM reference.rxterms WHERE has_details
            UNION ALL
            SELECT r.display_name, b.brand_name FROM reference.rxterms r
            JOIN reference.brand_names b USING (rxcui) WHERE r.has_details
        )
        GROUP BY display_name
        ORDER BY lower(display_name)""")


def drug_label(drug):
    # all brands, the dropdown only searches what's in the label
    if not drug["brands"]:
        return drug["display_name"]
    return f"{drug['display_name']} — brand: {', '.join(drug['brands'])}"


@st.cache_data(show_spinner=False)
def strengths_for(display_name):
    """Each strength/form for this drug, with its rxcui and the NDC from the formulary files."""
    return records("""
        SELECT r.rxcui, r.full_name, r.strength, r.rxnorm_dose_form AS form, f.ndc
        FROM reference.rxterms r
        JOIN (SELECT DISTINCT rxcui, ndc FROM clean.formulary) f ON f.rxcui = r.rxcui  -- 1 ndc per rxcui
        WHERE r.display_name = ?
        ORDER BY form, try_cast(regexp_extract(r.strength, '^[0-9.]+') AS DOUBLE), r.strength""",
        [display_name])
