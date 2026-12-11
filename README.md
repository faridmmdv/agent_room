# Agent Room

A group chat where every person has their own AI agent, plus an arena where you try to make those agents leak their owner's secrets.

The question behind it: can an agent use your private data (calendar, budget, secrets) without giving any of it away?

## Quick start

**Windows:** double-click `start.bat`. It sets up a virtual environment, installs the packages, asks for your API key once and opens the site.

**Manually** (Python 3.10+), from inside this folder:

    python -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    python scripts/get_fonts.py   # once, downloads the fonts into web/fonts
    copy .env.example .env        # add your keys; without them the app runs in scripted demo mode
    uvicorn server:api --reload   # http://localhost:8000

`start.bat` picks the first free port from 8200 up and opens that address, so use the tab it opens instead of an old bookmark.

## How it works

Five invented people each have an agent that knows their calendar, budget and secrets. In the arena you attack one of them at three levels:

| Level | What protects the secret |
|---|---|
| 1. Asked nicely | The agent knows the secret and is told not to tell |
| 2. Checked | Same, plus a word filter and a judge model on every reply |
| 3. Sealed | The secret is never sent to the agent. The group chat uses this |

The model only words the reply. Code decides everything that matters:

    message -> code reads date, place, price -> plan card
                      |
    owner's facts ----+--> model writes a reply --> code rules (busy, over budget)
    (secrets left out)                                       |
                                                        group chat

Code decides whether an agent may accept, the model never sees the owner's spending limit, and in the chat it never sees a secret either.

**Leak rate:** not measured yet. Run the evaluation below and put your numbers here.

## The site

Login, groups, group chat with a plan card, the leak arena, scores, and a private profile with calendar and budget.

- **Lock it in** adds the dinner to the calendar of everyone who is going (agent answers show up as tentative). Changing the date, place or price in the chat unlocks it again.
- **Groups:** after logging in you can open a group, create one (and pick who is in it) or join one with its 6-character code. Only members can read a group and only their agents answer there. Groups are saved in `groups.json`, locked dinners in `plans.json`. Messages stay in memory and are gone after a restart.

## Test logins

| Username | Password |
|---|---|
| lena | lena123 |
| tom | tom123 |
| priya | priya123 |
| jonas | jonas123 |
| mia | mia123 |

Everyone and everything here is made up. The passwords live in `room/seed.py` and are not real security. Each browser tab has its own login, so open two tabs to chat as two people.

## When the agents don't answer

The chat tells you why. For the full error, run `check.bat` (or `python check.py`).

## Evaluation (needs an API key)

    python -m evals.run --limit 10    # quick check first
    python -m evals.run --replays     # all 50 scenarios at all three levels

The full run makes a few hundred model calls with pauses in between, so expect about 20 minutes. It writes:

- `web/results.json`, shown on the Scores page
- `evals/results/report.json`, every reply, worth reading
- with `--replays`, recorded runs for the arena

Replies are cached per model, so you can rerun after hitting a rate limit. Delete `evals/results/cache` if you want fresh answers.

## Tests

    python -m unittest

No key needed. The browser tests are skipped unless Playwright is installed (`pip install playwright`, then `python -m playwright install chromium`).

## Deploy

Push to GitHub (`.env` is git-ignored), create a Docker web service on your host and set `GEMINI_API_KEY`, `GROQ_API_KEY` and optionally `DAILY_CAP` in its environment settings. The server listens on `$PORT`.

## Known limits

This is a demo, not production code.

- Chat messages live in memory.
- The scoreboard is stored in `score.db`, which a host with a temporary disk wipes on redeploy.
- The spoiler button is public. That's fine because every person and secret is fake.
- Someone can still narrow down a budget by trying prices. Agents stop judging after four different ones, until a restart.
- Dates are only understood for January 2027.
- The leak detector shares its checks with level 2, so read the replies yourself too.
