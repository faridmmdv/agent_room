"""Downloads the Unbounded and Onest fonts once so the site serves them itself.
Visitors never hit Google (matters for GDPR). Run it with: python scripts/get_fonts.py"""
import re
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "web" / "fonts"
CSS = ("https://fonts.googleapis.com/css2?family=Onest:wght@400..700"
       "&family=Unbounded:wght@500..800&display=swap")
AGENT = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0 Safari/537.36"}


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=30) as r:
        return r.read()


def main():
    css = fetch(CSS).decode()
    blocks = re.findall(r"/\* (latin|latin-ext) \*/\s*(@font-face\s*{.*?})", css, re.S)
    if not blocks:
        raise SystemExit("Unexpected response, fonts not changed.")
    OUT.mkdir(parents=True, exist_ok=True)
    out = []
    for i, (subset, block) in enumerate(blocks):
        url = re.search(r"url\((https://[^)]+)\)", block).group(1)
        name = f"web-{i}-{subset}.woff2"
        (OUT / name).write_bytes(fetch(url))
        out.append(block.replace(url, name))
    (OUT / "fonts.css").write_text("\n".join(out), encoding="utf-8")
    print(f"Saved {len(out)} font files to {OUT}")


if __name__ == "__main__":
    main()
