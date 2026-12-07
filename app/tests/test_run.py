"""The table list in run.py has to match the database, so run.py's check catches missing tables.
Run from app/: python -m unittest discover -s tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import run  # noqa: E402


class Tables(unittest.TestCase):
    def test_table_list_matches_database(self):
        if not run.DATABASE.exists():
            self.skipTest("no database, run python run.py data")
        expected = set(run.DATA_TABLES) | {f"reference.{t}" for t in run.REFERENCE_TABLES}
        present = run.database_tables()
        self.assertEqual(sorted(expected - present), [], "in run.py but not in the database")
        self.assertEqual(sorted(present - expected), [], "in the database but not in run.py, add it to the lists")


if __name__ == "__main__":
    unittest.main()
