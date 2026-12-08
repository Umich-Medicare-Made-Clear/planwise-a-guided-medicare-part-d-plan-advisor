"""All the app settings. They come from environment variables or a .env file at the repo root
(.env is gitignored). .env.example at the repo root lists them and is the template for .env.

    PLANWISE_LLM     ollama, gemini or off. If not set: gemini when GEMINI_API_KEY is set,
                     otherwise off. The app runs with no llm until a key is added
    OLLAMA_MODEL     default qwen3.5:9b
    OLLAMA_URL       default http://localhost:11434
    GEMINI_API_KEY   needed for gemini, from Google AI Studio
    GEMINI_MODEL     default gemini-3.8-flash
    PLANWISE_DEBUG   1 shows the testing sections (intake and ranking data, drug ids)

The llm ones are functions so they're read each time, not just when the app starts.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

DEBUG = os.getenv("PLANWISE_DEBUG", "") == "1"


def llm():
    chosen = os.getenv("PLANWISE_LLM", "").strip().lower()
    if chosen:
        return chosen
    return "gemini" if gemini_api_key() else "off"


def ollama_model():
    return os.getenv("OLLAMA_MODEL", "qwen3.5:9b")


def ollama_url():
    return os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")


def gemini_api_key():
    return os.getenv("GEMINI_API_KEY", "").strip()


def gemini_model():
    return os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
