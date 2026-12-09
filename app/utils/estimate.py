"""Turn the app's answers into the cost engine's profile and run it.

The cost engine lives in planwise_data/scripts (Rechelle's compare_plans), so we add that folder to the path.
"""
import json
import re
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "planwise_data" / "scripts"))
from cost_engine import compare_plans  # noqa: E402
from product_support import PILL_FORMS  # noqa: E402

# medicaid, ssi and medicare savings program members get extra help automatically
EXTRA_HELP = {
    "Medicaid": "Yes",
    "Supplemental Security Income (SSI)": "Yes",
    "Medicare Savings Program": "Yes",
    "Extra Help (Low-Income Subsidy)": "Yes",
    "I don't receive any of these": "No",
}
DAYS = {"30 days": 30, "60 days": 60, "90 days": 90}


def is_pill(form):
    return form in PILL_FORMS


def plain_case(name):
    """Drug lists write some names in "tall man" letters (amLODIPine, hydroCHLOROthiazide, DULoxetine) so
    pharmacists don't mix them up. To most people that looks like a typo, so those words get normal case.
    Short all-caps parts like HCl or XR stay as they are."""
    def fix(word):
        w = word.group()
        mixed = w != w.lower() and w != w.upper()
        if mixed and (re.search(r"[A-Z]{3,}", w) or re.match(r"[a-z]+[A-Z]{2,}", w)):
            return w.capitalize()
        return w
    return re.sub(r"[A-Za-z]+", fix, name)


def friendly_name(med):
    """Turns "FARXIGA (Oral Pill)" and "10 mg" into "Farxiga 10 mg", and "amLODIPine" into "Amlodipine"."""
    name = re.sub(r"\s*\(.*\)$", "", med["name"])
    name = name.title() if name.isupper() else plain_case(name)
    return f"{name} {med.get('dosage', '')}".strip()


def listed(state):
    """The drugs they picked from our list. Drugs they typed in because they weren't in the list
    (unlisted) aren't on any of the 12 plans, so the engine can't price them."""
    return [m for m in state.get("medications", []) if not m.get("unlisted")]


def unlisted_drugs(state):
    """Names of the drugs they typed in that aren't on any of the 12 plans' drug lists."""
    if state.get("no_medications"):
        return []
    return [friendly_name(m) for m in state.get("medications", []) if m.get("unlisted")]


def med_summary(m):
    """One line for a drug, for the results page, the pdf and the helper."""
    if m.get("unlisted"):
        return f"{friendly_name(m)} (not on any of the 12 plans' drug lists)"
    return f"{friendly_name(m)}, {m['quantity']} {m.get('quantity_unit', '')} every {m['days_supply']}"


def drug_names(state):
    """The engine's drug names -> the names the person picked."""
    return {m["full_name"]: friendly_name(m) for m in listed(state)}


def build_profile(state):
    meds = []
    if not state.get("no_medications"):
        for m in listed(state):
            meds.append({
                "medication_name": m["full_name"],
                "rxcui": m["rxcui"],
                "ndc": m["ndc"],
                "strength": m["dosage"],
                "dosage_form": m.get("form"),
                "quantity_per_fill": float(m["quantity"]),
                "days_supply": DAYS.get(m["days_supply"]),
                "assume_year_round_use": True,  # the engine only does year round use for now
            })
    return {
        "tier1": {
            "lives_in_michigan": state.get("lives_in_michigan"),
            "zip_code": state.get("zip_code"),
            "medications": meds,
            "pharmacy_location": state.get("pharmacy_location"),
            "extra_help_status": EXTRA_HELP.get(state.get("assistance")),
            "first_time_part_d": state.get("part_d_experience"),
        },
        "tier2": {"consider_another_retail_pharmacy": state.get("switch_pharmacy")},
        "tier3": {"plan_priority": state.get("plan_priority")},
    }


@st.cache_data(show_spinner="Estimating your costs for each plan...")
def _run(profile_json):
    return compare_plans(json.loads(profile_json))


def estimate(state):
    """compare_plans() result for what the person entered. Same answers reuse the last result."""
    return _run(json.dumps(build_profile(state), sort_keys=True))


@st.cache_data(show_spinner=False)
def _generics_listed(brand_rxcuis):
    from utils.db import records
    marks = ",".join("?" * len(brand_rxcuis))
    return records(f"""
        SELECT p.contract_id, p.plan_id, p.segment_id, b.brand_rxcui,
               coalesce(any_value(r.display_name), any_value(c.name)) AS name, any_value(r.strength) AS strength
        FROM reference.brand_names b
        JOIN clean.formulary f ON f.rxcui = b.rxcui
        JOIN clean.plans p ON p.formulary_id = f.formulary_id
        LEFT JOIN reference.rxterms r ON r.rxcui = b.rxcui
        LEFT JOIN clean.drug_catalog c ON c.rxcui = b.rxcui
        WHERE b.brand_rxcui IN ({marks})
        GROUP BY p.contract_id, p.plan_id, p.segment_id, b.brand_rxcui""", list(brand_rxcuis))


def generics_listed(state):
    """For brand drugs they picked: the plans whose drug list has the generic (same medicine, strength and
    form, from reference.brand_names). Only used for a note on plans that don't cover the brand. We still
    price and rank the brand they picked, since switching is up to their doctor or pharmacist.

    Returns {(contract_id, plan_id, segment_id): {engine drug name: "Dapagliflozin 5 mg"}}.
    """
    if state.get("no_medications"):
        return {}
    brands = {str(m["rxcui"]): m for m in listed(state)}
    if not brands:
        return {}
    out = {}
    for r in _generics_listed(tuple(sorted(brands))):
        med = brands[r["brand_rxcui"]]
        generic = friendly_name({"name": r["name"], "dosage": r["strength"] or ""}) if r["strength"] else plain_case(r["name"])
        out.setdefault((r["contract_id"], r["plan_id"], r["segment_id"]), {})[med["full_name"]] = generic
    return out


@st.cache_data(show_spinner=False)
def _other_forms_listed(rxcuis):
    from utils.db import records
    marks = ",".join("?" * len(rxcuis))
    return records(rf"""
        WITH picked AS (
            SELECT DISTINCT rxcui, display_name, strength, lower(regexp_replace(display_name, '\s*\(.*\)$', '')) AS base
            FROM reference.rxterms WHERE rxcui IN ({marks}))
        SELECT DISTINCT p.contract_id, p.plan_id, p.segment_id, k.rxcui, k.strength AS picked_strength,
               k.display_name AS picked_display, o.display_name, o.strength, o.rxnorm_dose_form AS dose_form
        FROM picked k
        JOIN reference.rxterms o ON lower(regexp_replace(o.display_name, '\s*\(.*\)$', '')) = k.base AND o.rxcui <> k.rxcui
        JOIN clean.formulary f ON f.rxcui = o.rxcui
        JOIN clean.plans p ON p.formulary_id = f.formulary_id
        ORDER BY o.display_name, o.rxnorm_dose_form""", list(rxcuis))


def other_forms_listed(state):
    """For drugs they picked: the plans whose drug list has another version of the same drug. First the same
    strength in another form (fluoxetine 10 mg capsules for "PMDD fluoxetine 10 mg" tablets), and if there's
    none, the drug as another kind of product (Ozempic as an injection when they picked the pill). Matched by
    the name before the form in RxTerms ("OZEMPIC (Oral Pill)", "OZEMPIC (Injectable)"). Only used for a note
    on plans that don't cover what they picked. A different form needs a new prescription, so it's up to
    their doctor.

    Returns {(contract_id, plan_id, segment_id): {engine drug name: "Fluoxetine 10 mg (oral capsule)"}}.
    """
    if state.get("no_medications"):
        return {}
    meds = {str(m["rxcui"]): m for m in listed(state)}
    if not meds:
        return {}

    def nice(display):
        name, kind = re.match(r"(.*?)\s*\((.*)\)$", display).groups() if "(" in display else (display, "")
        return (name.title() if name.isupper() else plain_case(name)), kind.lower()

    rows = {}
    for r in _other_forms_listed(tuple(sorted(meds))):
        rows.setdefault((r["contract_id"], r["plan_id"], r["segment_id"], r["rxcui"]), []).append(r)
    out = {}
    for (c, p, s, rxcui), found in rows.items():
        same = [r for r in found if r["strength"] and r["strength"] == r["picked_strength"]]
        if same:
            name = nice(same[0]["display_name"])[0]
            forms = list(dict.fromkeys(r["dose_form"].lower() for r in same if r["dose_form"]))
            label = f"{name} {same[0]['strength']}" + (f" ({' or '.join(forms)})" if forms else "")
        else:
            other = [r for r in found if r["display_name"] != r["picked_display"]]
            if not other:
                continue  # only other strengths of the same form, which is a dose question, not a form
            name = nice(other[0]["display_name"])[0]
            kinds = list(dict.fromkeys(nice(r["display_name"])[1] for r in other if nice(r["display_name"])[1]))
            label = name + (f" ({' or '.join(kinds)})" if kinds else "")
        out.setdefault((c, p, s), {})[meds[rxcui]["full_name"]] = label
    return out


def pharmacy_savings(state, at_least=60):
    """For people who'd use a different pharmacy: for each plan, the most they'd save a year at one of
    the 5 closest pharmacies that take all 12 plans. Only shown as a note, it doesn't change the order.

    Returns {(contract_id, plan_id, segment_id): {pharmacy, miles, amount, total_there}}.
    Skipped with Extra Help, since our totals don't include it.
    """
    from utils.pharmacy_directory import nearest_pharmacies, pharmacy_label, pharmacy_location_record
    state = dict(state)
    if state.get("switch_pharmacy") != "Yes" or EXTRA_HELP.get(state.get("assistance")) != "No":
        return {}
    current = (state.get("pharmacy_location") or {}).get("pharmacy_number")
    here = estimate(state)["plans"]
    best = {}
    for pharmacy in nearest_pharmacies(state.get("zip_code", "")):
        if pharmacy["pharmacy_number"] == current:
            continue
        there = estimate({**state, "pharmacy_location": pharmacy_location_record(pharmacy)})["plans"]
        for a, b in zip(here, there):
            if a["annual_total"] is None or b["annual_total"] is None:
                continue
            key = (a["contract_id"], a["plan_id"], a["segment_id"])
            saved = a["annual_total"] - b["annual_total"]
            if saved >= at_least and saved > best.get(key, {}).get("amount", 0):
                best[key] = {"pharmacy": pharmacy_label(pharmacy), "address": f"{pharmacy['address'].title()}, {pharmacy['city'].title()}",
                             "miles": round(pharmacy["miles"], 1), "amount": saved, "total_there": b["annual_total"]}
    return best
