import re


def _parse_days_supply(value):
    """Convert '30 days' to integer 30."""
    match = re.search(r"\d+", str(value))

    if not match:
        raise ValueError(f"Invalid days supply: {value}")

    days = int(match.group())

    if days not in (30, 60, 90):
        raise ValueError(f"Unsupported days supply: {days}")

    return days


def _build_pharmacy(pharmacy):
    """Convert Streamlit pharmacy data to backend format."""

    if not pharmacy:
        raise ValueError("Please select a pharmacy.")

    pharmacy_number = str(
        pharmacy.get("pharmacy_number")
        or pharmacy.get("location_id")
        or ""
    ).strip()

    npi = str(pharmacy.get("npi", "")).strip()

    zip_code = str(pharmacy.get("zip_code", "")).strip()[:5]

    required = {
        "location_id": pharmacy_number,
        "pharmacy_number": pharmacy_number,
        "npi": npi,
        "location_name": pharmacy.get("location_name", ""),
        "zip_code": zip_code,
    }

    missing = [
        field for field, value in required.items()
        if not value
    ]

    if missing:
        raise ValueError(
            f"Pharmacy information is incomplete: {', '.join(missing)}"
        )

    return required


def build_cost_engine_profile(intake_data):
    """
    Convert Streamlit intake data into the backend's
    tiered cost input structure.

    Medication mapping is handled separately by the backend.
    """

    medications = []

    if not intake_data.get("no_medications", False):
        for medication in intake_data.get("medications", []):
            medications.append({
                # Preserve original medication information for mapping.
                "name": medication.get("name", ""),
                "dosage": medication.get("dosage", ""),
                "frequency": medication.get("frequency", ""),
                "quantity": medication.get("quantity", 0),
                "quantity_unit": medication.get("quantity_unit", ""),
                "days_supply": _parse_days_supply(
                    medication.get("days_supply")
                ),
                "rxcui": str(medication.get("rxcui", "")),
                "ndc": str(medication.get("ndc", "")),
            })

    pharmacy = _build_pharmacy(
        intake_data.get("pharmacy_location")
    )

    return {
        "tier1": {
            "lives_in_michigan": "Yes",
            "extra_help_status": "No",
            "medications": medications,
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
