"""Rank the cost engine's plans for the recommendations page.

How plans are ordered:
1. Groups. Plans that cover all your drugs first, then plans that don't cover one or more of
   them (or don't take your pharmacy), then plans we couldn't estimate.
2. Cost inside each group, the yearly total (premiums + drugs). With Extra Help we use the
   plan's monthly premium after Extra Help instead. Extra Help copays are the same small amounts
   on every plan, so the premium is what's different between them.
3. Near ties. Plans within $60 a year of each other count as the same cost. The one with fewer
   approval steps goes first, then the one with the higher star rating.
4. The person's priority (page 4). If it isn't lowest cost, it picks the order among the plans
   that cover everything and cost within $300 a year of the cheapest one, so nobody ends up in
   a plan that costs a lot more.

Each plan gets reasons (a code, a plain sentence and the numbers behind it) and the result has a
"method" list, so the llm report can explain the order to someone new to insurance.

If a plan doesn't cover a brand drug they picked but does list its generic, the plan gets a note
saying so (generic_listed). Same if it lists another version of the drug, like Ozempic as an injection
when they picked the pill (other_form_listed). The order still goes by the drug they picked: whether the
generic or another version is right for them is up to their doctor or pharmacist.
"""
from decimal import Decimal

TIE = Decimal(60)
BAND = Decimal(300)

# answers on page 4
PRIORITIES = {
    "Lowest cost for the year": "cost",
    "Steady monthly costs, no big bills early in the year": "steady",
    "Fewest extra steps to get my drugs": "steps",
    "Higher quality rating": "stars",
    "I'm not sure": "cost",
}
PRIORITY_TEXT = {"steady": "steady monthly costs", "steps": "fewest extra steps to get your drugs",
                 "stars": "a higher quality rating"}

# flags that mean the person has to do something before the plan pays
STEPS = {"prior_authorization": "the plan has to approve it first",
         "step_therapy": "the plan may want you to try another drug first",
         "over_quantity_limit": "you take more than the plan usually covers"}

GROUPS = {1: "Covers all your drugs", 2: "Doesn't cover all your drugs", 3: "We couldn't estimate this plan"}


def dollars(x):
    return f"${x:,.0f}"


def generic_note(generics):
    """'It does cover the generic of Farxiga 5 mg, Dapagliflozin 5 mg. ...' for a plan's generic_listed."""
    parts = [f"the generic of {brand}, {generic}" for brand, generic in generics.items()]
    listed = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    return (f"It does cover {listed}. The generic has the same medicine. "
            "Ask your doctor or pharmacist if it's right for you.")


def other_form_note(forms):
    """'It does cover another version of Ozempic 4 mg, Ozempic (injectable). ...' for a plan's other_form_listed."""
    parts = [f"another version of {drug}, {other}" for drug, other in forms.items()]
    listed = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    return (f"It does cover {listed}. A different version needs a new prescription, "
            "so ask your doctor if it would work for you.")


def plan_info():
    """Star rating and premium with Extra Help for each plan, from reference.plan_landscape."""
    from utils.db import records
    info = {}
    for r in records("SELECT contract_id, plan_id, segment_id, star_rating, lis_premium FROM reference.plan_landscape"):
        try:
            stars = Decimal(r["star_rating"])
        except Exception:
            stars = None  # new plans have text like "Plan too new to be measured"
        info[(r["contract_id"], r["plan_id"], r["segment_id"])] = {"star_rating": stars, "extra_help_premium": r["lis_premium"]}
    return info


def plan_list():
    """The 12 plans for the "which plan do you have now" question, by name."""
    from utils.db import records
    return records("SELECT contract_id, plan_id, segment_id, plan_name FROM reference.plan_landscape ORDER BY plan_name")


def reason(row, code, text, **numbers):
    row["reasons"].append({"code": code, "text": text, **numbers})


def build_row(p, info, extra_help, names, generics, other_forms):
    key = (p["contract_id"], p["plan_id"], p["segment_id"])
    extra = info.get(key, {})
    not_covered = {f["medication"] for f in p["flags"] if f["code"] == "not_covered"}
    uncovered = sorted({names.get(m, m) for m in not_covered})
    # brand drugs this plan doesn't cover but whose generic it lists: {"Farxiga 5 mg": "Dapagliflozin 5 mg"}
    generic = {names.get(m, m): g for m, g in generics.get(key, {}).items() if m in not_covered}
    # another version of the drug, when there's no generic note for it: {"Ozempic 4 mg": "Ozempic (injectable)"}
    other_form = {names.get(m, m): o for m, o in other_forms.get(key, {}).items()
                  if m in not_covered and names.get(m, m) not in generic}
    out_of_network = any(f["code"] == "pharmacy_out_of_network" for f in p["flags"])
    steps = [{"medication": names.get(f["medication"], f["medication"]), "code": f["code"], "text": STEPS[f["code"]]}
             for f in p["flags"] if f["code"] in STEPS]
    if out_of_network:
        uncovered = [names.get(d["medication_name"], d["medication_name"]) for d in p.get("medication_inputs", [])]
        generic, other_form = {}, {}
    if p["annual_total"] is None:
        group = 3
    elif uncovered or out_of_network:
        group = 2
    else:
        group = 1
    lis = extra.get("extra_help_premium")
    cost = p["annual_total"]
    if extra_help and lis is not None:
        cost = lis * 12
    return {
        "contract_id": p["contract_id"], "plan_id": p["plan_id"], "segment_id": p["segment_id"],
        "plan_name": p["plan_name"], "plan_type": p["drug_benefit_category"], "group": group, "group_label": GROUPS[group],
        "cost_used_for_ranking": cost,
        "facts": {
            "annual_total": p["annual_total"], "annual_premium": p["annual_premium"], "monthly_premium": p["premium"],
            "annual_drug_cost": p["annual_medication_cost"], "deductible": p["deductible"], "deductible_paid": p.get("deductible_paid"),
            "highest_month": p.get("peak_monthly_total"), "cap_reached_on": p.get("cap_reached_on"),
            "not_covered_cost": p.get("not_covered_cost"), "drugs_not_covered": uncovered, "generic_listed": generic, "other_form_listed": other_form,
            "pharmacy_status": p.get("pharmacy_status"), "extra_steps": steps,
            "star_rating": extra.get("star_rating"), "extra_help_monthly_premium": lis,
            "why_no_estimate": p["unavailable_reasons"],
            "monthly_totals": [m["total"] for m in p.get("monthly_costs", [])],
            # deductible paid each month, for the month by month chart
            "monthly_deductible": [sum((r.get("deductible_paid") or 0 for r in p.get("fill_ledger", []) if int(r["date"][5:7]) == m), Decimal(0))
                                   for m in range(1, 13)] if p.get("fill_ledger") else [],
        },
        "flags": p["flags"],
        "reasons": [],
    }


def tie_order(rows):
    """Sort by cost, but plans within $60 a year of each other count as the same cost."""
    rows = sorted(rows, key=lambda r: r["cost_used_for_ranking"])
    out = []
    while rows:
        first = rows[0]["cost_used_for_ranking"]
        tied = [r for r in rows if r["cost_used_for_ranking"] - first <= TIE]
        rows = rows[len(tied):]
        # last tie breaker is the regular yearly total, for extra help users where many plans are $0
        tied.sort(key=lambda r: (len(r["facts"]["extra_steps"]), -(r["facts"]["star_rating"] or 0), r["cost_used_for_ranking"],
                                 r["facts"]["annual_total"] or 0))
        for i, r in enumerate(tied):
            # cheaper plans this one was put ahead of
            passed = [s for s in tied[i + 1:] if s["cost_used_for_ranking"] < r["cost_used_for_ranking"]]
            if passed:
                s = min(passed, key=lambda s: s["cost_used_for_ranking"])
                why = ("needs fewer approval steps" if len(r["facts"]["extra_steps"]) < len(s["facts"]["extra_steps"])
                       else "has a higher quality rating")
                diff = r["cost_used_for_ranking"] - s["cost_used_for_ranking"]
                reason(r, "near_tie", f"Costs about the same as {s['plan_name']} ({dollars(diff)} more a year) and {why}, so it comes first.",
                       other_plan=s["plan_name"], difference=diff)
        out += tied
    return out


def priority_key(r, priority, extra_help):
    if priority == "steady" and not extra_help:
        return r["facts"]["highest_month"]
    if priority == "steps":
        return len(r["facts"]["extra_steps"])
    if priority == "stars":
        return -(r["facts"]["star_rating"] or 0)
    return 0


def order_covered(rows, priority, extra_help):
    if not rows or priority == "cost":
        return tie_order(rows)
    cheapest = min(r["cost_used_for_ranking"] for r in rows)
    near = [r for r in rows if r["cost_used_for_ranking"] - cheapest <= BAND]
    rest = [r for r in rows if r["cost_used_for_ranking"] - cheapest > BAND]
    near.sort(key=lambda r: (priority_key(r, priority, extra_help), r["cost_used_for_ranking"]))
    for r in near:
        reason(r, "priority_applied", f"You said {PRIORITY_TEXT[priority]} matters most. Plans that cover all your drugs "
               f"and cost within {dollars(BAND)} a year of the cheapest are ordered by that.", priority=priority)
    return near + tie_order(rest)


def rank_plans(result, priority="cost", extra_help=False, info=None, names=None, generics=None, other_forms=None):
    """Ranked plans with reasons. result is what compare_plans() returns. names maps the engine's drug
    names to the ones the person picked ("Farxiga 10 mg"), for the reason sentences. generics is
    estimate.generics_listed(), for the note on plans that list the generic of a brand they don't cover, and
    other_forms is estimate.other_forms_listed(), for plans that list another version of the drug."""
    info = plan_info() if info is None else info
    names = names or {}
    generics, other_forms = generics or {}, other_forms or {}
    priority = PRIORITIES.get(priority, priority)  # page 4 answer or the short code
    has_drugs = any(p.get("medication_inputs") or p["flags"] or p.get("annual_medication_cost") for p in result["plans"])
    if priority not in PRIORITY_TEXT or not has_drugs:  # with no drugs it's premium only
        priority = "cost"
    rows = [build_row(p, info, extra_help, names, generics, other_forms) for p in result["plans"]]
    covered = order_covered([r for r in rows if r["group"] == 1], priority, extra_help)
    partial = sorted([r for r in rows if r["group"] == 2],
                     key=lambda r: (len(r["facts"]["drugs_not_covered"]), r["cost_used_for_ranking"]))
    unknown = sorted([r for r in rows if r["group"] == 3], key=lambda r: r["facts"]["annual_premium"])
    ranked = covered + partial + unknown
    cheapest = min(covered, key=lambda r: r["cost_used_for_ranking"]) if covered else None

    plans_like = "the plans that cover all your drugs" if has_drugs else "all the plans"
    for rank, r in enumerate(ranked, 1):
        r["rank"] = rank
        f = r["facts"]
        # near tie and priority reasons were added while ordering, they go after coverage and cost
        ordering, r["reasons"] = r["reasons"], []
        if not has_drugs:
            r["group_label"] = "No medications entered"
        if r["group"] == 1:
            if has_drugs:
                reason(r, "covers_all_drugs", "Covers all your drugs.")
            if r is cheapest:
                text = (f"Lowest premium with Extra Help of {plans_like}: {dollars(f['extra_help_monthly_premium'])} a month."
                        if extra_help else f"Lowest estimated cost of {plans_like}: {dollars(f['annual_total'])} a year.")
                reason(r, "lowest_cost", text, amount=r["cost_used_for_ranking"])
            else:
                diff = r["cost_used_for_ranking"] - cheapest["cost_used_for_ranking"]
                if diff > 0:
                    what = "more a year in premiums" if extra_help else "more a year"
                    reason(r, "costs_more_than_cheapest", f"About {dollars(diff)} {what} than the cheapest of {plans_like} ({cheapest['plan_name']}).",
                           difference=diff, cheapest_plan=cheapest["plan_name"])
        elif r["group"] == 2:
            if f["pharmacy_status"] == "out_of_network":
                reason(r, "pharmacy_out_of_network", "Doesn't take your pharmacy, so you'd pay full price for all your drugs there, "
                       f"about {dollars(f['not_covered_cost'])} a year.", amount=f["not_covered_cost"])
            else:
                names = ", ".join(f["drugs_not_covered"])
                reason(r, "drugs_not_covered", f"Doesn't cover {names}. You'd pay full price, about {dollars(f['not_covered_cost'])} a year, "
                       "and it doesn't count toward the $2,100 yearly limit.", drugs=f["drugs_not_covered"], amount=f["not_covered_cost"])
                if f["generic_listed"]:
                    reason(r, "generic_listed", generic_note(f["generic_listed"]), generics=f["generic_listed"])
                if f["other_form_listed"]:
                    reason(r, "other_form_listed", other_form_note(f["other_form_listed"]), forms=f["other_form_listed"])
        else:
            reason(r, "no_estimate", "We couldn't estimate this plan.", details=f["why_no_estimate"])
        r["reasons"] += ordering
        if extra_help and f["extra_help_monthly_premium"] is not None and r["group"] != 3 and r is not cheapest:
            reason(r, "ranked_by_extra_help_premium", f"With Extra Help this plan's premium would be {dollars(f['extra_help_monthly_premium'])} a month.",
                   amount=f["extra_help_monthly_premium"])
        if f["extra_steps"]:
            parts = "; ".join(f"{s['medication']}: {s['text']}" for s in f["extra_steps"])
            reason(r, "extra_steps", f"Extra steps before the plan pays: {parts}.", count=len(f["extra_steps"]))
        if f["star_rating"] is not None:
            reason(r, "star_rating", f"Medicare quality rating: {f['star_rating']} out of 5 stars.", stars=f["star_rating"])

    method = [
        "Plans that cover all your drugs come first, then plans that don't cover one or more of them, then plans we couldn't estimate.",
        ("You get Extra Help, so plans are compared by their monthly premium after Extra Help. With Extra Help, copays are at most "
         "$5.10 for generic and $12.65 for brand drugs on every plan, so the premium is what's different."
         if extra_help else "Inside each group, plans are compared by the estimated total for the year: premiums plus what you'd pay for your drugs."),
        f"Plans within {dollars(TIE)} a year of each other count as the same cost. The one with fewer approval steps comes first, then the one with the higher quality rating.",
        "Plans that don't cover all your drugs are ordered by how many drugs they don't cover, then by cost.",
    ]
    if priority != "cost":
        method.append(f"You said {PRIORITY_TEXT[priority]} matters most, so among plans that cover all your drugs and cost within "
                      f"{dollars(BAND)} a year of the cheapest, those come first.")
    return {"priority": priority, "extra_help": extra_help, "has_drugs": has_drugs, "method": method, "plans": ranked}


def add_savings(ranking, savings):
    """Adds a "you could save" note from estimate.pharmacy_savings(). The order stays the same,
    the ranking is for the pharmacy the person actually uses."""
    for r in ranking["plans"]:
        s = savings.get((r["contract_id"], r["plan_id"], r["segment_id"]))
        if s:
            where = "in or near your ZIP" if s["miles"] < 1 else f"about {s['miles']:.0f} miles away"
            reason(r, "could_save_at_other_pharmacy",
                   f"You could save about {dollars(s['amount'])} a year on this plan at {s['pharmacy']} ({where}).", **s)
    if savings:
        ranking["method"].append("You said you'd consider another pharmacy, so we also checked the closest ones. "
                                 "Savings there are shown as a note and don't change the order.")
    return ranking
