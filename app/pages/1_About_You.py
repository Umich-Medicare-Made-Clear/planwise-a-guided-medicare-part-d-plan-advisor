
import streamlit as st

from utils.pharmacy_directory import zip_location

st.title("A little about you")
st.write("Let's start with a few questions to help us find plans available in your area.")

st.divider()

# answers are filled back in if they come back to change something
saved = st.session_state


def index_of(options, key):
    return options.index(saved[key]) if saved.get(key) in options else None


# ZIP code. it has to be a Michigan ZIP, so we don't ask separately if they live in Michigan
st.subheader("Where do you live?")

zip_code = st.text_input(
    "ZIP code",
    value=saved.get("zip_code", ""),
    max_chars=5,
    placeholder="Enter your 5-digit ZIP code",
    help="We use this to find pharmacies near you. PlanWise covers Michigan for now."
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
    index=index_of(assistance_options, "assistance")
)

# Part D Experience
st.divider()

st.subheader("Medicare Part D experience")

experience_options = ["Yes", "No", "I'm not sure"]
part_d_experience = st.radio(
    "Is this your first time enrolling in a Medicare Part D prescription drug plan?",
    experience_options,
    index=index_of(experience_options, "part_d_experience")
)

st.divider()

# Show assistance note if applicable
if assistance is not None and assistance != "I don't receive any of these":
    st.info(
        "People with this assistance get Extra Help, which lowers premiums and copays. "
        "We'll compare plans by their premium with Extra Help. We can't estimate your drug costs with Extra Help yet."
    )

# Continue Button
if st.button("Continue to medications", use_container_width=True):

    if len(zip_code) != 5 or not zip_code.isdigit():
        st.error("Please enter a valid 5-digit ZIP code.")

    elif zip_location(zip_code) is None:
        st.error("We couldn't find that ZIP code in Michigan. Please check it. PlanWise only covers Michigan for now.")

    elif assistance is None:
        st.error("Please select an assistance option.")

    elif part_d_experience is None:
        st.error("Please answer the Medicare Part D question.")

    else:
        st.session_state.lives_in_michigan = "Yes"  # the ZIP is in Michigan
        st.session_state.zip_code = zip_code
        st.session_state.assistance = assistance
        st.session_state.part_d_experience = part_d_experience

        st.switch_page("pages/2_Medications.py")
