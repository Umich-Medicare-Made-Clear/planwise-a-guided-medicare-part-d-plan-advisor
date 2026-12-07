
import math
import re


def _clean(value):
    """Convert a value to a stripped string."""
    if value is None:
        return ""
    return str(value).strip()


def _get_days_supply(value):
    """
    Convert Streamlit values such as '30 days' into integers.
    Only 30, 60, and 90 days are supported by the cost engine.
    """
    match = re.search(r"\d+", _clean(value))

    if not match:
        return None

    days = int(match.group())

    if days not in (30, 60, 90):
        return None

    return days


def _get_extra_help_status(assistance):
    """
    The current cost engine only supports profiles without Extra Help.
    Do not assume that other assistance categories mean 'No Extra Help'.
    """
    answer = _clean(assistance).lower()

    no_assistance_answers = {
        "",
        "none",
        "no",
        "no assistance",
        "none of the above",
        "i don't receive assistance",
        "i do not receive assistance",
    }

    if answer in no_assistance_answers:
        return "No"

    raise ValueError(
        "The cost engine currently supports estimates only for "
        "people without Extra Help. This assistance response needs "
        "to be reviewed before calculating costs."
    )


def _build_medication(medication, index):
    """
    Convert one Streamlit medication record into the cost engine format.
    """

    # The engine needs an exact, verified medication description.
    medication_name = (
        medication.get("engine_medication_name")
        or medication.get("medication_name")
        or medication.get("rxterms_description")
    )

    # The existing medication page stores the selected strength
    # in the 'dosage' field.
    strength = (
        medication.get("strength")
        or medication.get("dosage")
    )

    # The engine needs the exact dosage form, such as Oral Tablet.
    dosage_form = (
        medication.get("dosage_form")
        or medication.get("form")
    )

    rxcui = _clean(medication.get("rxcui"))
    ndc = _clean(medication.get("ndc"))

    # Quantity per fill must be a positive number.
    try:
        quantity = float(
            medication.get("quantity_per_fill")
            or medication.get("quantity")
        )
    except (TypeError, ValueError):
        quantity = None

    # Convert days supply to an integer.
    days_supply = _get_days_supply(
        medication.get("days_supply")
    )

    errors = []

    if not medication_name:
        errors.append(
            f"Medication {index}: Missing verified medication description."
        )

    if not strength:
        errors.append(
            f"Medication {index}: Missing medication strength."
        )

    if not dosage_form:
        errors.append(
            f"Medication {index}: Missing dosage form."
        )

    if not rxcui.isdigit():
        errors.append(
            f"Medication {index}: Missing or invalid RxCUI."
        )

    if not re.fullmatch(r"\d{11}", ndc):
        errors.append(
            f"Medication {index}: NDC must contain exactly 11 digits."
        )

    if (
        quantity is None
        or not math.isfinite(quantity)
        or quantity <= 0
    ):
        errors.append(
            f"Medication {index}: Quantity must be a positive number."
        )

    if days_supply is None:
        errors.append(
            f"Medication {index}: Only 30-, 60-, and 90-day fills "
            "are supported."
        )

    if errors:
        raise ValueError("\n".join(errors))

    return {
        "medication_name": _clean(medication_name),
        "rxcui": rxcui,
        "ndc": ndc,
        "strength": _clean(strength),
        "dosage_form": _clean(dosage_form),
        "quantity_per_fill": quantity,
        "days_supply": days_supply,
        "assume_year_round_use": True,
    }


def _build_pharmacy(pharmacy):
    """
    Convert the selected pharmacy into the cost engine format.
    """

    if not pharmacy:
        raise ValueError(
            "Please select a pharmacy. The cost engine currently "
            "requires a specific pharmacy location."
        )

    pharmacy_number = _clean(
        pharmacy.get("pharmacy_number")
        or pharmacy.get("location_id")
    )

    npi = _clean(pharmacy.get("npi"))

    location_id = _clean(
        pharmacy.get("location_id")
        or pharmacy_number
    )

    location_name = _clean(pharmacy.get("location_name"))

    zip_code = _clean(pharmacy.get("zip_code"))[:5]

    missing = []

    if not location_id:
        missing.append("location_id")

    if not pharmacy_number:
        missing.append("pharmacy_number")

    if not npi:
        missing.append("NPI")

    if not location_name:
        missing.append("location_name")

    if not zip_code:
        missing.append("ZIP code")

    if missing:
        raise ValueError(
            "The selected pharmacy is missing required information: "
            + ", ".join(missing)
            + ". Please check the pharmacy directory mapping."
        )

    return {
        "location_id": location_id,
        "pharmacy_number": pharmacy_number,
        "npi": npi,
        "location_name": location_name,
        "zip_code": zip_code,
    }


def build_cost_engine_profile(intake_data):
    """
    Convert the Streamlit intake dictionary into the profile
    expected by Rechelle's compare_plans() function.

    Returns:
        dict: Cost engine input profile.

    Raises:
        ValueError: If required information is missing or unsupported.
    """

    # Check Extra Help / assistance eligibility.
    extra_help_status = _get_extra_help_status(
        intake_data.get("assistance")
    )

    # Build medication list.
    medications = []

    if not intake_data.get("no_medications", False):
        for index, medication in enumerate(
            intake_data.get("medications", []),
            start=1
        ):
            medications.append(
                _build_medication(medication, index)
            )

    # Build pharmacy record.
    pharmacy_location = _build_pharmacy(
        intake_data.get("pharmacy_location")
    )

    # Construct the cost engine input.
    profile = {
        "tier1": {
            "lives_in_michigan": "Yes",
            "extra_help_status": extra_help_status,
            "medications": medications,
            "pharmacy_location": pharmacy_location,
        },

        "tier2": {
            "consider_another_retail_pharmacy": (
                intake_data.get("switch_pharmacy", "Not sure")
            )
        },

        "tier3": {
            "explanation_focus": (
                intake_data.get("exp_preference", "Balanced overview")
            )
        },
    }

    return profile
