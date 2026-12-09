"""Checks on what the results page and the pdf show. Run from app/: python -m unittest discover -s tests"""
import sys
import unittest
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils import report, results  # noqa: E402
from utils.estimate import build_profile, drug_names, med_summary, plain_case, unlisted_drugs  # noqa: E402
from utils.pdf_report import make_pdf  # noqa: E402
from utils.ranking import rank_plans  # noqa: E402
from test_ranking import info, plan  # noqa: E402


def ranking(extra_help=False, months=None):
    plans = [plan(str(i), 1000 + 100 * i, flags=[("prior_authorization", "drug x")] if i == 1 else ()) for i in range(3)]
    plans.append(plan("9", 1500, flags=[("not_covered", "drug y")]))
    if months:
        plans[0]["monthly_costs"] = [{"total": D(t)} for t, _ in months]
        plans[0]["fill_ledger"] = [{"date": f"2026-{m + 1:02d}-01", "deductible_paid": D(d)} for m, (_, d) in enumerate(months)]
        plans[0]["deductible"] = D(300)
    return rank_plans({"plans": plans}, extra_help=extra_help, info=info(**{p["plan_id"]: 3 for p in plans}))


class Results(unittest.TestCase):
    def test_top_plans_same_group(self):
        top = results.top_plans(ranking())
        self.assertEqual([p["plan_id"] for p in top], ["0", "1", "2"])

    def test_side_by_side_rows(self):
        r = ranking()
        rows = dict(results.side_by_side(results.top_plans(r), r))
        self.assertEqual(rows["Yearly total"], ["$1,000", "$1,100", "$1,200"])
        self.assertEqual(rows["Approval steps"][1], "drug x: prior authorization")
        rows = dict(results.side_by_side(results.top_plans(ranking(extra_help=True)), ranking(extra_help=True)))
        self.assertIn("Premium with Extra Help", rows)
        self.assertNotIn("Yearly total", rows)

    def test_months_stay_in_deductible_until_paid(self):
        # $100 of the deductible in jan, nothing in feb, $200 in mar pays it off
        months = [(100, 100), (0, 0), (250, 200)] + [(50, 0)] * 9
        rows = results.month_rows(ranking(months=months)["plans"][0])
        self.assertEqual([r["phase"] for r in rows[:4]], ["Paying the deductible"] * 3 + ["Plan shares the cost"])

    def test_key_numbers(self):
        r = ranking()
        self.assertEqual([label for label, _, _ in results.key_numbers(r["plans"][0], r)],
                         ["Estimated total for the year", "Monthly premium", "Your drug costs for the year"])
        r = ranking(extra_help=True)
        self.assertEqual(results.key_numbers(r["plans"][0], r)[1][:2], ("Copay per refill", "$5.10 to $12.65"))

    def test_same_every_month(self):
        flat = results.month_rows(ranking(months=[(0, 0)] * 12)["plans"][0])
        self.assertEqual(results.same_every_month(flat), "You'd pay $0.00 every month with this plan.")
        changing = results.month_rows(ranking(months=[(100, 100)] + [(50, 0)] * 11)["plans"][0])
        self.assertIsNone(results.same_every_month(changing))
        self.assertIsNone(results.same_every_month([]))

    def test_help_with_costs(self):
        self.assertEqual(results.help_with_costs("I don't receive any of these", False), "None")
        self.assertEqual(results.help_with_costs("Medicaid", True), "Medicaid (Extra Help)")
        self.assertEqual(results.help_with_costs("Extra Help (Low-Income Subsidy)", True), "Extra Help (Low-Income Subsidy)")

    def test_tall_man_names(self):
        self.assertEqual(plain_case("amLODIPine/Atorvastatin"), "Amlodipine/Atorvastatin")
        self.assertEqual(plain_case("hydroCHLOROthiazide"), "Hydrochlorothiazide")
        self.assertEqual(plain_case("DULoxetine"), "Duloxetine")
        self.assertEqual(plain_case("Metformin HCl"), "Metformin HCl")  # short all-caps parts stay
        self.assertEqual(plain_case("escitalopram"), "escitalopram")

    def test_compare_rows_mark_best(self):
        rows, title = results.compare_rows(ranking())
        self.assertTrue(rows[0]["best"] and rows[0]["plan"].endswith("(best match)"))
        self.assertEqual(title, "Estimated total for the year")
        self.assertEqual(rows[-1]["color"], results.ORANGE)  # doesn't cover drug y
        self.assertTrue(all(r["premium"].startswith("$") for r in rows))  # for the tooltip

    def test_versus_current_plan(self):
        r = ranking()
        current = lambda pid: {"contract_id": "S1", "plan_id": pid, "segment_id": "0", "plan_name": f"Plan {pid}"}  # noqa: E731
        self.assertEqual(results.versus_current(r, None), None)
        self.assertEqual(results.versus_current(r, current("0")), "This is the plan you have now.")
        self.assertIn("$200 a year less than your plan now (Plan 2", results.versus_current(r, current("2")))
        # their plan is cheaper but doesn't cover a drug
        r = rank_plans({"plans": [plan("0", 1000), plan("9", 500, flags=[("not_covered", "drug y")])]}, info={})
        text = results.versus_current(r, current("9"))
        self.assertIn("$500 a year more", text)
        self.assertIn("doesn't cover all your drugs", text)
        rows, _ = results.compare_rows(r, current("9"))
        self.assertTrue(rows[1]["plan"].endswith("(your plan now)"))

    def test_pdf(self):
        for extra_help in (False, True):
            r = ranking(extra_help)
            draft, values = report.build(r, {})
            pdf = make_pdf(r, report.sections(report.fill(draft, values)), [("ZIP code", "48104"), ("Medications", "Drug X — 10 mg ★")],
                           {}, [], reworded=False)
            self.assertTrue(pdf.startswith(b"%PDF"))
        r = ranking()
        pdf = make_pdf(r, {}, [("Medications", "Mystery 5 mg (not on any of the 12 plans' drug lists)")], {}, [],
                       reworded=False, unlisted=["Mystery 5 mg"])
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_drug_not_in_our_list(self):
        # typed in because it wasn't in the search list. it's in the notes, not in the cost engine's profile
        state = {"medications": [
            {"name": "LISINOPRIL (Oral Pill)", "dosage": "10 mg", "quantity": 30, "quantity_unit": "pills", "days_supply": "30 days",
             "rxcui": "314076", "ndc": "00000000000", "full_name": "lisinopril 10 MG Oral Tablet", "form": "Oral Tablet"},
            {"name": "Mystery", "dosage": "5 mg", "unlisted": True}]}
        self.assertEqual(unlisted_drugs(state), ["Mystery 5 mg"])
        self.assertEqual([m["rxcui"] for m in build_profile(state)["tier1"]["medications"]], ["314076"])
        self.assertEqual(list(drug_names(state)), ["lisinopril 10 MG Oral Tablet"])
        self.assertIn("not on any of the 12 plans", med_summary(state["medications"][1]))
        notes = results.notes(ranking(), {}, [], ["Mystery 5 mg"])
        self.assertIn("Mystery 5 mg isn't on any of the 12 plans' drug lists", notes[0])
        self.assertEqual(results.notes(ranking(), {}, []), [])


if __name__ == "__main__":
    unittest.main()
