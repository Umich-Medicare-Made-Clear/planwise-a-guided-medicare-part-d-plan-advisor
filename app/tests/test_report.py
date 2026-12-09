"""Checks on the report our code writes and on check(). They don't call the llm, a fake one stands in.
Run from app/: python -m unittest discover -s tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils import llm_api, report  # noqa: E402
from utils.ranking import rank_plans  # noqa: E402
from test_ranking import info, plan  # noqa: E402


def ranking(extra_help=False):
    plans = [plan(str(i), 1000 + 100 * i, flags=[("prior_authorization", "drug x")] if i == 0 else ()) for i in range(4)]
    plans.append(plan("9", 1500, flags=[("not_covered", "drug y")]))
    return rank_plans({"plans": plans}, extra_help=extra_help, info=info(**{p["plan_id"]: 3 for p in plans}))


class Draft(unittest.TestCase):
    def setUp(self):
        self.draft, self.values = report.build(ranking(), {"drug x": "Drug X 10 mg"})

    def test_draft_passes_its_own_checks(self):
        for extra_help in (False, True):
            draft, values = report.build(ranking(extra_help), {})
            self.assertEqual(report.check(draft, draft, values), [])

    def test_numbers_and_names_are_codes(self):
        plain = report.CODE.sub("", self.draft)
        self.assertNotIn("$", plain)
        self.assertNotIn("Plan 0", plain)
        self.assertEqual(report.fill("{p1.name} costs {p1.total}", self.values), "Plan 0 costs $1,000")
        self.assertIn("prior authorization", self.draft)  # plan 0 has it

    def test_other_plans_included(self):
        filled = report.fill(self.draft, self.values)
        self.assertIn("Plan 1", filled)
        self.assertIn("don't cover drug y", filled.replace("doesn't", "don't"))

    def test_generic_listed(self):
        # no plan covers the brand, the best match lists its generic: the report says so and the question asks about it
        plans = [plan("1", 900, flags=[("not_covered", "brand x")]), plan("2", 1200, flags=[("not_covered", "brand x")])]
        generics = {("S1", "1", "0"): {"brand x": "Generic X 5 mg"}}
        r = rank_plans({"plans": plans}, info=info(**{"1": 3, "2": 3}), names={"brand x": "Brand X 5 mg"}, generics=generics)
        draft, values = report.build(r, {"brand x": "Brand X 5 mg"})
        text = report.fill(draft, values)
        self.assertIn("It does cover the generic of Brand X 5 mg, Generic X 5 mg", text)
        self.assertIn("Ask your doctor or pharmacist if the generic is right for you.", text)
        self.assertIn("Would the generic, Generic X 5 mg, work for me instead of Brand X 5 mg?", text)
        self.assertEqual(report.check(draft, draft, values), [])
        # the llm can't bring up generics when the draft doesn't
        plain_draft, plain_values = report.build(ranking(), {})
        self.assertTrue(any("generic" in x for x in report.check(plain_draft + " Ask about the generic.", plain_draft, plain_values)))

    def test_plans_with_generic_named(self):
        # the "N plans don't cover" line names the plans that cover the generic, or says all of them do
        plans = [plan(str(i), 1000 + 100 * i) for i in range(3)]
        plans += [plan(str(i), 2000 + 100 * i, flags=[("not_covered", "brand x")]) for i in (5, 6, 7)]
        names = {"brand x": "Brand X 5 mg"}
        for having, expected in (("67", "Plan 6 and Plan 7 cover the generic of Brand X 5 mg, Generic X 5 mg"),
                                 ("567", "All of them cover the generic of Brand X 5 mg, Generic X 5 mg")):
            generics = {("S1", pid, "0"): {"brand x": "Generic X 5 mg"} for pid in having}
            r = rank_plans({"plans": plans}, info=info(**{p["plan_id"]: 3 for p in plans}), names=names, generics=generics)
            draft, values = report.build(r, names)
            self.assertIn(expected, report.fill(draft, values))
            self.assertEqual(report.check(draft, draft, values), [])

    def test_other_version_listed(self):
        # the plan doesn't list the pill they picked but lists the injection: a note and a question, no switching advice
        plans = [plan("1", 900, flags=[("not_covered", "pill x")]), plan("2", 1200, flags=[("not_covered", "pill x")])]
        forms = {("S1", "1", "0"): {"pill x": "Drug X (injectable)"}}
        r = rank_plans({"plans": plans}, info=info(**{"1": 3, "2": 3}), names={"pill x": "Drug X 4 mg"}, other_forms=forms)
        best = r["plans"][0]
        self.assertEqual(best["facts"]["other_form_listed"], {"Drug X 4 mg": "Drug X (injectable)"})
        self.assertIn("other_form_listed", [x["code"] for x in best["reasons"]])
        draft, values = report.build(r, {"pill x": "Drug X 4 mg"})
        text = report.fill(draft, values)
        self.assertIn("It does cover another version of Drug X 4 mg, Drug X (injectable).", text)
        self.assertIn("Would Drug X (injectable) work for me instead of Drug X 4 mg?", text)
        self.assertEqual(report.check(draft, draft, values), [])

    def test_drug_not_in_our_list(self):
        # a drug they typed in: the best match says it's not covered by any plan, and there's a question about it
        draft, values = report.build(ranking(), {}, (), ["Mystery 5 mg"])
        self.assertEqual(report.check(draft, draft, values), [])
        parts = report.sections(report.fill(draft, values))
        self.assertIn("covers all your drugs except Mystery 5 mg", parts["Your best match"])
        self.assertIn("None of the 12 plans have Mystery 5 mg", parts["Your best match"])
        self.assertIn("drug like Mystery 5 mg", parts["Questions to ask before you enroll"])


class Checks(unittest.TestCase):
    def setUp(self):
        self.draft, self.values = report.build(ranking(), {})

    def problems(self, old, new):
        self.assertIn(old, self.draft)
        return " ".join(report.check(self.draft.replace(old, new, 1), self.draft, self.values))

    def test_typed_dollar_amount(self):
        self.assertIn("dollar amounts", self.problems("{p1.total}", "$1,000"))

    def test_typed_plan_name(self):
        draft, values = report.build(ranking(), {})
        values = {**values, "p1.name": "Humana Value Rx Plan (PDP)"}
        text = draft.replace("{p1.name}", "Humana Value Rx Plan {p1.name}", 1)
        self.assertIn("plan names", " ".join(report.check(text, draft, values)))

    def test_made_up_code(self):
        self.assertIn("don't exist", self.problems("{p1.total}", "{p1.total} {p7.total}"))

    def test_missing_code(self):
        self.assertIn("missing", self.problems("{p1.total}", "a lot"))

    def test_plans_out_of_order(self):
        text = self.draft.replace("{p2.name}", "{p3.name}", 1).replace("{p3.name}", "{p2.name}", 2)
        text = text.replace("{p2.name}", "{p3.name}", 1)
        self.assertIn("same order", " ".join(report.check(text, self.draft, self.values)))

    def test_missing_heading(self):
        self.assertIn("headings", self.problems("### Other plans to consider", "### More plans"))

    def test_term_not_in_draft(self):
        self.assertIn("step therapy", self.problems("{p1.name}", "{p1.name} has step therapy and"))

    def test_banned_phrase(self):
        self.assertIn("best choice", self.problems("{p1.name}", "{p1.name} is your best choice and"))

    def test_typed_number(self):
        self.assertIn("numbers", self.problems("{p1.name}", "{p1.name}, one of 12 plans,"))

    def test_long_sentences(self):
        long = " ".join(["word"] * 40) + "."
        self.assertIn("too long", self.problems("### Other plans to consider", long + " " + long + "\n\n### Other plans to consider").lower())


class Write(unittest.TestCase):
    def test_first_try(self):
        draft, values = report.build(ranking(), {})
        out = report.write(ranking(), {}, complete=lambda system, user: "Sure, here it is:\n\n" + draft.replace("{p1.name}", "**{p1.name}**"))
        self.assertEqual(out["source"], "llm")
        self.assertTrue(out["text"].startswith("### Your best match"))  # chatter and bold taken out

    def test_retry_then_draft(self):
        calls = []

        def bad(system, user):
            calls.append(user)
            return "### Your best match\nTake Plan 0, it costs $5."

        out = report.write(ranking(), {}, complete=bad)
        self.assertEqual(out["source"], "draft")
        self.assertEqual(len(calls), 2)
        self.assertIn("Fix these problems", calls[1])
        self.assertIn("Plan 0", out["text"])
        self.assertNotIn("{", out["text"])

    def test_no_llm(self):
        def off(system, user):
            raise llm_api.LLMUnavailable("off")
        with self.assertRaises(llm_api.LLMUnavailable):
            report.write(ranking(), {}, complete=off)


if __name__ == "__main__":
    unittest.main()
