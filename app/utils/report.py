"""The plain-language report on the recommendations page.

Code writes the report: the best match, the order of the plans and every number come from the
ranking (utils/ranking.py). The llm only rewrites it so it's easier to read and explains the
terms. It never types a number, plan name, drug or pharmacy itself. The draft has codes like
{p1.name} and {p1.total} in their place, the llm has to keep every code, and we fill them in
afterwards.

check() goes over what the llm wrote. If anything is wrong it gets one more try with the list of
problems. If that fails too, we show the draft, which is already correct, just plainer.
"""
import calendar
import re

from utils import llm_api
from utils.ranking import BAND, PRIORITY_TEXT, TIE
from utils.results import top_plans

HEADINGS = ["Your best match", "Other plans to consider", "Questions to ask before you enroll"]
CODE = re.compile(r"\{([a-z0-9_.]+)\}")
PHONE = re.compile(r"1-800-(?:MEDICARE|633-4227)")

# how the draft says each approval step. the llm can only use these terms if the draft does
STEP_TEXT = {
    "prior_authorization": "needs prior authorization, which means the plan has to approve it before it pays",
    "step_therapy": "has step therapy, which means the plan may want you to try another drug first",
    "over_quantity_limit": "has a quantity limit, and you take more than the plan usually covers",
    "indication_coverage": "is only covered for some conditions",
}
STEP_QUESTION = {
    "prior_authorization": "What does my doctor need to send so the plan approves {drug}?",
    "step_therapy": "Which drugs would the plan want me to try before {drug}?",
    "over_quantity_limit": "How much {drug} will the plan cover at a time?",
    "indication_coverage": "Is {drug} covered for my condition?",
}
TERMS = ["prior authorization", "step therapy", "quantity limit", "extra help", "generic"]
BANNED = ["best choice", "you should enroll", "you should choose", "you should pick", "we recommend", "i recommend",
          "don't worry", "do not worry", "guarantee", "stop taking", "side effect", "change your medication"]

INSTRUCTIONS = """You rewrite a short report about Medicare drug plans so it's easier to read for an older adult who is new to insurance.

The draft has codes in curly braces, like {p1.name}, {p2.total} or {d1}. Each one stands for a plan name, a drug, a pharmacy, a dollar amount or a date, and gets filled in later.

Rules:
- Copy every code exactly as written, braces included, and keep every code from the draft.
- Never type a plan name, drug name, pharmacy, dollar amount or number yourself. Use the codes.
- Don't change which plan is the best match, the order the plans come in, or any facts. Don't add plans, advice or information about drugs.
- Keep the three headings exactly as they are, as ### headings, in the same order. Keep the questions as a bulleted list.
- Short sentences and everyday words, about a 6th grade reading level. You can split sentences and add a few words to explain a term.
- If a term comes up, explain it with these meanings:
  premium: what you pay the plan every month, even if you don't fill any prescriptions.
  deductible: the amount you pay for your drugs before the plan starts paying its share.
  yearly limit: once you've paid {rule.cap} for covered drugs in a year, you pay nothing more for them that year.
  prior authorization: the plan has to approve the drug before it pays.
  step therapy: the plan may want you to try a different drug first.
  quantity limit: the plan only pays for a certain amount at a time.
  star rating: Medicare's quality score for the plan.
  generic: a version of a brand drug with the same medicine.
- Don't bring up prior authorization, step therapy, quantity limits, Extra Help or generic drugs unless the draft does. Never tell them to switch drugs.
- Don't say "best choice" or tell them which plan to enroll in.
- No bold. Write only the report, nothing before or after it.
"""


def yearly(x):
    return f"${x:,.0f}"


def monthly(x):
    return f"${x:,.2f}"


def plural(n, one, many):
    return one if n == 1 else many


class Draft:
    """Collects the codes while the draft is written."""

    def __init__(self):
        self.values = {}
        self.drugs = {}

    def code(self, key, value):
        self.values[key] = str(value)
        return "{" + key + "}"

    def drug(self, name):
        if name not in self.drugs:
            self.drugs[name] = f"d{len(self.drugs) + 1}"
        return self.code(self.drugs[name], name)

    def drug_list(self, drug_names):
        codes = [self.drug(n) for n in drug_names]
        return codes[0] if len(codes) == 1 else ", ".join(codes[:-1]) + " and " + codes[-1]

    def plan(self, p, field, value):
        return self.code(f"p{p['rank']}.{field}", value)

    def name(self, p):
        return self.plan(p, "name", p["plan_name"])


def step_flags(p, names):
    seen = []
    for f in p["flags"]:
        if f["code"] in STEP_TEXT and f["medication"]:
            item = (f["code"], names.get(f["medication"], f["medication"]))
            if item not in seen:
                seen.append(item)
    return seen


def join(parts):
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def generic_parts(d, generics):
    return [f"the generic of {d.drug(brand)}, {d.drug(generic)}" for brand, generic in generics.items()]


def form_parts(d, forms):
    return [f"another version of {d.drug(drug)}, {d.drug(other)}" for drug, other in forms.items()]


def alternative_text(d, f):
    """For a plan that doesn't cover a drug they picked but lists its generic, or another version of it (like
    an injection instead of a pill). It says so and sends them to their doctor or pharmacist, without telling
    them to switch."""
    out = []
    if f["generic_listed"]:
        out.append(f"It does cover {join(generic_parts(d, f['generic_listed']))}, which has the same medicine. "
                   "Ask your doctor or pharmacist if the generic is right for you.")
    if f.get("other_form_listed"):
        out.append(f"It does cover {join(form_parts(d, f['other_form_listed']))}. "
                   "A different version needs a new prescription, so ask your doctor if it would work for you.")
    return out


def best_match(d, ranking, best, names, unlisted=()):
    f = best["facts"]
    codes = {r["code"]: r for r in best["reasons"]}
    extra_help, has_drugs = ranking["extra_help"], ranking["has_drugs"]
    out = []
    # drugs they typed in that aren't on any plan's drug list. no plan covers them, so they're not in the estimates
    off_list = (f"None of the 12 plans have {d.drug_list(unlisted)} on their drug list, so "
                f"{plural(len(unlisted), 'it isn', 'they aren')}'t in these estimates.") if unlisted else ""
    if not has_drugs:
        if unlisted:
            out.append(off_list + " We compared plans by their monthly premium only.")
        else:
            out.append("You didn't add any medications, so we compared plans by their monthly premium only.")
        if extra_help:
            out.append(f"{d.name(best)} has the lowest premium with Extra Help, {d.plan(best, 'eh_premium', monthly(f['extra_help_monthly_premium']))} a month.")
        else:
            out.append(f"{d.name(best)} has the lowest premium, {d.plan(best, 'premium', monthly(f['monthly_premium']))} a month.")
    elif best["group"] == 3:
        out.append("We couldn't estimate your costs on any of the plans. The table below has their premiums.")
        return out
    else:
        if best["group"] == 1 and unlisted:
            out.append(f"{d.name(best)} covers all your drugs except {d.drug_list(unlisted)}. " + off_list)
        elif best["group"] == 1:
            out.append(f"{d.name(best)} covers all your drugs.")
        elif f["pharmacy_status"] == "out_of_network":
            out.append(f"None of the plans cover all your drugs at your pharmacy. {d.name(best)} comes closest, but it doesn't take your pharmacy, "
                       f"so you'd pay full price for your drugs there, about {d.plan(best, 'uncovered', yearly(f['not_covered_cost']))} a year.")
        else:
            out.append(f"None of the plans cover all your drugs. {d.name(best)} comes closest. It doesn't cover {d.drug_list(f['drugs_not_covered'])}, "
                       f"so you'd pay full price for {plural(len(f['drugs_not_covered']), 'it', 'them')}, about "
                       f"{d.plan(best, 'uncovered', yearly(f['not_covered_cost']))} a year. That doesn't count toward the {d.code('rule.cap', '$2,100')} yearly limit.")
            out += alternative_text(d, f)
        if unlisted and best["group"] != 1:
            out.append(off_list)

        if extra_help:
            out.append(f"You get Extra Help, so we compared plans by their premium after Extra Help. This plan's premium would be "
                       f"{d.plan(best, 'eh_premium', monthly(f['extra_help_monthly_premium']))} a month. With Extra Help, each refill costs at most "
                       f"{d.code('rule.generic', '$5.10')} for a generic drug and {d.code('rule.brand', '$12.65')} for a brand drug on any plan. "
                       "We can't estimate your drug costs for the year with Extra Help yet.")
        else:
            if "lowest_cost" in codes:
                out.append("It has the lowest estimated cost for the year of the plans that cover all your drugs.")
            elif "priority_applied" in codes:
                out.append(f"You said {PRIORITY_TEXT[ranking['priority']]} matters most. Among the plans that cover all your drugs and cost within "
                           f"{d.code('rule.band', yearly(BAND))} a year of the cheapest one, this plan does best on that.")
            elif "near_tie" in codes:
                out.append(f"It costs within {d.code('rule.tie', yearly(TIE))} a year of the cheapest plan, so we count it as the same cost, and it "
                           + ("needs fewer approval steps." if "fewer approval" in codes["near_tie"]["text"] else "has a higher quality rating."))
            out.append(f"You'd pay about {d.plan(best, 'total', yearly(f['annual_total']))} for the year: {d.plan(best, 'premium', monthly(f['monthly_premium']))} "
                       f"a month for the premium, plus about {d.plan(best, 'drugs', yearly(f['annual_drug_cost']))} for your drugs.")
            deductible, paid = f["deductible"], f.get("deductible_paid")
            if not deductible:
                out.append("It has no deductible.")
            elif paid == 0:
                out.append(f"It has a {d.plan(best, 'deductible', yearly(deductible))} deductible, but with your drugs you wouldn't pay any of it.")
            elif paid is not None and paid < deductible:
                out.append(f"It has a {d.plan(best, 'deductible', yearly(deductible))} deductible. Your drugs cost less than that, so you'd only pay "
                           f"{d.plan(best, 'deductible_paid', yearly(paid))} of it.")
            else:
                out.append(f"It has a {d.plan(best, 'deductible', yearly(deductible))} deductible. You pay that much for your drugs first, "
                           "and then the plan starts paying its share.")
            if f["cap_reached_on"]:
                month = calendar.month_name[int(str(f["cap_reached_on"])[5:7])]
                out.append(f"You'd reach the {d.code('rule.cap', '$2,100')} yearly limit in {d.plan(best, 'cap_month', month)}. "
                           "After that you pay nothing more for covered drugs that year.")
            if f["highest_month"]:
                out.append(f"Your most expensive month would be about {d.plan(best, 'peak', monthly(f['highest_month']))}.")

        for code, drug in step_flags(best, names):
            out.append(f"On this plan, {d.drug(drug)} {STEP_TEXT[code]}.")
    if "could_save_at_other_pharmacy" in codes:
        s = codes["could_save_at_other_pharmacy"]
        out.append(f"You could save about {d.plan(best, 'save', yearly(s['amount']))} a year on this plan at {d.plan(best, 'save_at', s['pharmacy'])}.")
    if f["star_rating"] is not None:
        out.append(f"Medicare gives it {d.plan(best, 'stars', f['star_rating'])} out of 5 stars.")
    return out


def range_text(d, key, amounts, money):
    low, high = min(amounts), max(amounts)
    if money(low) == money(high):
        return f"about {d.code(key + '_low', money(low))}"
    return f"{d.code(key + '_low', money(low))} to {d.code(key + '_high', money(high))}"


def other_plans(d, ranking, best, shown):
    extra_help, has_drugs = ranking["extra_help"], ranking["has_drugs"]
    out = []
    for p in shown:
        f = p["facts"]
        if not has_drugs or extra_help:
            premium = f["extra_help_monthly_premium"] if extra_help else f["monthly_premium"]
            after = " with Extra Help" if extra_help else ""
            out.append(f"{d.name(p)} has a premium of {d.plan(p, 'eh_premium' if extra_help else 'premium', monthly(premium))} a month{after}.")
        elif p["group"] == 1:
            more = f["annual_total"] - best["facts"]["annual_total"]
            text = f"{d.name(p)} also covers all your drugs and costs about {d.plan(p, 'total', yearly(f['annual_total']))} a year"
            shown_more = more > 0 and best["facts"]["annual_total"] > 0  # "$26, $26 more" says the same thing twice
            out.append(text + (f", {d.plan(p, 'more', yearly(more))} more than your best match." if shown_more else "."))
        else:
            missing = (f"doesn't take your pharmacy" if f["pharmacy_status"] == "out_of_network"
                       else f"doesn't cover {d.drug_list(f['drugs_not_covered'])}")
            out.append(f"{d.name(p)} {missing} and costs about {d.plan(p, 'total', yearly(f['annual_total']))} a year.")
            if f["pharmacy_status"] != "out_of_network":
                out += alternative_text(d, f)

    rest = [p for p in ranking["plans"] if p is not best and p not in shown]
    if not has_drugs:
        if rest:
            premiums = [p["facts"]["extra_help_monthly_premium" if extra_help else "monthly_premium"] for p in rest]
            premiums = [x for x in premiums if x is not None]
            if premiums:
                out.append(f"The other plans have premiums from {range_text(d, 'range.premium', premiums, monthly)} a month.")
    else:
        groups = [
            ([p for p in rest if p["group"] == 1], "more {plan} cover all your drugs", "range.covered"),
            ([p for p in rest if p["group"] == 2 and p["facts"]["pharmacy_status"] != "out_of_network"], "{plan} don't cover all your drugs", "range.uncovered"),
            ([p for p in rest if p["group"] == 2 and p["facts"]["pharmacy_status"] == "out_of_network"], "{plan} don't take your pharmacy", "range.out"),
        ]
        for plans, text, key in groups:
            if not plans:
                continue
            n = len(plans)
            line = d.code(key.replace("range", "count"), n) + " " + text.format(plan=plural(n, "plan", "plans"))
            if key == "range.uncovered":
                drugs = sorted({x for p in plans for x in p["facts"]["drugs_not_covered"]})
                line = line.replace("all your drugs", d.drug_list(drugs))
            if n == 1:
                line = line.replace(" don't ", " doesn't ").replace(" cover all", " covers all")
            if extra_help:
                premiums = [p["facts"]["extra_help_monthly_premium"] for p in plans if p["facts"]["extra_help_monthly_premium"] is not None]
                if premiums:
                    line += f". With Extra Help, {plural(n, 'its premium is', 'their premiums are')} {range_text(d, key, premiums, monthly)} a month"
            else:
                line += f". {plural(n, 'It costs', 'They cost')} {range_text(d, key, [p['facts']['annual_total'] for p in plans], yearly)} a year"
                if key == "range.uncovered":
                    line += ", paying full price for " + plural(len(drugs), "that drug", "those drugs")
            if key == "range.uncovered":
                # name the plans that cover the generic or another version, one sentence per drug
                for field, parts in (("generic_listed", generic_parts), ("other_form_listed", form_parts)):
                    by_drug = {}
                    for p in plans:
                        for pair in (p["facts"].get(field) or {}).items():
                            by_drug.setdefault(pair, []).append(p)
                    for (drug, other), having in sorted(by_drug.items()):
                        if n == 1:
                            who = "It does cover"
                        elif len(having) == n:
                            who = "All of them cover"
                        else:
                            who = join([d.name(p) for p in having]) + plural(len(having), " covers", " cover")
                        line += f". {who} {join(parts(d, {drug: other}))}"
            out.append(line + ".")
        unknown = [p for p in rest if p["group"] == 3]
        if unknown:
            out.append(f"We couldn't estimate {d.code('count.unknown', len(unknown))} {plural(len(unknown), 'plan', 'plans')}.")
    out.append(f"All {d.code('count.all', len(ranking['plans']))} plans are in the table below.")
    return out


def questions(d, ranking, best, names, not_included, unlisted=()):
    asks = []
    for code, drug in step_flags(best, names):
        asks.append(STEP_QUESTION[code].format(drug=d.drug(drug)))
    for name in unlisted:
        asks.append(f"Is there a drug like {d.drug(name)} on this plan's drug list that I could ask my doctor about?")
    for name in not_included:
        asks.append(f"What would {d.drug(names.get(name, name))} cost on this plan?")
    if ranking["extra_help"] and ranking["has_drugs"]:
        asks.append("How much would each of my drugs cost with Extra Help on this plan?")
    if best["group"] == 2 and best["facts"]["drugs_not_covered"] and best["facts"]["pharmacy_status"] != "out_of_network":
        generics, forms = best["facts"]["generic_listed"], best["facts"].get("other_form_listed", {})
        for brand, generic in generics.items():
            asks.append(f"Would the generic, {d.drug(generic)}, work for me instead of {d.drug(brand)}?")
        for drug, other in forms.items():
            asks.append(f"Would {d.drug(other)} work for me instead of {d.drug(drug)}?")
        others = [x for x in best["facts"]["drugs_not_covered"] if x not in generics and x not in forms]
        if others:
            asks.append(f"Does the plan cover a drug like {d.drug_list(others)} that I could ask my doctor about?")
    if ranking["has_drugs"]:
        asks.append("Is my pharmacy in the plan's network next year, and is it a preferred pharmacy?")
        asks.append("Will all my drugs still be on the plan's drug list next year?")
    else:
        asks.append("If I start a new drug, will this plan cover it?")
    return asks[:4]


def build(ranking, names=None, not_included=(), unlisted=()):
    """The report written by code, with codes in place of the numbers. Returns (draft, values)."""
    names = names or {}
    best, *shown = top_plans(ranking)
    d = Draft()
    d.code("rule.cap", "$2,100")  # used in the definitions, so it's always allowed
    parts = [
        "### " + HEADINGS[0], " ".join(best_match(d, ranking, best, names, unlisted)),
        "### " + HEADINGS[1], " ".join(other_plans(d, ranking, best, shown)),
        "### " + HEADINGS[2], "\n".join("- " + q for q in questions(d, ranking, best, names, not_included, unlisted)),
    ]
    return "\n\n".join(parts), d.values


def sections(text):
    """{heading: text} for the 3 sections, so the page can put each one next to what it explains."""
    parts = re.split(r"^#+\s*(.+?)\s*$", text, flags=re.M)
    return {heading: body.strip() for heading, body in zip(parts[1::2], parts[2::2])}


def fill(text, values):
    return CODE.sub(lambda m: values.get(m.group(1), m.group(0)), text)


def tidy(text):
    """Small fixes we make ourselves instead of asking again."""
    text = text.replace("**", "").replace("__", "")
    start = text.find("###")
    return text[start:].strip() if start >= 0 else text.strip()


# readability, Flesch-Kincaid grade with a simple syllable count
def syllables(word):
    word = word.lower()
    count = len(re.findall(r"[aeiouy]+", word))
    if word.endswith("e") and not word.endswith(("le", "ee")) and count > 1:
        count -= 1
    return max(count, 1)


def sentences(text):
    text = CODE.sub("it", text)  # a code counts as one short word
    lines = [l.strip("-# ").strip() for l in text.splitlines() if l.strip() and not l.startswith("#")]
    parts = [s for line in lines for s in re.split(r"(?<=[.!?:])\s+", line) if re.search(r"[A-Za-z]", s)]
    return parts


def reading(text):
    """(average words per sentence, grade)"""
    parts = sentences(text)
    words = [w for s in parts for w in re.findall(r"[A-Za-z']+", s)]
    if not parts or not words:
        return 0, 0
    per_sentence = len(words) / len(parts)
    grade = 0.39 * per_sentence + 11.8 * sum(syllables(w) for w in words) / len(words) - 15.59
    return round(per_sentence, 1), round(grade, 1)


def plan_words(values):
    """Words that would show the llm typed a plan name itself, like "Humana" or "Wellcare"."""
    words = set()
    for key, name in values.items():
        if key.endswith(".name"):
            first = name.split()[0]
            words.add(" ".join(name.split()[:2]) if first.lower() in ("prescription", "medicare", "plan") else first)
    return words


def check(text, draft, values):
    """Problems with the llm's version, in words we can send back to it. Empty means it's fine."""
    problems = []
    found = re.findall(r"^#+\s*(.+?)\s*$", text, re.M)
    if found != HEADINGS:
        problems.append("Use exactly these three headings, in this order: " + ", ".join(f"### {h}" for h in HEADINGS) + ".")

    used, needed = CODE.findall(text), CODE.findall(draft)
    unknown = sorted({c for c in used if c not in values})
    if unknown:
        problems.append("These codes don't exist, don't make up codes: " + ", ".join("{" + c + "}" for c in unknown) + ".")
    missing = [c for c in dict.fromkeys(needed) if c not in used]
    if missing:
        problems.append("Keep every code from the draft. These are missing: " + ", ".join("{" + c + "}" for c in missing) + ".")

    plain = PHONE.sub("", CODE.sub("", text))
    if "$" in plain:
        problems.append("Don't type dollar amounts. Use the codes, like {p1.total}.")
    allowed = set(re.findall(r"\d+", PHONE.sub("", CODE.sub("", draft))))
    typed = sorted(set(re.findall(r"\d+(?:[,.]\d+)*", plain)) - allowed)
    if typed:
        problems.append("Don't type numbers yourself (" + ", ".join(typed) + "). Use the codes.")
    names = sorted(w for w in plan_words(values) if re.search(r"\b" + re.escape(w) + r"\b", plain, re.I))
    if names:
        problems.append("Don't type plan names (" + ", ".join(names) + "). Use the codes, like {p1.name}.")

    order = [int(c[1:].split(".")[0]) for c in dict.fromkeys(used) if re.fullmatch(r"p\d+\.name", c)]
    if order != sorted(order):
        problems.append("Keep the plans in the same order as the draft.")
    sections = re.split(r"^#+.*$", text, flags=re.M)
    if len(sections) > 1 and "{p1.name}" in draft and "{p1.name}" not in sections[1]:
        problems.append("The best match section has to be about {p1.name}.")

    lower, draft_lower = plain.lower(), draft.lower()
    for term in TERMS:
        if term in lower and term not in draft_lower:
            problems.append(f"Don't bring up {term}, the draft doesn't mention it.")
    for phrase in BANNED:
        if phrase in lower:
            problems.append(f'Don\'t say "{phrase}".')

    words, draft_words = len(fill(text, values).split()), len(fill(draft, values).split())
    if words < 0.7 * draft_words:
        problems.append("Too short, you left out parts of the draft.")
    if words > max(400, 2 * draft_words):
        problems.append(f"Too long ({words} words). Keep it under {max(400, 2 * draft_words)} words.")
    per_sentence, grade = reading(text)
    draft_grade = reading(draft)[1]
    longest = max((len(re.findall(r"[A-Za-z']+", s)) for s in sentences(text)), default=0)
    if per_sentence > 20:
        problems.append(f"Sentences are too long ({per_sentence} words on average). Keep them under 20 words.")
    elif longest > 30:
        problems.append(f"One sentence is too long ({longest} words). Split it up.")
    if grade > max(8, draft_grade + 1):
        problems.append(f"Too hard to read (grade {grade}). Use shorter sentences and simpler words.")
    return problems


def write(ranking, names=None, not_included=(), complete=None, unlisted=()):
    """Returns {"text", "source", "problems", "draft"}. source is "llm", "llm_retry" or "draft".

    complete(system, user) -> str, defaults to the provider in llm_api. Raises llm_api.LLMUnavailable
    if there isn't one, the page then shows the draft."""
    complete = complete or llm_api.complete
    draft, values = build(ranking, names, not_included, unlisted)
    ask = f"Draft:\n\n{draft}"
    history = []
    for source in ("llm", "llm_retry"):
        text = tidy(complete(INSTRUCTIONS, ask))
        problems = check(text, draft, values)
        history.append({"source": source, "problems": problems})
        if not problems:
            return {"text": fill(text, values), "source": source, "problems": history, "draft": draft}
        ask = (f"Draft:\n\n{draft}\n\nYour last version:\n\n{text}\n\n"
               "Fix these problems and write the whole report again:\n" + "\n".join("- " + p for p in problems))
    return {"text": fill(draft, values), "source": "draft", "problems": history, "draft": draft}
