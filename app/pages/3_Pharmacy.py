
# Made with assistance from GitHub Copilot/Claude Sonnet 5.5.
import streamlit as st

from utils.pharmacy_directory import (
    dropdown_label,
    load_pharmacies,
    nearby_label,
    nearest_pharmacies,
    pharmacy_location_record,
)


def pick_nearby(message):
    """Show the closest pharmacies that take all 12 plans and return the one picked."""
    st.info(message)
    zip_code = st.text_input("Your ZIP code", value=st.session_state.get("zip_code", ""), max_chars=5)
    if len(zip_code) != 5 or not zip_code.isdigit():
        return None
    nearby = nearest_pharmacies(zip_code)
    if not nearby:
        st.warning("We couldn't find that ZIP code in Michigan. Check the ZIP and try again.")
        return None
    return st.radio("Pharmacies near you", nearby, format_func=nearby_label, index=0)

st.title("Your pharmacy preferences")
st.write(
    "Your preferred pharmacy can affect which plans offer you the best coverage "
    "and prescription costs."
)

st.divider()

# Preferred pharmacy
st.subheader("Preferred pharmacy")

st.write("Where do you typically fill your prescriptions?")

# answers are filled back in if they come back to change something
saved = st.session_state
saved_number = (saved.get("pharmacy_location") or {}).get("pharmacy_number")

no_preference = st.checkbox(
    "I don't have a preferred pharmacy.",
    value=bool(saved.get("no_pharmacy_preference"))
)

selected_pharmacy = None
pharmacy = ""
if no_preference:
    # cost estimates need a pharmacy, so use one close by
    selected_pharmacy = pick_nearby(
        "We'll estimate your costs at a pharmacy near you. "
        "These are the closest ones that work with all 12 plans we compare."
    )
    pharmacy = selected_pharmacy["name"] if selected_pharmacy else ""
else:
    try:
        pharmacies = load_pharmacies(st.session_state.get("zip_code"))  # closest first
    except Exception as e:
        pharmacies = []
        st.warning(f"Could not load the pharmacy directory ({e}). Enter a name instead.")

    if pharmacies:
        not_listed = st.checkbox("My pharmacy isn't listed.")
        if not_listed:
            selected_pharmacy = pick_nearby(
                "If your pharmacy isn't listed, it isn't in any of these plans' networks. "
                "These are the closest pharmacies that work with all 12 plans we compare."
            )
        else:
            picked = next((i for i, p in enumerate(pharmacies) if p["pharmacy_number"] == saved_number), None)
            selected_pharmacy = st.selectbox(
                "Search and select your pharmacy",
                pharmacies,
                index=picked,
                format_func=dropdown_label,
                placeholder="Type a pharmacy name, address, or city. The closest ones are at the top.",
            )
        pharmacy = selected_pharmacy["name"] if selected_pharmacy else ""
    else:
        pharmacy = st.text_input(
            "Pharmacy name",
            placeholder="e.g., CVS, Walgreens, or a local pharmacy"
        )

st.divider()

# Willingness to switch pharmacies
st.subheader("Would you consider using a different pharmacy?")

SWITCH = ["Yes", "No", "I'm not sure"]
switch_pharmacy = st.radio(
    "Some plans offer lower prescription costs at certain preferred pharmacies.",
    SWITCH,
    index=SWITCH.index(saved["switch_pharmacy"]) if saved.get("switch_pharmacy") in SWITCH else None
)

st.divider()

# Navigation
back_col, continue_col = st.columns([1, 3])

with back_col:
    if st.button("Back"):
        st.switch_page("pages/2_Medications.py")

with continue_col:
    if st.button("Continue", use_container_width=True):

        if not pharmacy.strip():
            st.error("Please pick a pharmacy. If you don't have one, enter your ZIP code to see pharmacies near you.")

        elif switch_pharmacy is None:
            st.error("Please answer whether you would consider a different pharmacy.")

        else:
            # with no preference this is the nearby pharmacy they picked
            st.session_state.pharmacy = pharmacy.strip()
            st.session_state.pharmacy_location = (
                pharmacy_location_record(selected_pharmacy)
                if selected_pharmacy
                else None
            )
            st.session_state.no_pharmacy_preference = no_preference
            st.session_state.switch_pharmacy = switch_pharmacy

            st.switch_page("pages/4_Plan_Preferences.py")
