import json

import altair as alt
import requests
import streamlit as st

from utils import llm_api
from utils.estimate import EXTRA_HELP, drug_names, estimate, pharmacy_savings
from utils.intake_data import collect_intake_data
from utils.ranking import add_savings, rank_plans

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# flags shown as "things to check" with the plan. not_covered and out of network are already in the
# reasons, extra help and not_included are the same on every plan so they're shown once at the top
CHECK = ("prior_authorization", "step_therapy", "over_quantity_limit", "indication_coverage")
SHOWN_ELSEWHERE = ("not_covered", "pharmacy_out_of_network", "extra_help_not_applied", "not_included")


def monthly(x):
    return "—" if x is None else f"${x:,.2f}"


def yearly(x):
    return "—" if x is None else f"${x:,.0f}"


def flag_lines(plan, codes, names):
    lines = []
    for f in plan["flags"]:
        if f["code"] in codes:
            line = f"**{names.get(f['medication'], f['medication'])}:** {f['message']}" if f["medication"] else f["message"]
            if line not in lines:
                lines.append(line)
    return lines


def month_chart(plan):
    rows = [{"Month": m, "Cost": float(t)} for m, t in zip(MONTHS, plan["facts"]["monthly_totals"])]
    chart = alt.Chart(alt.Data(values=rows)).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        x=alt.X("Month:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Cost:Q", title="Dollars", axis=alt.Axis(format="$,.0f", grid=True)),
        tooltip=[alt.Tooltip("Month:N"), alt.Tooltip("Cost:Q", title="Premium + drugs", format="$,.2f")],
    ).properties(height=260)
    st.altair_chart(chart, width="stretch")


def show_plan(plan, extra_help, names, chart=False):
    f = plan["facts"]
    st.subheader(f"{plan['rank']}. {plan['plan_name']}")
    st.caption(f"{plan['plan_type']} plan · {plan['group_label']}")
    has_drugs = bool(f["annual_drug_cost"]) or bool(f["drugs_not_covered"])

    c1, c2, c3 = st.columns(3)
    if extra_help:
        c1.metric("Monthly premium with Extra Help", monthly(f["extra_help_monthly_premium"]))
        c2.metric("Your copay per refill", "$5.10 to $12.65", help="With Extra Help in 2026: up to $5.10 for generic drugs and $12.65 for brand drugs.")
        c3.metric("Monthly premium without Extra Help", monthly(f["monthly_premium"]))
    else:
        c1.metric("Monthly premium", monthly(f["monthly_premium"]))
        c2.metric("Your drug costs for the year", yearly(f["annual_drug_cost"]))
        c3.metric("Estimated total for the year", yearly(f["annual_total"]))

    st.markdown("**Why it's here**")
    st.markdown("\n".join(f"- {r['text']}" for r in plan["reasons"]))

    checks = flag_lines(plan, CHECK, names)
    if checks:
        st.markdown("**Things to check with the plan**")
        st.markdown("\n".join(f"- {line}" for line in checks))

    if chart and not extra_help and has_drugs and f["monthly_totals"]:
        st.markdown("**What you'd pay each month (premium + drugs)**")
        month_chart(plan)
        notes = []
        if f["deductible"]:
            notes.append(f"early in the year you pay the {yearly(f['deductible'])} deductible before the plan starts sharing costs")
        notes.append("some months have two refills")
        if f["cap_reached_on"]:
            notes.append("once your costs reach $2,100 for the year, you pay $0 for your drugs for the rest of the year")
        st.caption("Some months cost more: " + "; ".join(notes) + ".")

    details = flag_lines(plan, [f["code"] for f in plan["flags"] if f["code"] not in CHECK + SHOWN_ELSEWHERE], names)
    with st.expander("How we estimated this plan"):
        if not extra_help:  # no deductible with extra help
            st.write(f"Deductible: {yearly(f['deductible'])}.")
        if has_drugs:
            st.write("Your pharmacy is " + {"preferred": "a preferred pharmacy for this plan (lower prices)",
                                            "standard": "a standard pharmacy for this plan",
                                            "out_of_network": "not in this plan's network"}.get(f["pharmacy_status"], "—") + ".")
        if f["star_rating"] is not None:
            st.write(f"Medicare quality rating: {f['star_rating']} out of 5 stars.")
        for line in details:
            st.markdown(f"- {line}")


st.title("Your PlanWise recommendations")

result = estimate(st.session_state)
if result.get("errors"):
    st.error("We couldn't estimate your costs with these answers. Please go back and check them.")
    with st.expander("Details"):
        for e in result["errors"]:
            st.write(e)
    if st.button("Start over"):
        st.switch_page("pages/1_About_You.py")
    st.stop()

extra_help = EXTRA_HELP.get(st.session_state.get("assistance")) == "Yes"
names = drug_names(st.session_state)
ranking = rank_plans(result, priority=st.session_state.get("plan_priority", "cost"), extra_help=extra_help, names=names)
with st.spinner("Checking pharmacies near you..."):
    add_savings(ranking, pharmacy_savings(st.session_state))
st.session_state.ranking = ranking  # the llm report uses this

st.write(
    "We compared the 12 Medicare drug plans available in Michigan using your medications, "
    "your pharmacy and what matters most to you."
)

# what this estimate does and doesn't include
limits = ["These are estimates from Medicare's 2026 plan data, not price quotes. Your real costs may be different."]
if extra_help:
    limits.append(
        "You get Extra Help, which lowers your costs a lot. PlanWise can't estimate drug costs with Extra Help yet, "
        "so we compare plans by their premium with Extra Help. With Extra Help, each refill costs at most "
        "$5.10 for generic drugs and $12.65 for brand drugs."
    )
left_out = [names.get(n, n) for n in result.get("not_included", [])]
if left_out:
    limits.append(f"We couldn't include {', '.join(left_out)} in the estimates. Ask each plan what it would cost.")
if not result["normalized_intake"]["tier1"]["medications"] and not left_out:
    limits.append("You didn't add any medications, so plans are compared by premium only.")
st.info("\n\n".join(limits))

# plain-language summary. it's made once per set of answers and kept in the session
if llm_api.provider() != "off":
    st.header("Your results in plain words")
    facts = llm_api.report_facts(ranking, names, st.session_state.get("cost_preference"), result.get("not_included", []))
    key = json.dumps(facts, sort_keys=True, default=str)
    saved = st.session_state.get("report")
    with st.container(border=True):
        if saved and saved["key"] == key:
            st.markdown(saved["text"])
        else:
            try:
                with st.spinner("Writing your summary. This can take up to a minute..."):
                    stream = llm_api.stream_report(facts)
                    text = st.write_stream(stream)
                saved = st.session_state.report = {"key": key, "text": text}
            except (llm_api.LLMUnavailable, requests.RequestException) as error:
                saved = None
                st.write("The plain-language summary isn't available right now. Everything below has the same information.")
                st.caption(str(error))
        if saved:
            off = llm_api.check_amounts(saved["text"], facts)
            if off:
                st.warning("Some amounts in this summary don't match our estimates ("
                           + ", ".join(f"${a:,}" for a in off) + "). Use the numbers in the plan details below.")
            st.caption("Written by an AI model from the estimates below. It can make mistakes, so check the details.")

st.divider()

plans = ranking["plans"]
covered = [p for p in plans if p["group"] == 1]
best = covered[0] if covered else plans[0]

st.header("Your best match" if covered else "Closest match")
if not covered:
    st.warning("None of the plans cover all your drugs. The plans below are ordered by how many of your drugs they cover, then by cost.")
with st.container(border=True):
    show_plan(best, extra_help, names, chart=True)

others = [p for p in covered if p is not best][:2]
if others:
    st.divider()
    st.header("Other plans to consider")
    for p in others:
        with st.container(border=True):
            show_plan(p, extra_help, names)

st.divider()
st.header("All 12 plans")
st.caption(" ".join(ranking["method"]))
st.dataframe([{
    "Rank": p["rank"],
    "Plan": p["plan_name"],
    "Coverage": p["group_label"],
    **({"Premium with Extra Help": monthly(p["facts"]["extra_help_monthly_premium"])} if extra_help else {}),
    "Monthly premium": monthly(p["facts"]["monthly_premium"]),
    "Estimated total for the year": yearly(p["facts"]["annual_total"]),
    "Stars": p["facts"]["star_rating"],
} for p in plans], width="stretch", hide_index=True)
rest = [p for p in plans if p is not best and p not in others]
with st.expander("Details for the other plans"):
    for p in rest:
        show_plan(p, extra_help, names)
        st.divider()

st.divider()
st.header("Before choosing a plan")
st.write(
    "Check that the plan covers your medications and works with your pharmacy before you enroll. "
    "You can look up any plan on Medicare's Plan Finder at medicare.gov/plan-compare or call 1-800-MEDICARE (1-800-633-4227)."
)
st.caption("PlanWise is an educational comparison tool and does not enroll you in a Medicare plan.")

# Temporary intake review for testing
intake_data = collect_intake_data(st.session_state)
with st.expander("Review your intake answers (testing)"):
    st.json(intake_data, expanded=False)
    st.markdown("**Ranking data for the report**")
    st.json(ranking, expanded=False)
