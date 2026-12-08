"""Checks how the llm gets picked from the settings. Run from app/: python -m unittest discover -s tests"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils import llm_api, settings  # noqa: E402


def env(**values):
    """Only these settings, so a .env on the computer running the tests doesn't change the answer."""
    keep = {k: v for k, v in os.environ.items() if k not in ("PLANWISE_LLM", "GEMINI_API_KEY")}
    return mock.patch.dict(os.environ, {**keep, **values}, clear=True)


class PickLLM(unittest.TestCase):
    def test_off_by_default(self):
        with env():
            self.assertEqual(settings.llm(), "off")
            self.assertFalse(llm_api.turned_on())
            with self.assertRaises(llm_api.LLMUnavailable):
                llm_api.complete("system", "user")

    def test_key_turns_on_gemini(self):
        with env(GEMINI_API_KEY="abc"):
            self.assertEqual(settings.llm(), "gemini")
            self.assertTrue(llm_api.turned_on())

    def test_blank_key_stays_off(self):
        with env(GEMINI_API_KEY="  "):
            self.assertEqual(settings.llm(), "off")

    def test_chosen_llm_wins(self):
        with env(PLANWISE_LLM="Ollama", GEMINI_API_KEY="abc"):
            self.assertEqual(settings.llm(), "ollama")
        with env(PLANWISE_LLM="off", GEMINI_API_KEY="abc"):
            self.assertEqual(settings.llm(), "off")


if __name__ == "__main__":
    unittest.main()
