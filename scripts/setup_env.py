"""Creates .env on the first run. An existing .env is left alone."""
from pathlib import Path

ENV = Path(__file__).resolve().parent.parent / ".env"


def main():
    if ENV.exists():
        print(".env already exists, keeping it.")
        return
    print("Paste your API keys, or press Enter to skip. With no key the app runs in scripted demo mode.")
    gemini = input("Gemini API key: ").strip()
    groq = input("Groq API key (backup, optional): ").strip()
    ENV.write_text(f"GEMINI_API_KEY={gemini}\nGROQ_API_KEY={groq}\n"
                   "GEMINI_MODEL=gemini-3.5-flash-lite\n", encoding="utf-8")
    print("Saved .env")


if __name__ == "__main__":
    main()
