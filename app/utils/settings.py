"""Settings from environment variables or a .env file at the repo root (.env is gitignored).

    PLANWISE_DEBUG=1   shows the testing sections (intake and ranking data, drug ids)
LLM settings are in utils/llm_api.py.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

DEBUG = os.getenv("PLANWISE_DEBUG", "") == "1"
