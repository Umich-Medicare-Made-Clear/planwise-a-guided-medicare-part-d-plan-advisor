
import streamlit as st

from utils.ranking import PRIORITIES, plan_list

st.title("What matters most to you?")
st.write("A last question or two to help us order the plans for you.")
saved = st.session_state  # answers are filled back in if they come back to change something

st.divider()

# Ranking priority. it only picks between plans that cost about the same (see utils/ranking.py)
st.subheader("What matters most to you in a plan?")

priority = st.radio(
    "We'll still show the plans with the lowest cost first unless another plan costs about the same.",
    list(PRIORITIES),
    index=list(PRIORITIES).index(saved["plan_priority"]) if saved.get("plan_priority") in PRIORITIES else None
)

st.divider()

# their plan now, to show how much more or less the best match would cost. skipped for first timers
current_plan = None
if saved.get("part_d_experience") != "Yes":
    st.subheader("Which Medicare drug plan do you have now? (optional)")
    plans = plan_list()
    names = [p["plan_name"] for p in plans]
    NONE = "I don't have one of these, or I'm not sure"
    have = saved.get("current_plan") or {}
    picked = st.selectbox(
        "It's on your plan member card. We'll show how much more or less the plans would cost than yours.",
        [NONE] + names,
        index=names.index(have["plan_name"]) + 1 if have.get("plan_name") in names else 0,
    )
    current_plan = plans[names.index(picked)] if picked != NONE else None
    st.divider()

# Navigation
back_col, continue_col = st.columns([1, 3])

with back_col:
    if st.button("Back"):
        st.switch_page("pages/3_Pharmacy.py")

with continue_col:
    if st.button("Continue", use_container_width=True):

        if priority is None:
            st.error("Please choose what matters most to you.")

        else:
            st.session_state.plan_priority = priority
            st.session_state.current_plan = current_plan

            st.switch_page("pages/5_Recommendations.py")
