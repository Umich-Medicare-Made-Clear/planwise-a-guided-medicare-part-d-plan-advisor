
import re


def _parse_days_supply(value):
    """Convert '30 days' into integer 30."""
    match = re.search(r"\d+", str(value))
    if not match:
        raise ValueError(f"Invalid days supply: {value}")

    days = int(match.group())

    if days not in (30, 60, 90):
        raise ValueError(
            f"Unsupported days supply: {days}. "
            "The current engine supports 30, 60, and 90 days."
        )

    return days


def _parse_medication_description(description):
    """
    Parse a conventional RxNorm description such as:
    'escitalopram 20 MG Oral Tablet [Lexapro]'

    This is a conservative parser, not a substitute for
    checking the cost engine's medication reference data.
    """
    description = str(description).strip()

    pattern = (
        r"^(?P<medication_name>.+?)\s+"
        r"(?P<strength>\d+(?:\.\d+)?\s*"
        r"(?:MG|MCG|G|ML|%|UNITS?))\s+"
        r"(?P<dosage_form>.+?)"
        r"(?:\s+\[[^\]]+\])?$"
    )

    match = re.match(pattern, description, flags=re.IGNORECASE)

    if not match:
        raise ValueError(
            f"Could not parse medication description: {description}"
        )

    return {
        "medication_name": match.group("medication_name").strip(),
        "strength": match.group("strength").strip(),
        "dosage_form": match.group("dosage_form").strip(),
    }


def _build_medication(medication):
    """Convert one Streamlit medication into engine format."""

    description = medication.get("dosage", "").strip()

    if not description:
        description = medication.get("name", "").strip()

    parsed = _parse_medication_description(description)

    rxcui = str(medication.get("rxcui", "")).strip()
    ndc = str(medication.get("ndc", "")).strip()

    # Do not silently convert a potentially incorrect NDC.
    if not rxcui:
        raise ValueError(f"Missing RxCUI for {description}")

    if not re.fullmatch(r"\d{11}", ndc):
        raise ValueError(
            f"Expected an 11-digit NDC for {description}; received {ndc!r}"
        )

    quantity = float(medication.get("quantity", 0))

    if quantity <= 0:
        raise ValueError(f"Invalid quantity for {description}")

    return {
        "medication_name": parsed["medication_name"],
        "strength": parsed["strength"],
        "dosage_form": parsed["dosage_form"],
        "rxcui": rxcui,
        "ndc": ndc,
        "quantity_per_fill": quantity,
        "days_supply": _parse_days_supply(
            medication.get("days_supply")
        ),
        "assume_year_round_use": True,
    }


def _build_pharmacy(pharmacy):
    """Validate and convert the selected pharmacy."""

    if not pharmacy:
        raise ValueError(
            "A specific pharmacy must be selected for this cost estimate."
        )

    pharmacy_number = str(
        pharmacy.get("pharmacy_number")
        or pharmacy.get("location_id")
        or ""
    ).strip()

    npi = str(pharmacy.get("npi", "")).strip()

    zip_code = str(pharmacy.get("zip_code", "")).strip()[:5]

    if not pharmacy_number:
        raise ValueError("Missing pharmacy number.")

    if not re.fullmatch(r"\d{10}", npi):
        raise ValueError(
            "The selected pharmacy is missing a valid 10-digit NPI."
        )

    if not re.fullmatch(r"\d{5}", zip_code):
        raise ValueError("The selected pharmacy is missing a valid ZIP code.")

    return {
        "location_id": pharmacy_number,
        "pharmacy_number": pharmacy_number,
        "npi": npi,
        "location_name": pharmacy.get("location_name", ""),
        "zip_code": zip_code,

        # Preserve descriptive pharmacy information.
        "chain_name": pharmacy.get("chain_name", ""),
        "organization_name": pharmacy.get("organization_name", ""),
        "address": pharmacy.get("address", ""),
        "city": pharmacy.get("city", ""),
        "state": pharmacy.get("state", ""),
    }


def build_cost_engine_profile(
    intake_data,
    lives_in_michigan=False
):
    """
    Convert collected Streamlit intake answers into the
    cost engine's expected input profile.

    Michigan residency must be verified before setting
    lives_in_michigan=True.
    """

    if not lives_in_michigan:
        raise ValueError(
            "This prototype currently requires verified Michigan residency."
        )

    assistance = str(intake_data.get("assistance", "")).strip().lower()

    # Only map an explicit no-assistance response to No.
    no_assistance_answers = {
        "i don't receive any of these",
        "i do not receive any of these",
        "none",
        "no assistance",
    }

    if assistance not in no_assistance_answers:
        raise ValueError(
            "The current cost engine does not support Extra Help or "
            "other subsidy estimates. Confirm the participant's "
            "Extra Help status before proceeding."
        )

    medications = []

    if not intake_data.get("no_medications", False):
        for medication in intake_data.get("medications", []):
            medications.append(_build_medication(medication))

    pharmacy = _build_pharmacy(
        intake_data.get("pharmacy_location")
    )

    profile = {
        "tier1": {
            "lives_in_michigan": "Yes",
            "extra_help_status": "No",
            "medications": medications,
            "pharmacy_location": pharmacy,
        },
        "tier2": {
            "consider_another_retail_pharmacy":
                intake_data.get("switch_pharmacy", ""),
        },
        "tier3": {
            "explanation_focus":
                intake_data.get("exp_preference", ""),
        },
    }

    return profile
