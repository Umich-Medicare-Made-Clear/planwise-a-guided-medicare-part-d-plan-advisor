
import streamlit as st

from utils.pharmacy_directory import zip_location

st.title("A little about you")
st.write("Let's start with a few questions to help us find plans available in your area.")

st.divider()

# State & ZIP Code
st.subheader("Where do you live?")

state = st.radio("Do you live in Michigan?", ["Yes", "No"], index=None, horizontal=True)

zip_code = st.text_input(
    "ZIP code",
    max_chars=5,
    placeholder="Enter your 5-digit ZIP code",
    help="We'll use this to identify Medicare Part D plans available in your area."
)

# Medicare Assistance
st.divider()

st.subheader("Do you currently receive any of the following assistance?")

st.write(
    "Some assistance programs can help lower your Medicare prescription drug costs."
)

assistance_options = [
    "Medicaid",
    "Supplemental Security Income (SSI)",
    "Medicare Savings Program",
    "Extra Help (Low-Income Subsidy)",
    "I don't receive any of these"
]

assistance = st.radio(
    "Select one option",
    assistance_options,
    index=None
)

# Part D Experience
st.divider()

st.subheader("Medicare Part D experience")

part_d_experience = st.radio(
    "Is this your first time enrolling in a Medicare Part D prescription drug plan?",
    ["Yes", "No", "I'm not sure"],
    index=None
)

st.divider()

# Show assistance warning if applicable
if assistance is not None and assistance != "I don't receive any of these":
    st.warning(
        "People with this assistance get Extra Help with drug costs. PlanWise doesn't include Extra Help yet, "
        "so our estimates will be higher than what you'd really pay. You can still continue."
    )

# Continue Button
if st.button("Continue to medications", use_container_width=True):

    if state != "Yes":
        st.error("This product is only valid for Michigan residents.")

    elif len(zip_code) != 5 or not zip_code.isdigit():
        st.error("Please enter a valid 5-digit ZIP code.")

    elif zip_location(zip_code) is None:
        st.error("We couldn't find that ZIP code in Michigan. Please check it.")

    elif assistance is None:
        st.error("Please select an assistance option.")

    elif part_d_experience is None:
        st.error("Please answer the Medicare Part D question.")

    else:
        st.session_state.lives_in_michigan = state
        st.session_state.zip_code = zip_code
        st.session_state.assistance = assistance
        st.session_state.part_d_experience = part_d_experience

        st.switch_page("pages/2_Medications.py")
