
import re
import math

# These imports assume the backend scripts folder has already
# been added to sys.path by the Streamlit application.
from intake_data import medication_details, normalize_pharmacy


def _normalize_label(value):
    """Normalize capitalization and whitespace only."""
    return " ".join(str(value).strip().split()).casefold()


def _parse_days_supply(value):
    """Convert '30 days' into integer 30."""
    match = re.fullmatch(r"\s*(30|60|90)\s*(?:days?)?\s*", str(value), re.I)

    if not match:
        raise ValueError(
            f"Unsupported days supply: {value}. "
            "Choose 30, 60, or 90 days."
        )

    return int(match.group(1))


def _build_backend_medication(medication, year_round_confirmed):
    """Translate and validate one Streamlit medication."""

    rxcui = str(medication.get("rxcui", "")).strip()

    if not rxcui.isdigit():
        raise ValueError("Medication is missing a valid RxCUI.")

    # Retrieve authoritative structured medication metadata.
    info = medication_details(rxcui)

    selected_label = medication.get("dosage", "").strip()

    if not selected_label:
        raise ValueError("Medication is missing its selected product label.")

    # Require the selected UI product label to match the
    # authoritative RxTerms product description.
    authoritative_label = info.get("fullName", "")

    if (
        not authoritative_label
        or _normalize_label(selected_label)
        != _normalize_label(authoritative_label)
    ):
        raise ValueError(
            f"Selected product label does not match the verified "
            f"RxTerms product for RxCUI {rxcui}. "
            "Please reselect or clarify the medication."
        )

    # The engine only supports tablet quantities.
    quantity_unit = _normalize_label(
        medication.get("quantity_unit", "")
    )

    if quantity_unit not in ("tablet", "tablets"):
        raise ValueError(
            f"Unsupported quantity unit: "
            f"{medication.get('quantity_unit')}. "
            "The current engine requires tablet quantities."
        )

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

    ndc = str(medication.get("ndc", "")).strip()

    # Preserve the actual provenance of the NDC.
    ndc_source = medication.get("ndc_source")

    if ndc:
        if ndc_source not in ("rxnorm_lookup", "actual_product", "cms_proxy"):
            raise ValueError(
                "Medication NDC source is missing or unverified. "
                "Do not assume its provenance."
            )
    else:
        ndc_source = "none"

    backend_medication = {
        "medication_name": authoritative_label,
        "rxcui": rxcui,
        "strength": info["strength"],
        "dosage_form": info["rxnormDoseForm"],
        "quantity_per_fill": quantity,
        "days_supply": days_supply,
        "assume_year_round_use": True,
    }

    if ndc:
        backend_medication["ndc"] = ndc

    return backend_medication, ndc_source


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
        for medication in intake_data.get("medications", []):
            backend_med, source = _build_backend_medication(
                medication,
                year_round_confirmed
            )

            backend_medications.append(backend_med)
            ndc_sources.append(source)

    # Validate the selected pharmacy against the backend's
    # prepared and verified pharmacy directory.
    raw_pharmacy = intake_data.get("pharmacy_location")

    pharmacy = normalize_pharmacy(raw_pharmacy)

    profile = {
        "tier1": {
            "lives_in_michigan": "Yes",
            "extra_help_status": "No",
            "medications": backend_medications,
            "pharmacy_location": pharmacy,
        },
        "tier2": {
            "switch_pharmacy": intake_data.get("switch_pharmacy", "")
        },
        "tier3": {
            "explanation_preference": intake_data.get(
                "exp_preference", ""
            )
        },
    }

    return profile, ndc_sources
