
import streamlit as st
from utils.intake_data import collect_intake_data
from utils.cost_engine_adapter import build_backend_profile

# Backend scripts directory must be added to sys.path
# before importing medication_mapping.
import sys
from pathlib import Path

BACKEND_SCRIPTS = (
    Path(__file__).resolve().parents[1]
    / "planwise_data"
    / "scripts"
)

if str(BACKEND_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(BACKEND_SCRIPTS))

from medication_mapping import compare_mapped_profile


st.title("Your PlanWise recommendations")

st.write(
    "We've compared available Medicare Part D plans based on "
    "your medications, pharmacy preferences, and priorities."
)

# --------------------------------------------------
# 1. Collect intake answers
# --------------------------------------------------

intake_data = collect_intake_data(st.session_state)


# --------------------------------------------------
# 2. Review intake answers (testing)
# --------------------------------------------------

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
                    f"**{med.get('name', 'Medication')}** — "
                    f"{med.get('dosage', '')}, "
                    f"{med.get('frequency', '')}, "
                    f"{med.get('quantity', '')} "
                    f"{med.get('quantity_unit', '')}, "
                    f"{med.get('days_supply', '')}"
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


st.divider()


# --------------------------------------------------
# 3. Confirm backend assumptions
# --------------------------------------------------

st.header("A few final details")

st.write(
    "Please confirm the following details before we calculate "
    "your plan estimates."
)

michigan_confirmed = st.checkbox(
    "I confirm that I live in Michigan.",
    key="michigan_residency_confirmed"
)

extra_help_confirmed = st.checkbox(
    "I confirm that I do not receive Medicare Extra Help.",
    key="no_extra_help_confirmed"
)

year_round_confirmed = st.checkbox(
    "I expect to use the medications listed year-round.",
    key="year_round_confirmed"
)

st.caption(
    "The current comparison model supports Michigan residents "
    "without Extra Help who use listed medications year-round."
)


# --------------------------------------------------
# 4. Run backend comparison
# --------------------------------------------------

st.divider()

st.header("Your plan comparison")

if st.button("Calculate my plan estimates", type="primary"):

    if not michigan_confirmed:
        st.error("Please confirm Michigan residency.")

    elif not extra_help_confirmed:
        st.error(
            "The current comparison model only supports people "
            "who do not receive Extra Help."
        )

    elif (
        not year_round_confirmed
        and not st.session_state.get("no_medications", False)
        and st.session_state.get("medications", [])
    ):
        st.error(
            "Please confirm year-round use of your listed medications."
        )

    else:
        try:
            with st.spinner(
                "Validating your information and comparing available plans..."
            ):

                profile, ndc_sources = build_backend_profile(
                    intake_data,
                    michigan_residency_confirmed=michigan_confirmed,
                    no_extra_help_confirmed=extra_help_confirmed,
                    year_round_confirmed=(
                        year_round_confirmed
                        or st.session_state.get("no_medications", False)
                    )
                )

                result = compare_mapped_profile(
                    profile,
                    ndc_sources=ndc_sources
                )

                st.session_state["planwise_comparison"] = result

        except Exception as exc:
            st.session_state.pop("planwise_comparison", None)
            st.error("We couldn't complete your plan comparison.")
            st.exception(exc)


# --------------------------------------------------
# 5. Display backend results
# --------------------------------------------------

result = st.session_state.get("planwise_comparison")

if result:

    engine_result = result.get("engine_result", {})

    if engine_result.get("status") == "invalid_or_unsupported_input":

        st.error("Some of your information could not be validated.")

        for error in engine_result.get("errors", []):
            st.write(f"- {error}")

    else:

        st.success("Your plan comparison has finished.")

        st.subheader("Comparison results")

        # Temporary output until we build the recommendation cards.
        st.json(engine_result)

        with st.expander("Medication mapping audit (testing)"):
            st.json(result.get("mapping_audit", []))

else:

    st.info(
        "Your plan comparison will appear here after you calculate "
        "your estimates."
    )


st.divider()


# --------------------------------------------------
# 6. Important reminders
# --------------------------------------------------

st.header("Before choosing a plan")

st.write(
    "Remember to verify medication coverage, pharmacy participation, "
    "and current plan details before enrolling."
)

st.caption(
    "PlanWise is an educational comparison tool and does not enroll "
    "you in a Medicare plan. Cost estimates are based on CMS data "
    "and may differ from your actual pharmacy costs."
)






###########################################################################################################################
# import streamlit as st
# from utils.intake_data import collect_intake_data

# st.title("Your PlanWise recommendations")


# st.write(
#     "We've compared available Medicare Part D plans based on "
#     "your medications, pharmacy preferences, and priorities."
# )

# # Collect all intake answers into one organized dictionary
# intake_data = collect_intake_data(st.session_state)

# # Temporary intake review for testing
# with st.expander("Review your intake answers (testing)"):

#     st.subheader("About you")

#     st.write(f"**ZIP code:** {st.session_state.get('zip_code', 'Not provided')}")
#     st.write(f"**Medicare assistance:** {st.session_state.get('assistance', 'Not provided')}")
#     st.write(f"**First Part D enrollment:** {st.session_state.get('part_d_experience', 'Not provided')}")

#     st.divider()

#     st.subheader("Medications")

#     if st.session_state.get("no_medications", False):
#         st.write("No current prescription medications.")
#     else:
#         medications = st.session_state.get("medications", [])

#         if medications:
#             for med in medications:
#                 st.write(
#                     f"**{med['name']}** — {med['dosage']}, "
#                     f"{med['frequency']}, {med['quantity']} "
#                     f"{med['quantity_unit']}, {med['days_supply']}"
#                 )
#         else:
#             st.write("No medications entered.")

#     with st.expander("View structured intake data (testing)"):
#         st.json(intake_data)
    
#     st.divider()

#     st.subheader("Pharmacy preferences")

#     st.write(f"**Preferred pharmacy:** {st.session_state.get('pharmacy', 'Not provided')}")
#     st.write(f"**Willing to switch pharmacies:** {st.session_state.get('switch_pharmacy', 'Not provided')}")

#     st.divider()

#     st.subheader("Plan preferences")

#     st.write(f"**Cost priority:** {st.session_state.get('cost_preference', 'Not provided')}")


# st.divider()


# # Recommended plan
# st.header("Your recommended plan")

# st.info(
#     "Your best-fit plan will appear here. PlanWise will explain "
#     "why this plan was selected based on your answers."
# )

# # Estimated costs
# st.subheader("Understanding your estimated costs")

# cost_col1, cost_col2, cost_col3 = st.columns(3)

# with cost_col1:
#     st.metric("Monthly premium", "—")

# with cost_col2:
#     st.metric("Estimated annual medication cost", "—")

# with cost_col3:
#     st.metric("Estimated annual total", "—")

# st.caption(
#     "Cost estimates will be calculated using your medication list "
#     "and available plan information. Actual costs may vary."
# )

# st.divider()

# # Why this plan?
# st.header("Why this plan may be a good fit")

# st.write("Your recommendation will explain:")

# st.markdown(
#     """
#     - How well the plan covers your medications
#     - Whether your preferred pharmacy is in the plan's network
#     - How the plan aligns with your cost preferences
#     - Any restrictions or potential coverage concerns
#     """
# )

# st.divider()

# # Alternative plans
# st.header("Other plans to consider")

# st.write(
#     "We'll also show alternative plans so you can compare "
#     "their costs, coverage, and tradeoffs."
# )

# st.info("Alternative plan comparisons will appear here.")

# st.divider()

# # Important reminders
# st.header("Before choosing a plan")

# st.write(
#     "Remember to verify medication coverage, pharmacy participation, "
#     "and current plan details before enrolling."
# )

# st.caption(
#     "PlanWise is an educational comparison tool and does not enroll "
#     "you in a Medicare plan."
# )
