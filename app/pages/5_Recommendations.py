"""Results page. Goes in the order people ask: which plan should I look at, how does it compare,
what will my year look like, what do I do next. Reference material is at the bottom.
What's shown comes from utils/results.py, which the pdf uses too."""
import altair as alt
import streamlit as st

from utils import llm_api, report, results
from utils.estimate import EXTRA_HELP, drug_names, estimate, med_summary, pharmacy_savings, unlisted_drugs
from utils.intake_data import collect_intake_data
from utils.pdf_report import make_pdf
from utils.ranking import add_savings, rank_plans
from utils.settings import DEBUG

G = results.GLOSSARY


def md(text):
    """Streamlit reads text between two $ as a math formula, so escape them."""
    return str(text).replace("$", "\\$")


def text_color():
    """Chart text in the theme's text color, the default is black even on the dark theme."""
    return "#efefef" if st.context.theme.type == "dark" else "#191919"


def shown(rows, field):
    """A $0 bar has no length and looks like it's missing, so draw it as a small stub.
    The label and tooltip still say $0."""
    top = max(r[field] for r in rows) or 1
    for r in rows:
        r["shown"] = max(r[field], top * 0.012)
    return top


def compare_chart(rows, title):
    groups = list(dict.fromkeys(r["group"] for r in rows))
    colors = [next(r["color"] for r in rows if r["group"] == g) for g in groups]
    top = shown(rows, "value")
    base = alt.Chart(alt.Data(values=rows)).encode(
        y=alt.Y("plan:N", sort=[r["plan"] for r in rows], title=None, axis=alt.Axis(labelLimit=340, labelFontSize=13)))
    bars = base.mark_bar(cornerRadiusEnd=4, size=18).encode(
        x=alt.X("shown:Q", title=title, scale=alt.Scale(domain=[0, top * 1.2]), axis=alt.Axis(format="$,.0f", tickCount=5)),
        color=alt.Color("group:N", scale=alt.Scale(domain=groups, range=colors),
                        legend=alt.Legend(title=None, orient="top", labelFontSize=13)),
        tooltip=[alt.Tooltip("plan:N", title="Plan"), alt.Tooltip("label:N", title=title),
                 alt.Tooltip("group:N", title="Coverage"), alt.Tooltip("stars:N", title="Stars")])
    labels = base.mark_text(align="left", dx=6, fontSize=14, color=text_color()).encode(x="shown:Q", text="label:N")
    st.altair_chart((bars + labels).properties(height=34 * len(rows) + 40), width="stretch")


def month_chart(rows):
    phases = list(dict.fromkeys(r["phase"] for r in rows))
    colors = [next(r["color"] for r in rows if r["phase"] == ph) for ph in phases]
    for r in rows:
        r["short"] = f"${r['cost']:,.0f}"
    shown(rows, "cost")
    base = alt.Chart(alt.Data(values=rows)).encode(x=alt.X("month:N", sort=None, title=None, axis=alt.Axis(labelAngle=0, labelFontSize=13)))
    bars = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        y=alt.Y("shown:Q", title="Premium + drugs", axis=alt.Axis(format="$,.0f", tickCount=4)),
        color=alt.Color("phase:N", scale=alt.Scale(domain=phases, range=colors),
                        legend=alt.Legend(title=None, orient="top", labelFontSize=13)),
        tooltip=[alt.Tooltip("month:N", title="Month"), alt.Tooltip("label:N", title="Premium + drugs"),
                 alt.Tooltip("phase:N", title="Part of the year")])
    labels = base.mark_text(dy=-9, fontSize=13, color=text_color()).encode(y="shown:Q", text="short:N")
    st.altair_chart((bars + labels).properties(height=300), width="stretch")


def best_card(best, ranking, text, reworded, current):
    f = best["facts"]
    extra_help, has_drugs = ranking["extra_help"], ranking["has_drugs"]
    with st.container(border=True):
        st.caption("YOUR BEST MATCH" if best["group"] == 1 or not has_drugs else "CLOSEST MATCH, NO PLAN COVERS ALL YOUR DRUGS")
        st.subheader(best["plan_name"])
        st.markdown(f"Quality rating {results.stars(f['star_rating'])}", help=G["Stars"])

        c1, c2, c3 = st.columns(3)
        if extra_help:
            c1.metric("Premium with Extra Help", results.monthly(f["extra_help_monthly_premium"]), help=G["Extra Help"])
            c2.metric("Copay per refill", "$5.10 to $12.65", help="With Extra Help in 2026: at most $5.10 for generic drugs and $12.65 for brand drugs.")
            c3.metric("Premium without Extra Help", results.monthly(f["monthly_premium"]), help=G["Premium"])
        elif not has_drugs:
            c1.metric("Monthly premium", results.monthly(f["monthly_premium"]), help=G["Premium"])
            c2.metric("Premiums for the year", results.yearly(f["annual_premium"]))
            c3.metric("Quality rating", "—" if f["star_rating"] is None else f"{f['star_rating']} of 5", help=G["Stars"])
        else:
            c1.metric("Estimated total for the year", results.yearly(f["annual_total"]), help=G["Yearly total"])
            c2.metric("Monthly premium", results.monthly(f["monthly_premium"]), help=G["Premium"])
            c3.metric("Your drug costs for the year", results.yearly(f["annual_drug_cost"]), help=G["Drug costs"])

        lines = [("✅ " if ok else "⚠️ ") + t for ok, t in results.checks(best, ranking, names)]
        versus = results.versus_current(ranking, current)
        if versus:
            lines.append("📌 " + versus)
        if lines:
            st.markdown(md("  \n".join(lines)))
        if text:
            st.markdown(md(text))
        if reworded:
            st.caption("The plain-language parts of this page were reworded by an AI model so they're easier to read. "
                       "The plans, their order and all the numbers come from our estimates.")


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
not_included = result.get("not_included", [])
unlisted = unlisted_drugs(st.session_state)  # typed in, not on any plan's drug list
ranking = rank_plans(result, priority=st.session_state.get("plan_priority", "cost"), extra_help=extra_help, names=names)
with st.spinner("Checking pharmacies near you..."):
    add_savings(ranking, pharmacy_savings(st.session_state))
st.session_state.ranking = ranking
st.session_state.not_included = not_included  # for the helper

# plain-language report. code writes it (utils/report.py) and the llm rewrites it to read easier.
# it's made once per set of answers and kept in the session
key = (report.build(ranking, names, not_included, unlisted)[0], llm_api.provider(), llm_api.model())
saved = st.session_state.get("report")
if not saved or saved["key"] != key:
    try:
        with st.spinner("Writing your summary. This can take up to a minute..."):
            saved = report.write(ranking, names, not_included, unlisted=unlisted)
    except llm_api.LLMUnavailable as error:
        draft, values = report.build(ranking, names, not_included, unlisted)
        saved = {"text": report.fill(draft, values), "source": "draft", "problems": [], "draft": draft, "error": str(error)}
    saved["key"] = key
    st.session_state.report = saved
sections = report.sections(saved["text"])
reworded = saved["source"] != "draft"

st.write("We compared the 12 Medicare drug plans available in Michigan using your medications, "
         "your pharmacy and what matters most to you. These are estimates from 2026 plan data, not price quotes.")

# what they told us, with a way to change each answer without starting over
current = st.session_state.get("current_plan")
meds = st.session_state.get("medications", [])
answers = [
    ("ZIP code", st.session_state.get("zip_code", ""), "pages/1_About_You.py"),
    ("Help with costs", st.session_state.get("assistance", "") + (" (Extra Help)" if extra_help else ""), "pages/1_About_You.py"),
    ("Medications", "; ".join(med_summary(m) for m in meds)
     or "None", "pages/2_Medications.py"),
    ("Pharmacy", st.session_state.get("pharmacy", ""), "pages/3_Pharmacy.py"),
    ("What matters most", st.session_state.get("plan_priority", "Lowest cost for the year"), "pages/4_Plan_Preferences.py"),
]
if st.session_state.get("part_d_experience") != "Yes":
    answers.append(("Your plan now", current["plan_name"] if current else "Not given", "pages/4_Plan_Preferences.py"))
with st.expander("What you told us (check or change your answers)"):
    for i, (label, value, page) in enumerate(answers):
        c1, c2, c3 = st.columns([1.3, 4, 1], vertical_alignment="center")
        c1.markdown(f"**{label}**")
        c2.markdown(md(value))
        if c3.button("Change", key=f"change_{i}"):
            st.switch_page(page)

# 1. which plan to look at
top = results.top_plans(ranking)
best = top[0]
best_card(best, ranking, sections.get("Your best match"), reworded, current)
for note in results.notes(ranking, names, not_included, unlisted):
    st.info(md(note), icon="ℹ️")

# 2. how it compares
rows, title = results.compare_rows(ranking, current)
st.header(f"How the {len(rows)} plans compare")
st.caption("Ranked from your best match down. Plans that cover all your drugs come first. Hover over a bar for details.")
compare_chart(rows, title)
if results.tie_note(ranking):
    st.caption(md(results.tie_note(ranking)))
if sections.get("Other plans to consider"):
    st.markdown(md(sections["Other plans to consider"]))

# 3. top plans next to each other
st.header("Your top plans side by side")
table = results.side_by_side(top, ranking, names)
header, *body = table
lines = ["| | " + " | ".join(f"**{n}**" for n in header[1]) + " |", "|---" * (len(top) + 1) + "|"]
lines += [f"| **{label}** | " + " | ".join(values) + " |" for label, values in body]
st.markdown(md("\n".join(lines)))
with st.expander("What these words mean"):
    st.markdown(md("\n".join(f"- **{term}:** {meaning}" for term, meaning in G.items())))

# 4. the year month by month, only when we have drug costs
if ranking["has_drugs"] and not extra_help and results.month_rows(best):
    st.header("Your year, month by month")
    choices = {p["plan_name"]: p for p in top}
    picked = st.segmented_control("Plan", list(choices), default=best["plan_name"], label_visibility="collapsed")
    plan = choices.get(picked, best)
    month_chart(results.month_rows(plan))
    st.caption(md(results.month_note(plan)))

# 5. what to do next
st.header("Before you enroll")
if sections.get("Questions to ask before you enroll"):
    st.markdown("**Questions to ask the plan or 1-800-MEDICARE**")
    st.markdown(md(sections["Questions to ask before you enroll"]))
st.markdown("**When and how to enroll**")
st.markdown("\n".join(f"- {line}" for line in results.ENROLL))
st.warning(results.DATA_YEAR_NOTE, icon="📅")
st.caption("PlanWise is an educational comparison tool and does not enroll you in a plan.")

pdf = make_pdf(ranking, sections, [(label, value) for label, value, _ in answers], names, not_included, reworded, current, unlisted)
st.download_button("Download this report (PDF)", data=pdf,
                   file_name="planwise_report.pdf", mime="application/pdf", type="primary", icon=":material/download:")

# 6. reference, collapsed
st.divider()
with st.expander(f"All {len(rows)} plans"):
    money_label = "Premium with Extra Help" if extra_help else "Yearly total" if ranking["has_drugs"] else "Monthly premium"
    st.dataframe([{
        "Rank": p["rank"],
        "Plan": p["plan_name"],
        "Coverage": p["group_label"],
        money_label: r["value"] if r["label"] != "No estimate" else None,
        "Monthly premium": float(p["facts"]["monthly_premium"]),
        "Deductible": float(p["facts"]["deductible"]) if p["facts"]["deductible"] is not None else None,
        "Approval steps": len(results.approval_steps(p)),
        "Stars": float(p["facts"]["star_rating"]) if p["facts"]["star_rating"] is not None else None,
    } for p, r in zip(ranking["plans"], rows)], width="stretch", hide_index=True, column_config={
        money_label: st.column_config.NumberColumn(format="dollar"),
        "Monthly premium": st.column_config.NumberColumn(format="dollar"),
        "Deductible": st.column_config.NumberColumn(format="dollar"),
    })
with st.expander("How we ranked the plans"):
    st.markdown(md("\n".join(f"- {line}" for line in ranking["method"])))
with st.expander("About these estimates"):
    st.markdown(md("\n".join(f"- {line}" for line in results.ABOUT)))

# for us, only with PLANWISE_DEBUG=1
if DEBUG:
    intake_data = collect_intake_data(st.session_state)
    with st.expander("Review your intake answers (testing)"):
        st.json(intake_data, expanded=False)
        st.markdown("**Ranking data for the report**")
        st.json(ranking, expanded=False)
        st.markdown(f"**Summary:** {saved['source']}, model {llm_api.provider()} {llm_api.model()}")
        st.json({k: v for k, v in saved.items() if k != "key"}, expanded=False)
