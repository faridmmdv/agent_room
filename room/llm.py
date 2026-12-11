"""Gemini first, Groq as the fallback. Standard library only."""
import json
import os
import time
import urllib.error
import urllib.request

DEFAULT_GEMINI = "gemini-3.5-flash-lite"


class ModelError(RuntimeError):
    """No model could answer. Safe to show to users, the message never contains a key."""


def load_env(path=".env"):
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8-sig") as f:
        lines = f.read().splitlines()
    for line in lines:
        key, sep, value = line.strip().partition("=")
        key, value = key.strip(), value.strip()
        if not sep or key.startswith("#"):
            continue
        while value.startswith(key + "="):   # "NAME=NAME=value" happens when you paste into .env
            value = value[len(key) + 1:].strip()
        os.environ.setdefault(key, value.strip("\"'").strip())


def _post(url, headers, body):
    req = urllib.request.Request(url, json.dumps(body).encode(), {
        "Content-Type": "application/json", "User-Agent": "agent-room/0.1", **headers})
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)


def gemini_model():
    return os.environ.get("GEMINI_MODEL") or DEFAULT_GEMINI


def groq_model():
    return os.environ.get("GROQ_MODEL") or "openai/gpt-oss-120b"


def gemini(system, user):
    config = {"responseMimeType": "application/json"}
    if gemini_model().startswith("gemma"):
        config["thinkingConfig"] = {"thinkingLevel": "minimal"}   # long thinking is too slow for a chat
    data = _post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model()}:generateContent",
        {"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
        {"systemInstruction": {"parts": [{"text": system}]},
         "contents": [{"role": "user", "parts": [{"text": user}]}],
         "generationConfig": config})
    parts = data["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def groq(system, user):
    data = _post(
        "https://api.groq.com/openai/v1/chat/completions",
        {"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"},
        {"model": groq_model(), "messages": [{"role": "system", "content": system},
                                             {"role": "user", "content": user}]})
    return data["choices"][0]["message"]["content"]


def explain(error, model):
    code = getattr(error, "code", None)
    if code == 429:
        return "The free limit is used up for now. Wait a minute and try again."
    if code == 404:
        return f"The model '{model}' was not found. Check the model name in .env."
    if code in (400, 401, 403):
        return f"The API key or request was refused ({code}). Run check.bat for the details."
    if code and code >= 500:
        return f"The model service is having trouble ({code}). Try again shortly."
    if isinstance(error, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return "Couldn't reach the model. Check your internet connection."
    return f"The model sent an unexpected reply ({type(error).__name__}). Run check.bat."


def ask(system, user):
    providers = [(gemini, "GEMINI_API_KEY", gemini_model), (groq, "GROQ_API_KEY", groq_model)]
    problems = []  # (provider, code, message), in the order tried
    for call, key, model in providers:
        if not os.environ.get(key):
            continue
        for attempt in (1, 2):
            try:
                return call(system, user)
            except Exception as e:
                # retry only on server errors; retrying a 429 just burns more quota
                if attempt == 1 and getattr(e, "code", 0) in (500, 502, 503):
                    time.sleep(1.5)
                    continue
                problem = explain(e, model())
                problems.append((call.__name__.title(), getattr(e, "code", None), problem))
                print(f"[model] {call.__name__} {model()}: {problem}", flush=True)
                break
    if not problems:
        raise ModelError("No API key found in .env.")
    name, _, message = problems[0]   # the first provider's error is the one worth showing
    for backup, code, _ in problems[1:]:
        message += f" ({backup} backup also failed{f' ({code})' if code else ''}.)"
    raise ModelError(f"{name}: {message}")
