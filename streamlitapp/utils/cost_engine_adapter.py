
import re
import math
import sys
from pathlib import Path

# --------------------------------------------------
# 1. Locate the repository and backend
# --------------------------------------------------

# This file is located at:
# streamlitapp/utils/cost_engine_adapter.py
#
# parents[0] = streamlitapp/utils
# parents[1] = streamlitapp
# parents[2] = repository root

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = REPO_ROOT / "planwise_data"
BACKEND_SCRIPTS = BACKEND_ROOT / "scripts"

if not BACKEND_SCRIPTS.is_dir():
    raise ImportError(
        f"Could not find the PlanWise backend scripts folder: "
        f"{BACKEND_SCRIPTS}. Make sure planwise_data.zip has been "
        "extracted into the repository root."
    )

# Add backend scripts before importing backend modules.
if str(BACKEND_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(BACKEND_SCRIPTS))

# These are backend modules, not Streamlit utility modules.
from intake_data import medication_details, normalize_pharmacy, records
from medication_mapping import compare_mapped_profile


# --------------------------------------------------
# 2. Helper functions
# --------------------------------------------------

def _normalize_label(value):
    """Normalize capitalization and whitespace only."""
    return " ".join(str(value).strip().split()).casefold()


def _parse_days_supply(value):
    """Convert '30 days' into integer 30."""
    match = re.fullmatch(
        r"\s*(30|60|90)\s*(?:days?)?\s*",
        str(value),
        re.I
    )

    if not match:
        raise ValueError(
            f"Unsupported days supply: {value}. "
            "Choose 30, 60, or 90 days."
        )

    return int(match.group(1))


# --------------------------------------------------
# 3. Translate one Streamlit medication
# --------------------------------------------------

def _build_backend_medication(medication, year_round_confirmed):
    """Translate and validate one Streamlit medication."""

    rxcui = str(medication.get("rxcui", "")).strip()

    if not rxcui.isdigit():
        raise ValueError("Medication is missing a valid RxCUI.")

    # Retrieve authoritative structured medication metadata.
    #info = medication_details(rxcui)
    # Diagnostic: inspect the backend's escitalopram catalog records #############################
    catalog_matches = records(
        """
        SELECT rxcui, name, tty
        FROM clean.drug_catalog
        WHERE LOWER(name) LIKE '%escitalopram%'
        ORDER BY name
        """
    )
    
    selected_exists = any(
        str(row["rxcui"]) == rxcui
        for row in catalog_matches
    )
    
    if not selected_exists:
        raise ValueError(
            f"Selected RxCUI: {rxcui}. "
            f"Available escitalopram records in backend: "
            f"{catalog_matches[:30]}"
        )
    
    info = medication_details(rxcui)
##########  end diagnostic  ###########################

    # Your current medications page stores the selected strength
    # in the 'dosage' field (for example, '20 MG').
    selected_strength = medication.get("dosage", "")

    if not selected_strength:
        raise ValueError("Medication is missing its selected strength.")

    authoritative_strength = info.get("strength", "")

    if (
        not authoritative_strength
        or _normalize_label(selected_strength)
        != _normalize_label(authoritative_strength)
    ):
        raise ValueError(
            f"The selected strength '{selected_strength}' does not "
            f"match the verified strength '{authoritative_strength}' "
            f"for RxCUI {rxcui}. Please reselect the medication."
        )

    # The current engine only supports tablet quantities.
    quantity_unit = _normalize_label(
        medication.get("quantity_unit", "")
    )

    if quantity_unit not in ("tablet", "tablets"):
        raise ValueError(
            f"Unsupported quantity unit: "
            f"{medication.get('quantity_unit')}. "
            "The current engine requires tablet quantities."
        )

    # Validate quantity.
    quantity = medication.get("quantity")

    if isinstance(quantity, bool):
        raise ValueError("Medication quantity must be a positive number.")

    try:
        quantity = float(quantity)
    except (TypeError, ValueError):
        raise ValueError("Medication quantity must be a positive number.")

    if not math.isfinite(quantity) or quantity <= 0:
        raise ValueError(
            "Medication quantity must be a finite positive number."
        )

    if not year_round_confirmed:
        raise ValueError(
            "Year-round medication use must be explicitly confirmed."
        )

    days_supply = _parse_days_supply(
        medication.get("days_supply")
    )

    # Preserve the original medication name selected in the UI.
    # The backend will independently validate it against its catalog.
    medication_name = str(medication.get("name", "")).strip()

    if not medication_name:
        raise ValueError("Medication is missing its selected name.")

    # Preserve the actual NDC provenance.
    raw_ndc = medication.get("ndc")
    ndc = str(raw_ndc).strip() if raw_ndc is not None else ""

    ndc_source = medication.get("ndc_source")

    if ndc:
        if ndc_source not in (
            "rxnorm_lookup",
            "actual_product",
            "cms_proxy"
        ):
            raise ValueError(
                "Medication NDC source is missing or unverified. "
                "Do not assume its provenance."
            )
    else:
        ndc_source = "none"

    backend_medication = {
        "medication_name": medication_name,
        "rxcui": rxcui,
        "strength": authoritative_strength,
        "dosage_form": info["rxnormDoseForm"],
        "quantity_per_fill": quantity,
        "days_supply": days_supply,
        "assume_year_round_use": True,
    }

    if ndc:
        backend_medication["ndc"] = ndc

    return backend_medication, ndc_source


# --------------------------------------------------
# 4. Build the complete backend profile
# --------------------------------------------------

def build_backend_profile(
    intake_data,
    *,
    michigan_residency_confirmed,
    no_extra_help_confirmed,
    year_round_confirmed,
):
    """Translate Streamlit intake into the backend's tiered profile."""

    if not michigan_residency_confirmed:
        raise ValueError("Michigan residency must be confirmed.")

    if not no_extra_help_confirmed:
        raise ValueError(
            "The current cost engine requires confirmed no Extra Help."
        )

    backend_medications = []
    ndc_sources = []

    if not intake_data.get("no_medications", False):

        medications = intake_data.get("medications", [])

        for medication in medications:

            backend_med, source = _build_backend_medication(
                medication,
                year_round_confirmed
            )

            backend_medications.append(backend_med)
            ndc_sources.append(source)

    # Validate the selected pharmacy against the backend's
    # prepared and verified pharmacy directory.
    raw_pharmacy = intake_data.get("pharmacy_location")

    if not raw_pharmacy:
        raise ValueError(
            "Please select a pharmacy before calculating plan estimates."
        )

    pharmacy = normalize_pharmacy(raw_pharmacy)

    profile = {
        "tier1": {
            "lives_in_michigan": "Yes",
            "extra_help_status": "No",
            "medications": backend_medications,
            "pharmacy_location": pharmacy,
        },
        "tier2": {
            "switch_pharmacy": intake_data.get(
                "switch_pharmacy", ""
            )
        },
        "tier3": {
            "explanation_preference": intake_data.get(
                "exp_preference", ""
            )
        },
    }

    return profile, ndc_sources

