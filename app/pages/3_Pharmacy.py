
# Made with assistance from GitHub Copilot/Claude Sonnet 5.5.
import streamlit as st

from utils.pharmacy_directory import (
    load_pharmacies,
    pharmacy_label,
    pharmacy_location_record,
)

st.title("Your pharmacy preferences")
st.write(
    "Your preferred pharmacy can affect which plans offer you the best coverage "
    "and prescription costs."
)

st.divider()

# Preferred pharmacy
st.subheader("Preferred pharmacy")

st.write("Where do you typically fill your prescriptions?")

no_preference = st.checkbox(
    "I don't have a preferred pharmacy."
)

selected_pharmacy = None
pharmacy = ""
if not no_preference:
    try:
        pharmacies = load_pharmacies()
    except Exception as e:
        pharmacies = []
        st.warning(f"Could not load the pharmacy directory ({e}). Enter a name instead.")

    if pharmacies:
        selected_pharmacy = st.selectbox(
            "Search and select your pharmacy",
            pharmacies,
            index=None,
            format_func=pharmacy_label,
            placeholder="Type a pharmacy name, address, or city",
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

switch_pharmacy = st.radio(
    "Some plans offer lower prescription costs at certain preferred pharmacies.",
    ["Yes", "No", "I'm not sure"],
    index=None
)

st.divider()

# Navigation
back_col, continue_col = st.columns([1, 3])

with back_col:
    if st.button("Back"):
        st.switch_page("pages/2_Medications.py")

with continue_col:
    if st.button("Continue", use_container_width=True):

        if not pharmacy.strip() and not no_preference:
            st.error("Please enter a pharmacy or select that you don't have a preference.")

        elif switch_pharmacy is None:
            st.error("Please answer whether you would consider a different pharmacy.")

        else:
            st.session_state.pharmacy = (
                "No preference" if no_preference else pharmacy.strip()
            )
            st.session_state.pharmacy_location = (
                pharmacy_location_record(selected_pharmacy)
                if selected_pharmacy and not no_preference
                else None
            )
            st.session_state.no_pharmacy_preference = no_preference
            st.session_state.switch_pharmacy = switch_pharmacy

            st.switch_page("pages/4_Plan_Preferences.py")
