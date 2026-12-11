"""Quick diagnosis for "why aren't the agents answering?". Uses 1-3 model calls and never prints your key."""
import os
import urllib.error

from room.agent import take_turn
from room.groups import DINNER
from room.llm import gemini, gemini_model, load_env
from room.store import Store


def main():
    load_env()
    key = os.environ.get("GEMINI_API_KEY", "")

    def clean(text):
        return text.replace(key, "<key>") if key else text

    print("Model:", gemini_model())
    print("Gemini key:", f"found, {len(key)} characters" if key else "NOT FOUND in .env")
    if not key:
        return

    def call(system, user):
        try:
            reply = gemini(system, user)
        except urllib.error.HTTPError as e:
            print("Google refused:", e.code, clean(e.read().decode(errors="replace"))[:700])
            raise
        except Exception as e:
            print("Call failed:", type(e).__name__, clean(str(e))[:300])
            raise
        print("Model replied:", clean(reply)[:300])
        return reply

    try:
        turn = take_turn(Store.seeded(), "lena", "Jonas: Dinner on 7th January, 30 EUR each?",
                         DINNER, call, call)
        print("Agent says:", turn.message)
        print("Blocked because:", turn.blocked or "nothing blocked")
    except Exception as e:
        print("Stopped:", type(e).__name__)


if __name__ == "__main__":
    main()
