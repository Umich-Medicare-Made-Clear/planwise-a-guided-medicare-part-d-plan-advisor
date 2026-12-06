
import streamlit as st

from utils.ranking import PRIORITIES

st.title("What matters most to you?")
st.write(
    "A few more questions will help us understand what you value "
    "when having a prescription drug plan explained to you."
)

st.divider()

# Explanation Preference
st.subheader("Your explanation preferences")

exp_preference = st.radio(
    "Which would you prioritize when having plans explained to you?",
    [
        "Estimated annual total",
        "Monthly premium and prescription payments",
        "Why costs may vary during the year",
        "Balanced overview",
        "I'm not sure"
    ],
    index=None
)

st.divider()

# Ranking priority. it only picks between plans that cost about the same (see utils/ranking.py)
st.subheader("What matters most to you in a plan?")

priority = st.radio(
    "We'll still show the plans with the lowest cost first unless another plan costs about the same.",
    list(PRIORITIES),
    index=None
)

st.divider()

# Navigation
back_col, continue_col = st.columns([1, 3])

with back_col:
    if st.button("Back"):
        st.switch_page("pages/3_Pharmacy.py")

with continue_col:
    if st.button("Continue", use_container_width=True):

        if exp_preference is None:
            st.error("Please select a cost preference.")

        elif priority is None:
            st.error("Please choose what matters most to you.")

        else:
            st.session_state.cost_preference = exp_preference
            st.session_state.plan_priority = priority

            st.switch_page("pages/5_Recommendations.py")
