"""What the results page and the pdf both show, worked out from the ranking (utils/ranking.py).
Keeping it here means the page and the pdf can't say different things."""
from decimal import Decimal

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# colors from the dataviz reference palette, slots 1 to 3 (checked for color blindness together).
# every chart also has labels, so color is never the only way to tell them apart
BLUE, ORANGE, AQUA, GRAY = "#257de0", "#f47230", "#00b894", "#9c9c9c"
GROUP_COLORS = {1: BLUE, 2: ORANGE, 3: GRAY}
PHASES = {"deductible": ("Paying the deductible", ORANGE), "sharing": ("Plan shares the cost", BLUE),
          "capped": ("After the $2,100 limit", AQUA)}

# plain meanings for the ⓘ next to each term
GLOSSARY = {
    "Premium": "What you pay the plan every month, even if you don't fill any prescriptions.",
    "Deductible": "What you pay for your drugs before the plan starts paying its share. Some plans don't use it for cheaper drugs.",
    "Drug costs": "What you'd pay at the pharmacy for your drugs over the year, with this plan.",
    "Yearly total": "Premiums for 12 months plus your drug costs. This is what we rank plans on.",
    "Most expensive month": "The month you'd pay the most, premium plus drugs. Often early in the year, while you pay the deductible.",
    "Approval steps": "Things the plan needs before it pays for a drug: prior authorization (the plan approves it first), "
                      "step therapy (try another drug first) or a quantity limit.",
    "Stars": "Medicare's quality rating for the plan, from 1 to 5 stars.",
    "$2,100 limit": "Once you've paid $2,100 for covered drugs in a year, you pay nothing more for them that year.",
    "Extra Help": "A Medicare program that lowers premiums and copays for people with limited income.",
}

STEP_NAMES = {"prior_authorization": "prior authorization", "step_therapy": "step therapy",
              "over_quantity_limit": "quantity limit", "indication_coverage": "only for some conditions"}


def yearly(x):
    return "—" if x is None else f"${x:,.0f}"


def monthly(x):
    return "—" if x is None else f"${x:,.2f}"


def stars(x):
    if x is None:
        return "Not rated yet"
    full = int(x)
    half = "½" if x - full >= Decimal("0.5") else ""
    return f"{'★' * full}{half} {x} out of 5"


def top_plans(ranking):
    """The best match and the next 2 plans from the same group."""
    plans = ranking["plans"]
    covered = [p for p in plans if p["group"] == 1]
    best = covered[0] if covered else plans[0]
    return [best] + [p for p in plans if p["group"] == best["group"] and p is not best][:2]


def approval_steps(plan, names=None):
    names = names or {}
    steps = []
    for f in plan["flags"]:
        if f["code"] in STEP_NAMES and f["medication"]:
            line = f"{names.get(f['medication'], f['medication'])}: {STEP_NAMES[f['code']]}"
            if line not in steps:
                steps.append(line)
    return steps


def uncovered_text(f):
    """"Farxiga 5 mg (covers the generic), Ozempic 4 mg (covers another version)" for a plan's drugs_not_covered."""
    generics, forms = f.get("generic_listed") or {}, f.get("other_form_listed") or {}
    return ", ".join(d + (" (covers the generic)" if d in generics else " (covers another version)" if d in forms else "")
                     for d in f["drugs_not_covered"])


def checks(plan, ranking, names=None):
    """Yes/no lines for the best match card, (ok, text)."""
    f = plan["facts"]
    out = []
    if ranking["has_drugs"]:
        if f["pharmacy_status"] == "out_of_network":
            out.append((False, "Doesn't take your pharmacy"))
        elif f["drugs_not_covered"]:
            out.append((False, "Doesn't cover " + uncovered_text(f)))
        elif plan["group"] == 1:
            out.append((True, "Covers all your drugs"))
        if f["pharmacy_status"] == "preferred":
            out.append((True, "Your pharmacy is a preferred pharmacy (lower prices)"))
        elif f["pharmacy_status"] == "standard":
            out.append((True, "Takes your pharmacy"))
        steps = approval_steps(plan, names)
        out.append((not steps, "No approval steps for your drugs" if not steps else "Approval steps: " + "; ".join(steps)))
    return out


def side_by_side(plans, ranking, names=None):
    """Rows for the top plans table: (label, [value per plan]). The label matches GLOSSARY when it has one."""
    extra_help, has_drugs = ranking["extra_help"], ranking["has_drugs"]
    rows = [("Plan", [p["plan_name"].replace(" (PDP)", "") for p in plans])]
    col = lambda fn: [fn(p["facts"], p) for p in plans]  # noqa: E731
    if not has_drugs:
        if extra_help:
            rows.append(("Premium with Extra Help", col(lambda f, p: monthly(f["extra_help_monthly_premium"]))))
        rows += [("Premium", col(lambda f, p: monthly(f["monthly_premium"]))),
                 ("Premiums for the year", col(lambda f, p: yearly(f["annual_premium"])))]
    elif extra_help:
        rows += [("Premium with Extra Help", col(lambda f, p: monthly(f["extra_help_monthly_premium"]))),
                 ("Premium without Extra Help", col(lambda f, p: monthly(f["monthly_premium"]))),
                 ("Copay per refill", col(lambda f, p: "$5.10 generic, $12.65 brand"))]
    else:
        rows += [("Yearly total", col(lambda f, p: yearly(f["annual_total"]))),
                 ("Premium", col(lambda f, p: monthly(f["monthly_premium"]) + " a month")),
                 ("Drug costs", col(lambda f, p: yearly(f["annual_drug_cost"]) + " a year")),
                 ("Deductible", col(lambda f, p: yearly(f["deductible"]))),
                 ("Most expensive month", col(lambda f, p: monthly(f["highest_month"])))]
    if has_drugs:
        rows.append(("Covers your drugs", col(lambda f, p: "Yes" if p["group"] == 1 else
                                              "No, not your pharmacy" if f["pharmacy_status"] == "out_of_network" else
                                              "No: " + uncovered_text(f) if f["drugs_not_covered"] else "—")))
        rows.append(("Approval steps", col(lambda f, p: "; ".join(approval_steps(p, names)) or "None")))
    rows.append(("Stars", col(lambda f, p: "—" if f["star_rating"] is None else f"{f['star_rating']} out of 5")))
    return rows


def plan_key(p):
    return (p["contract_id"], p["plan_id"], p["segment_id"])


def compare_rows(ranking, current=None):
    """One row per plan for the comparison bar chart. With Extra Help or no drugs it's the monthly premium.
    "premium" is the monthly premium for the tooltip when the bars show the yearly total."""
    extra_help, has_drugs = ranking["extra_help"], ranking["has_drugs"]
    if extra_help:
        field, title, money = "extra_help_monthly_premium", "Monthly premium with Extra Help", monthly
    elif not has_drugs:
        field, title, money = "monthly_premium", "Monthly premium", monthly
    else:
        field, title, money = "annual_total", "Estimated total for the year", yearly
    rows = []
    best = top_plans(ranking)[0]
    for p in ranking["plans"]:
        value = p["facts"][field]
        name = p["plan_name"].replace(" (PDP)", "")
        if p is best:
            name += " (best match)"
        if current and plan_key(p) == plan_key(current):
            name += " (your plan now)"
        rows.append({
            "rank": p["rank"], "plan": name,
            "value": float(value or 0), "label": money(value) if value is not None else "No estimate",
            "group": p["group_label"], "color": GROUP_COLORS[p["group"]], "best": p is best,
            "stars": "—" if p["facts"]["star_rating"] is None else str(p["facts"]["star_rating"]),
            "premium": "No premium listed" if p["facts"]["monthly_premium"] is None else monthly(p["facts"]["monthly_premium"]),
        })
    return rows, title


def versus_current(ranking, current):
    """How the best match compares with the plan they have now, or None if they didn't say."""
    if not current:
        return None
    plan = next((p for p in ranking["plans"] if plan_key(p) == plan_key(current)), None)
    best = top_plans(ranking)[0]
    if plan is None:
        return None
    if plan is best:
        return "This is the plan you have now."
    name = plan["plan_name"]
    if ranking["extra_help"]:
        field, unit, money = "extra_help_monthly_premium", "a month in premiums", monthly
    elif not ranking["has_drugs"]:
        field, unit, money = "monthly_premium", "a month in premiums", monthly
    else:
        field, unit, money = "annual_total", "a year", yearly
    mine, theirs = best["facts"][field], plan["facts"][field]
    if mine is None or theirs is None:
        return f"We couldn't estimate your plan now ({name}), so we can't compare it."
    diff = theirs - mine
    if abs(diff) < 1:
        return f"About the same cost as your plan now ({name}, number {plan['rank']} on our list)."
    if diff > 0:
        return f"About {money(diff)} {unit} less than your plan now ({name}, number {plan['rank']} on our list)."
    why = ("your plan doesn't cover all your drugs" if plan["group"] > best["group"]
           else "of the approval steps, quality rating or what you said matters most")
    return (f"About {money(-diff)} {unit} more than your plan now ({name}, number {plan['rank']} on our list). "
            f"We still put it first because {why}.")


def month_rows(plan):
    """Each month's cost for the month by month chart, and what part of the year it's in."""
    f = plan["facts"]
    if not f["monthly_totals"]:
        return []
    cap_month = int(str(f["cap_reached_on"])[5:7]) if f["cap_reached_on"] else 13
    paid = f.get("monthly_deductible") or [0] * 12
    rows = []
    for i, total in enumerate(f["monthly_totals"]):
        # still paying the deductible until it's paid in full, also in months without a refill.
        # if none of it is paid all year, the plan doesn't use it for these drugs
        before = sum(paid[:i])
        in_deductible = sum(paid) > 0 and f["deductible"] and before < f["deductible"]
        phase = "capped" if i + 1 > cap_month else "deductible" if in_deductible else "sharing"
        rows.append({"month": MONTHS[i], "cost": float(total), "label": monthly(total),
                     "phase": PHASES[phase][0], "color": PHASES[phase][1]})
    return rows


def key_numbers(best, ranking):
    """The 3 big numbers at the top of the best match card, on the page and in the pdf.
    [(label, value, help text)]. With Extra Help it's premiums, with no drugs it's premiums and stars."""
    f, G = best["facts"], GLOSSARY
    if ranking["extra_help"]:
        return [("Premium with Extra Help", monthly(f["extra_help_monthly_premium"]), G["Extra Help"]),
                ("Copay per refill", "$5.10 to $12.65", "With Extra Help in 2026: at most $5.10 for generic drugs and $12.65 for brand drugs."),
                ("Premium without Extra Help", monthly(f["monthly_premium"]), G["Premium"])]
    if not ranking["has_drugs"]:
        return [("Monthly premium", monthly(f["monthly_premium"]), G["Premium"]),
                ("Premiums for the year", yearly(f["annual_premium"]), None),
                ("Quality rating", "—" if f["star_rating"] is None else f"{f['star_rating']} of 5", G["Stars"])]
    return [("Estimated total for the year", yearly(f["annual_total"]), G["Yearly total"]),
            ("Monthly premium", monthly(f["monthly_premium"]), G["Premium"]),
            ("Your drug costs for the year", yearly(f["annual_drug_cost"]), G["Drug costs"])]


def same_every_month(rows):
    """When every month costs the same (often $0), one line says it better than 12 equal bars."""
    if rows and len({r["cost"] for r in rows}) == 1:
        return f"You'd pay {rows[0]['label']} every month with this plan."
    return None


def help_with_costs(assistance, extra_help):
    """The "Help with costs" answer for what you told us."""
    if assistance == "I don't receive any of these":
        return "None"
    return assistance + (" (Extra Help)" if extra_help and "Extra Help" not in assistance else "")


def tie_note(ranking):
    """When a plan was put ahead of a slightly cheaper one, so the chart doesn't look wrong."""
    if any(r["code"] == "near_tie" for p in ranking["plans"] for r in p["reasons"]):
        return ("Plans within $60 a year of each other count as the same cost. Then the one with fewer approval steps "
                "or a higher quality rating comes first, so a plan can be ahead of one that costs a little less.")
    return None


def month_note(plan):
    f = plan["facts"]
    notes = []
    if any(f.get("monthly_deductible") or []):
        notes.append(f"early in the year you pay toward the {yearly(f['deductible'])} deductible before the plan shares the cost")
    notes.append("months with a refill cost more than months without one")
    if f["cap_reached_on"]:
        notes.append("once you've paid $2,100 for covered drugs, you pay nothing more for them that year")
    return "Why some months cost more: " + "; ".join(notes) + "."


def notes(ranking, names, not_included, unlisted=()):
    """Notes for under the best match card. Extra Help and no drugs are already in the card's text,
    so only the drugs we couldn't include: ones that aren't pills, and ones they typed in because
    they weren't in our list (unlisted), which none of the 12 plans cover."""
    out = []
    if unlisted:
        one = len(unlisted) == 1
        out.append(f"{', '.join(unlisted)} {'isn' if one else 'aren'}'t on any of the 12 plans' drug lists, so none of them cover "
                   f"{'it' if one else 'them'} and {'it isn' if one else 'they aren'}'t in these estimates. You'd likely pay full price "
                   f"for {'it' if one else 'them'} on any of these plans. "
                   + ("When we say a plan covers all your drugs, we mean the other drugs you added. " if ranking["has_drugs"] else "")
                   + "Ask your doctor if a drug that's covered would work for you.")
    left_out = [names.get(n, n) for n in not_included]
    if left_out:
        out.append(f"We couldn't include {', '.join(left_out)} in the estimates (we can only price pills for now). "
                   "Ask each plan what it would cost.")
    return out


# the data is 2026. anyone enrolling during open enrollment is picking next year's plans
DATA_YEAR_NOTE = ("These estimates use 2026 plans and prices. If you're choosing a plan for next year, its prices "
                  "and drug list may change, so check the plan's details for next year on Medicare's Plan Finder before you enroll.")

ENROLL = [
    "Medicare Open Enrollment is October 15 to December 7 every year. A plan you pick then starts on January 1.",
    "If you get Extra Help or Medicaid, or you move or lose other coverage, you may be able to change plans at other times. "
    "Ask 1-800-MEDICARE.",
    "To enroll, use Medicare's Plan Finder at medicare.gov/plan-compare, call 1-800-MEDICARE (1-800-633-4227), or call the plan. "
    "Have your Medicare card and your list of drugs ready.",
]

ABOUT = [
    "These are estimates from Medicare's 2026 plan data for Michigan (third quarter), not price quotes. Your real costs may be different.",
    "We compare the 12 stand-alone drug plans (Part D) available in Michigan. Medicare Advantage plans with drug coverage aren't included.",
    "Costs assume you fill every prescription all year at the pharmacy you picked, with the quantity and days you told us.",
    "Prices can change during the year, and plans can change their drug lists.",
]
