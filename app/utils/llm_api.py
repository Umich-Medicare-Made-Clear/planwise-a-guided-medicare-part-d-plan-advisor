"""Sends a prompt to the llm and returns the answer. What we ask and how we check the answer is in
utils/report.py.

Settings, from environment variables or a .env file at the repo root (.env is gitignored):
    PLANWISE_LLM     ollama (default), gemini or off
    OLLAMA_MODEL     default qwen3.5:9b
    OLLAMA_URL       default http://localhost:11434
    GEMINI_API_KEY   needed for gemini, from Google AI Studio
    GEMINI_MODEL     default gemini-3.8-flash
"""
import json
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class LLMUnavailable(Exception):
    pass


def provider():
    return os.getenv("PLANWISE_LLM", "ollama").strip().lower()


def model():
    if provider() == "gemini":
        return os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
    return os.getenv("OLLAMA_MODEL", "qwen3.5:9b")


def ollama(system, user):
    url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/") + "/api/chat"
    body = {"model": model(), "stream": False, "think": False, "options": {"temperature": 0.2},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    try:
        response = requests.post(url, json=body, timeout=(5, 300))
    except requests.ConnectionError:
        raise LLMUnavailable("Ollama isn't running. Start it, or set PLANWISE_LLM=gemini.")
    if response.status_code != 200:
        raise LLMUnavailable(f"Ollama answered {response.status_code}: {response.text[:200]}")
    return response.json().get("message", {}).get("content", "")


def gemini(system, user):
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise LLMUnavailable("No GEMINI_API_KEY set.")
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0.2}}
    try:
        response = requests.post(GEMINI_URL.format(model=model()), json=body, headers={"x-goog-api-key": key}, timeout=(5, 120))
    except requests.ConnectionError:
        raise LLMUnavailable("Couldn't reach the Gemini API.")
    if response.status_code != 200:
        raise LLMUnavailable(f"Gemini answered {response.status_code}: {response.text[:200]}")
    parts = [part.get("text", "") for c in response.json().get("candidates", []) for part in c.get("content", {}).get("parts", [])]
    return "".join(parts)


def stream_ollama(system, messages):
    url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/") + "/api/chat"
    body = {"model": model(), "stream": True, "think": False, "options": {"temperature": 0.3},
            "messages": [{"role": "system", "content": system}] + messages}
    try:
        response = requests.post(url, json=body, stream=True, timeout=(5, 300))
    except requests.ConnectionError:
        raise LLMUnavailable("Ollama isn't running. Start it, or set PLANWISE_LLM=gemini.")
    if response.status_code != 200:
        raise LLMUnavailable(f"Ollama answered {response.status_code}: {response.text[:200]}")
    for line in response.iter_lines():
        if line:
            yield json.loads(line).get("message", {}).get("content", "")


def stream_gemini(system, messages):
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise LLMUnavailable("No GEMINI_API_KEY set.")
    url = GEMINI_URL.replace(":generateContent", ":streamGenerateContent?alt=sse").format(model=model())
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]} for m in messages],
            "generationConfig": {"temperature": 0.3}}
    try:
        response = requests.post(url, json=body, headers={"x-goog-api-key": key}, stream=True, timeout=(5, 120))
    except requests.ConnectionError:
        raise LLMUnavailable("Couldn't reach the Gemini API.")
    if response.status_code != 200:
        raise LLMUnavailable(f"Gemini answered {response.status_code}: {response.text[:200]}")
    for line in response.iter_lines(decode_unicode=True):
        if line and line.startswith("data: "):
            for c in json.loads(line[6:]).get("candidates", []):
                for part in c.get("content", {}).get("parts", []):
                    yield part.get("text", "")


def stream_chat(system, messages):
    """A chat answer a piece at a time, for st.write_stream. messages is [{"role", "content"}]."""
    if provider() == "gemini":
        return stream_gemini(system, messages)
    if provider() == "ollama":
        return stream_ollama(system, messages)
    raise LLMUnavailable("The llm is turned off (PLANWISE_LLM=off).")


def complete(system, user):
    try:
        if provider() == "gemini":
            return gemini(system, user)
        if provider() == "ollama":
            return ollama(system, user)
    except requests.RequestException as error:
        raise LLMUnavailable(f"The request to the llm failed: {error}")
    raise LLMUnavailable("The llm is turned off (PLANWISE_LLM=off).")
