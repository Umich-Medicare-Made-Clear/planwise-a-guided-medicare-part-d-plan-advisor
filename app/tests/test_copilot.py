"""Checks on what the helper chat gets. They don't call the llm. Run from app/: python -m unittest discover -s tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils import copilot  # noqa: E402
from test_results import ranking  # noqa: E402


class Copilot(unittest.TestCase):
    def test_drug_lookup(self):
        lines = copilot.drug_lookup("is lipitor covered? and what about ventolin")
        self.assertTrue(any("Atorvastatin" in line and "can estimate" in line for line in lines))
        self.assertTrue(any("Albuterol" in line and "can't estimate" in line for line in lines))
        self.assertEqual(copilot.drug_lookup("what is a deductible"), [])

    def test_results_only_on_results_page(self):
        state = {"zip_code": "48104", "ranking": ranking(), "medications": []}
        self.assertIn("Plan 0", copilot.facts(state, "Your recommendations"))
        self.assertNotIn("Plan 0", copilot.facts(state, "Your medications"))
        self.assertIn("48104", copilot.facts(state, "Your medications"))

    def test_page_info(self):
        # what's on the page they're looking at, so it can answer "what if my drug isn't listed?"
        text = copilot.facts({"medications": []}, "Your medications")
        self.assertIn("My drug isn't in the list", text)
        self.assertNotIn("My pharmacy isn't listed", text)
        self.assertIn("My pharmacy isn't listed", copilot.facts({}, "Pharmacy preferences"))

    def test_drug_not_in_our_list(self):
        mystery = {"name": "Mystery", "dosage": "5 mg", "unlisted": True}
        state = {"ranking": ranking(), "medications": [mystery], "not_included": []}
        self.assertIn("Mystery 5 mg (not on any of the 12 plans' drug lists)", copilot.facts(state, "Your medications"))
        results_facts = copilot.facts(state, "Your recommendations")
        self.assertIn("Mystery 5 mg isn't on any of the 12 plans' drug lists", results_facts)  # the note on the page
        self.assertIn("Why each top plan is where it is", results_facts)
        self.assertIn("none of them cover it", copilot.system_prompt(state, "Your recommendations", "why isn't mystery covered?"))
        self.assertNotIn("typed in", copilot.system_prompt(state, "Your recommendations", "what is a deductible?"))

    def test_unmatched_amounts(self):
        system = copilot.system_prompt({"ranking": ranking(), "medications": []}, "Your recommendations", "why?")
        self.assertEqual(copilot.unmatched_amounts("It costs $1,000 a year, or $1,100.", system), [])
        self.assertEqual(copilot.unmatched_amounts("It costs $1,234.", system), ["1234"])


if __name__ == "__main__":
    unittest.main()
