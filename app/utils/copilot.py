"""The helper chat on the right side of every page.

Same idea as the report: our code gives the model the facts (which page they're on, what they've
told us, their results, any drug they mention), and the model only explains them in plain words.
It doesn't pick plans or work out costs. Dollar amounts in its answers are checked against the facts.

llm_api switches between Ollama and Gemini. With no llm set up, the panel only shows the page tip.
"""
import re

import streamlit as st

from utils import llm_api, report, results
from utils.drug_search import all_drugs
from utils.estimate import EXTRA_HELP, friendly_name, listed, med_summary, unlisted_drugs
from utils.ranking import BAND, PRIORITIES, TIE

# what each page is for and questions people might have there. keys are the page titles in app.py
PAGES = {
    "Welcome": ("This is the start. PlanWise compares the 12 Medicare drug plans in Michigan using your drugs and pharmacy.",
                ["What does PlanWise do?", "What is Medicare Part D?", "What will I need to have ready?"]),
    "A little about you": ("Tell us your ZIP code and if you get help like Medicaid or Extra Help. Then press Continue.",
                           ["What is Extra Help?", "How do I know if I get Extra Help?", "Why do you need my ZIP code?"]),
    "Your medications": ("Add each prescription you take. Type the name, pick the strength, then fill in how much you get.",
                         ["Where do I find the strength?", "What if my drug isn't listed?", "What does days supply mean?"]),
    "Pharmacy preferences": ("Pick the pharmacy where you fill your prescriptions. The closest ones are at the top.",
                             ["What is a preferred pharmacy?", "What if my pharmacy isn't listed?", "Does my pharmacy change the cost?"]),
    "Plan preferences": ("Pick what matters most to you. If you have a plan now, pick it too, so we can compare.",
                         ["What is a quality rating?", "What are approval steps?", "Where do I find my plan's name?"]),
    "Your recommendations": ("Your results are ready. Ask me about anything on this page.",
                             ["Why is this plan my best match?", "What is a deductible?", "What should I do next?"]),
}

# what's on each page and how it works, so the helper can answer about what they're looking at
PAGE_INFO = {
    "A little about you": [
        "The ZIP code has to be in Michigan. It's used to sort pharmacies closest first.",
        "Help with costs: Medicaid, SSI, the Medicare Savings Program and Extra Help all count as Extra Help, since people with "
        "the first three get Extra Help automatically. \"I don't receive any of these\" means no Extra Help.",
        "Have you had a Medicare drug plan before: if not, we don't ask for their current plan later.",
    ],
    "Your medications": [
        "The search list only has drugs that at least one of the 12 plans covers, about 2,000 names. Typing a brand name, "
        "like Lipitor, finds the generic.",
        "If their drug isn't in the list, none of the 12 plans cover it. They can check \"My drug isn't in the list\", type the "
        "name (and strength if they want) and press \"Add this drug\". It shows in their results, but we can't estimate its cost.",
        "After picking a drug they pick the strength (on the pill bottle label, like 10 mg), how often they take it, and how many "
        "days each refill lasts (30, 60 or 90). The number of pills per refill is filled in from those, and they can change it. "
        "It's on the label as QTY.",
        "Inhalers, injections, liquids, eye drops and creams can be added but aren't in the cost estimates.",
        "If they don't take any prescriptions, they check \"I don't currently take any prescription medications\".",
    ],
    "Pharmacy preferences": [
        "The pharmacy list has Michigan pharmacies in at least one of the 12 plans' networks, closest to their ZIP first.",
        "If their pharmacy isn't listed, it isn't in any of these plans' networks. Checking \"My pharmacy isn't listed\" shows "
        "the closest pharmacies that work with all 12 plans, and we estimate costs there.",
        "With \"I don't have a preferred pharmacy\" they pick one of the closest pharmacies that work with all 12 plans.",
        "\"Would you consider a different pharmacy?\" If yes, the results say when a plan would cost at least $60 a year less "
        "at one of the 5 closest pharmacies. It doesn't change the ranking.",
    ],
    "Your recommendations": [
        '"What you told us" at the top lists their answers, each with a Change button that goes back to that page.',
        "The best match card has the plan's name, its quality rating, 3 key numbers (the yearly total, monthly premium and "
        'drug costs, or the premiums with Extra Help), checks like "Covers all your drugs", and the plain-language summary.',
        '"How the 12 plans compare" is a bar chart of every plan, colored by whether it covers all their drugs.',
        '"Your top plans side by side" is a table of the best match and the next two plans. "What these words mean" under it explains the terms.',
        '"Your year, month by month" shows what they\'d pay each month, with buttons to switch between the top plans.',
        '"Before you enroll" has questions to ask the plan, and when and how to enroll. The "Download this report (PDF)" button is at the end of it.',
        'At the bottom, closed until they click them: "All 12 plans" (a table), "How we ranked the plans" and "About these estimates".',
    ],
    "Plan preferences": [
        f"What matters most: {', '.join(PRIORITIES)}. Lowest cost is the default. Another choice only reorders plans that "
        f"cover all their drugs and cost within ${BAND} a year of the cheapest one, so nobody gets a plan that costs a lot more.",
        f"Plans within ${TIE} a year of each other count as the same cost. Then fewer approval steps, then higher stars, come first.",
        "Their current plan is optional, and only asked if they've had a drug plan before. It's on their plan member card. "
        "The results then say how much more or less the other plans cost than theirs.",
    ],
}

INSTRUCTIONS = """You are the PlanWise helper, a friendly guide next to a website that helps older adults in Michigan compare Medicare drug plans (Part D). Many users are new to insurance.

How to answer:
- Short and plain: 2 to 5 short sentences, everyday words, about a 6th grade reading level. No bold, no headings.
- Use only their details below. If the answer isn't in them, say you don't know and suggest 1-800-MEDICARE (1-800-633-4227) or the plan.
- Never make up or work out a dollar amount, a plan's coverage or a ranking. Only repeat amounts that are in their details.
- Don't tell them which plan to enroll in. You can explain why PlanWise ranked a plan where it is.
- No medical advice. For questions about their drugs or health, tell them to ask their doctor or pharmacist.
- You can't change their answers. Tell them which page and button to use instead.
- Only mention pages, sections and buttons that are named here or in their details. Don't describe anything else on the page.
- Talk as PlanWise ("we" or "PlanWise") about their results and the page. Never mention where you got the information (no "your details say"), and don't name sections that aren't on the page.
- Every drug they take is already in their list. Never suggest adding a drug, or adding it again.
- Answer about the plan they asked about (their best match if they didn't say). Don't sum up other plans unless they ask, and then only with what their details say about each one.
- Say which drugs are in the cost estimate only from what PlanWise knows below (the drugs we priced and the ones we couldn't).
- Don't say another pharmacy would or wouldn't save them money unless their details say so. Their details say whether PlanWise checked other pharmacies.
- For the deductible, say only what their details say about how much of it they'd pay. Don't give a reason their details don't give.
- With Extra Help, don't guess what it changes beyond what their details say.
- If they seem stuck, tell them the next step on the page they're on.

What PlanWise can and can't do:
- It compares the 12 stand-alone Medicare drug plans in Michigan with 2026 data. Medicare Advantage plans aren't included.
- It estimates costs for pills (tablets and capsules). Inhalers, injections, liquids and creams are listed but not priced.
- The drug search only lists drugs that at least one of the 12 plans covers. A drug that isn't in the list isn't covered by any of them. It can still be added with "My drug isn't in the list", but it can't be priced.
- With Extra Help it compares plans by premium. It can't estimate drug costs with Extra Help yet.
- It doesn't enroll anyone. To enroll, use medicare.gov/plan-compare or call 1-800-MEDICARE.
- {data_year}

When to enroll:
{enroll}

What words mean:
{glossary}

What PlanWise knows about them (for you, not a section on the page):
{facts}
"""


def md(text):
    return str(text).replace("$", "\\$")


@st.cache_data(show_spinner=False)
def drug_index():
    """lowercase name or brand -> drug, for spotting drugs in a question."""
    index = {}
    for d in all_drugs():
        index.setdefault(re.sub(r"\s*\(.*\)$", "", d["display_name"]).lower(), d)
        for brand in d["brands"]:
            index.setdefault(brand.lower(), d)
    return index


def drug_lookup(question):
    """Drugs from our list that the question mentions, so the model doesn't have to guess."""
    words = question.lower()
    found = []
    for name, d in drug_index().items():
        if len(name) >= 4 and re.search(r"\b" + re.escape(name) + r"\b", words) and d not in found:
            found.append(d)
    lines = []
    for d in found[:3]:
        brands = f" (brand: {', '.join(d['brands'])})" if d["brands"] else ""
        kind = "PlanWise can estimate its cost" if "Pill" in d["display_name"] else "PlanWise lists it but can't estimate its cost yet"
        lines.append(f"{d['display_name']}{brands} is on at least one of the 12 plans' drug lists. {kind}. "
                     "Add it on the Your medications page.")
    return lines


def estimate_facts(state, ranking, names, not_included, unlisted):
    """Which drugs are in the cost estimates, and whether other pharmacies were checked, said plainly so the
    helper doesn't have to work it out (it guessed wrong about both before)."""
    left_out = set(not_included)
    priced = [n for full, n in names.items() if full not in left_out]
    missing = ([names.get(n, n) + " (we can only price pills)" for n in not_included]
               + [u + " (not on any plan's drug list)" for u in unlisted])
    out = []
    if priced:
        out.append("Drugs we priced: " + ", ".join(priced) + ".")
    if missing:
        out.append("Drugs we couldn't price, so they aren't in the totals: " + ", ".join(missing) + ".")
    generics = [f"{p['plan_name']} doesn't cover {brand} but does cover its generic, {generic}"
                for p in ranking["plans"] for brand, generic in p["facts"].get("generic_listed", {}).items()]
    if generics:
        out.append("Generics: " + "; ".join(generics) + ". PlanWise still prices and ranks the drug they picked. "
                   "Whether the generic is right for them is up to their doctor or pharmacist, so never tell them to switch.")
    forms = [f"{p['plan_name']} doesn't cover {drug} but does cover another version of it, {other}"
             for p in ranking["plans"] for drug, other in p["facts"].get("other_form_listed", {}).items()]
    if forms:
        out.append("Other versions: " + "; ".join(forms) + ". PlanWise still prices and ranks the version they picked. "
                   "A different version needs a new prescription, so it's up to their doctor. Never tell them to switch.")
    if ranking["extra_help"]:
        out.append("Other pharmacies: with Extra Help, PlanWise doesn't check other pharmacies.")
    elif state.get("switch_pharmacy") == "Yes":
        saving = any(r["code"] == "could_save_at_other_pharmacy" for p in ranking["plans"] for r in p["reasons"])
        out.append("Other pharmacies: they said they'd consider another pharmacy, so PlanWise checked the 5 closest pharmacies "
                   "that take all 12 plans. " + ("Where a plan would cost at least $60 a year less at one of them, it's in the "
                                                 "reasons below." if saving else "None of them would save $60 or more a year on any plan."))
    else:
        out.append("Other pharmacies: they didn't say they'd consider another pharmacy, so PlanWise only estimated costs at their "
                   'pharmacy and can\'t say if another one would be cheaper. To check, they can change "Would you consider using a '
                   'different pharmacy?" to Yes (the Change button next to Pharmacy, under "What you told us").')
    return out


def facts(state, page):
    out = [f"They're on the page: {page}. {PAGES.get(page, ('', []))[0]}"]
    if page in PAGE_INFO:
        out.append("What's on this page:\n" + "\n".join("- " + line for line in PAGE_INFO[page]))
    if state.get("zip_code"):
        out.append(f"ZIP code: {state['zip_code']}")
    if state.get("assistance"):
        out.append(f"Help with costs: {state['assistance']} (counts as Extra Help: {EXTRA_HELP.get(state['assistance'], 'No')})")
    meds = state.get("medications") or []
    if meds:
        out.append("Medications they added: " + "; ".join(med_summary(m) for m in meds))
    elif state.get("no_medications"):
        out.append("They said they don't take any prescriptions.")
    if state.get("pharmacy"):
        out.append(f"Pharmacy: {state['pharmacy']}")
    if state.get("plan_priority"):
        out.append(f"What matters most to them: {state['plan_priority']}")
    if state.get("current_plan"):
        out.append(f"Their plan now: {state['current_plan']['plan_name']}")

    ranking = state.get("ranking")
    if ranking and page == "Your recommendations":
        names = {m["full_name"]: friendly_name(m) for m in listed(state)}
        not_included, unlisted = state.get("not_included", []), unlisted_drugs(state)
        draft, values = report.build(ranking, names, not_included, unlisted)
        out.append("Their results (from PlanWise's estimates):\n" + report.fill(draft, values).replace("### ", ""))
        out += estimate_facts(state, ranking, names, not_included, unlisted)
        rows, title = results.compare_rows(ranking)
        out.append(f"All plans in rank order ({title}):\n" + "\n".join(
            f"{r['rank']}. {r['plan']}: {r['label']}"
            + ("" if "premium" in title.lower() else f", premium {r['premium']} a month")
            + f", {r['group']}, {r['stars']} stars" for r in rows))
        table = results.side_by_side(results.top_plans(ranking), ranking, names)
        out.append("Top plans side by side:\n" + "\n".join(f"{label}: {' | '.join(values)}" for label, values in table))
        out.append("Why we ranked each top plan where it is:\n" + "\n".join(
            f"{p['rank']}. {p['plan_name']}: " + " ".join(r["text"] for r in p["reasons"]) for p in results.top_plans(ranking)))
        notes = results.notes(ranking, names, not_included, unlisted)
        if results.tie_note(ranking):
            notes.append(results.tie_note(ranking))
        if notes:
            out.append("Notes on the page:\n" + "\n".join("- " + n for n in notes))
        out.append("How PlanWise ranked them:\n" + "\n".join("- " + m for m in ranking["method"]))
        versus = results.versus_current(ranking, state.get("current_plan"))
        if versus:
            out.append("Compared with their plan now: " + versus)
    return "\n\n".join(out)


def system_prompt(state, page, question):
    text = facts(state, page)
    lookup = drug_lookup(question)
    for m in state.get("medications") or []:
        word = m["name"].split()[0].lower()
        if m.get("unlisted") and len(word) >= 4 and word in question.lower():
            lookup.append(f"{friendly_name(m)} is a drug they typed in because it wasn't in our list. It isn't on any of "
                          "the 12 plans' drug lists, so none of them cover it and PlanWise can't estimate its cost.")
    if lookup:
        text += "\n\nDrugs mentioned in their question:\n" + "\n".join(lookup)
    glossary = "\n".join(f"- {term}: {meaning}" for term, meaning in results.GLOSSARY.items())
    return INSTRUCTIONS.format(glossary=glossary, facts=text, data_year=results.DATA_YEAR_NOTE,
                               enroll="\n".join("- " + line for line in results.ENROLL))


def unmatched_amounts(answer, system):
    """Dollar amounts in the answer that aren't in what we gave the model."""
    allowed = report.CODE.sub("", system)
    have = {a.replace(",", "") for a in re.findall(r"\$\s?(\d[\d,]*(?:\.\d+)?)", allowed)}
    have |= {h.split(".")[0] for h in have}
    said = {a.replace(",", "").rstrip(".") for a in re.findall(r"\$\s?(\d[\d,]*(?:\.\d+)?)", answer)}
    return sorted(a for a in said if a not in have and a.split(".")[0] not in have)


def answer(question, page):
    """Streams the answer into the current container and returns the text."""
    state = st.session_state
    system = system_prompt(state, page, question)
    history = state.copilot_messages[-8:]  # the last few turns are enough
    try:
        stream = (piece.replace("$", "\\$") for piece in llm_api.stream_chat(system, history))
        text = st.write_stream(stream).replace("\\$", "$")
    except llm_api.LLMUnavailable as error:
        print(f"helper chat: {error}", flush=True)  # the reason goes to the terminal, people using the app only see the sorry
        text = "Sorry, the helper isn't available right now. Please try again later."
        st.write(text)
        return text
    off = unmatched_amounts(text, system)
    if off:
        warning = ("Some amounts in this answer (" + ", ".join("$" + a for a in off) +
                   ") aren't in your estimates. Please go by the numbers on the page.")
        st.caption(md(warning))
        text += "\n\n_" + warning + "_"
    return text


def ask_suggestion(key):
    """A suggestion chip was clicked. Keep the question for the panel and unselect the chip."""
    st.session_state.copilot_pending = st.session_state[key]
    st.session_state[key] = None


@st.fragment
def panel(page):
    """The helper. A fragment, so asking a question doesn't reload the page next to it.
    Kept compact so most of it is the chat itself."""
    state = st.session_state
    state.setdefault("copilot_messages", [])
    tip, suggestions = PAGES.get(page, ("", []))
    with st.container(border=True, gap="small"):
        st.markdown("**💬 PlanWise helper**")
        if tip:
            st.caption("👉 " + tip)
        if not llm_api.turned_on():
            # how to turn it on is in .env.example and the README, not here. people using the app don't set it up
            st.info("The chat isn't available right now. The tips above still apply.", icon=":material/info:")
            return
        box = st.container(height=470, key="copilot_chat")  # app.py sizes it to the window
        with box:
            if not state.copilot_messages:
                st.chat_message("assistant").write("Hi! I can explain words like premium or deductible, "
                                                   "help with the questions on each page, and walk you through your results.")
            for m in state.copilot_messages:
                st.chat_message(m["role"]).markdown(md(m["content"]))
        key = f"copilot_suggest_{page}"
        st.pills("Try asking", suggestions, key=key, on_change=ask_suggestion, args=(key,), label_visibility="collapsed")
        question = st.chat_input("Type your question", key="copilot_input") or state.pop("copilot_pending", None)
        if question:
            state.copilot_messages.append({"role": "user", "content": question})
            with box:
                st.chat_message("user").markdown(md(question))
                with st.chat_message("assistant"):
                    text = answer(question, page)
            state.copilot_messages.append({"role": "assistant", "content": text})
        if state.copilot_messages and st.button("Clear chat", key="copilot_clear", type="tertiary"):
            state.copilot_messages = []
            st.rerun(scope="fragment")
