
import streamlit as st
from utils.intake_data import collect_intake_data
from utils.estimate import EXTRA_HELP, estimate, pharmacy_savings
from utils.ranking import add_savings, rank_plans

st.title("Your PlanWise recommendations")


st.write(
    "We've compared available Medicare Part D plans based on "
    "your medications, pharmacy preferences, and priorities."
)

# Collect all intake answers into one organized dictionary
intake_data = collect_intake_data(st.session_state)

# Temporary intake review for testing
with st.expander("Review your intake answers (testing)"):

    st.subheader("About you")

    st.write(f"**ZIP code:** {st.session_state.get('zip_code', 'Not provided')}")
    st.write(f"**Medicare assistance:** {st.session_state.get('assistance', 'Not provided')}")
    st.write(f"**First Part D enrollment:** {st.session_state.get('part_d_experience', 'Not provided')}")

    st.divider()

    st.subheader("Medications")

    if st.session_state.get("no_medications", False):
        st.write("No current prescription medications.")
    else:
        medications = st.session_state.get("medications", [])

        if medications:
            for med in medications:
                st.write(
                    f"**{med['name']}** — {med['dosage']}, "
                    f"{med['frequency']}, {med['quantity']} "
                    f"{med['quantity_unit']}, {med['days_supply']}"
                )
        else:
            st.write("No medications entered.")

    with st.expander("View structured intake data (testing)"):
        st.json(intake_data)
    
    st.divider()

    st.subheader("Pharmacy preferences")

    st.write(f"**Preferred pharmacy:** {st.session_state.get('pharmacy', 'Not provided')}")
    st.write(f"**Willing to switch pharmacies:** {st.session_state.get('switch_pharmacy', 'Not provided')}")

    st.divider()

    st.subheader("Plan preferences")

    st.write(f"**Cost priority:** {st.session_state.get('cost_preference', 'Not provided')}")
    st.write(f"**What matters most:** {st.session_state.get('plan_priority', 'Not provided')}")


# cost engine results and the ranking. the real results layout comes next
result = estimate(st.session_state)
with st.expander("Ranked plans (testing)"):
    if result.get("errors"):
        st.error("The cost engine couldn't use these answers: " + "; ".join(result["errors"]))
    else:
        ranking = rank_plans(
            result,
            priority=st.session_state.get("plan_priority", "cost"),
            extra_help=EXTRA_HELP.get(st.session_state.get("assistance")) == "Yes",
        )
        with st.spinner("Checking pharmacies near you..."):
            add_savings(ranking, pharmacy_savings(st.session_state))
        for line in ranking["method"]:
            st.caption(line)
        rows = [{
            "Rank": p["rank"],
            "Plan": p["plan_name"],
            "Group": p["group_label"],
            "Yearly total": p["facts"]["annual_total"],
            "Premium with Extra Help": p["facts"]["extra_help_monthly_premium"],
            "Stars": p["facts"]["star_rating"],
            "Why": " ".join(r["text"] for r in p["reasons"]),
        } for p in ranking["plans"]]
        st.dataframe(rows, use_container_width=True, hide_index=True)
        with st.expander("Ranking data for the report (testing)"):
            st.json(ranking, expanded=False)


st.divider()


# Recommended plan
st.header("Your recommended plan")

st.info(
    "Your best-fit plan will appear here. PlanWise will explain "
    "why this plan was selected based on your answers."
)

# Estimated costs
st.subheader("Understanding your estimated costs")

cost_col1, cost_col2, cost_col3 = st.columns(3)

with cost_col1:
    st.metric("Monthly premium", "—")

with cost_col2:
    st.metric("Estimated annual medication cost", "—")

with cost_col3:
    st.metric("Estimated annual total", "—")

st.caption(
    "Cost estimates will be calculated using your medication list "
    "and available plan information. Actual costs may vary."
)

st.divider()

# Why this plan?
st.header("Why this plan may be a good fit")

st.write("Your recommendation will explain:")

st.markdown(
    """
    - How well the plan covers your medications
    - Whether your preferred pharmacy is in the plan's network
    - How the plan aligns with your cost preferences
    - Any restrictions or potential coverage concerns
    """
)

st.divider()

# Alternative plans
st.header("Other plans to consider")

st.write(
    "We'll also show alternative plans so you can compare "
    "their costs, coverage, and tradeoffs."
)

st.info("Alternative plan comparisons will appear here.")

st.divider()

# Important reminders
st.header("Before choosing a plan")

st.write(
    "Remember to verify medication coverage, pharmacy participation, "
    "and current plan details before enrolling."
)

st.caption(
    "PlanWise is an educational comparison tool and does not enroll "
    "you in a Medicare plan."
)
