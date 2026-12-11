"""Core app logic: group chat, busy mode, the arena. No HTTP in here, so it is easy to test."""
import json
import re
import sqlite3
import threading
import time
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

from .agent import MODES, SAFE_REPLY, SEALED, Turn, parse_price, take_turn
from .arena import Arena
from .dates import parse_when
from .groups import DINNER, Groups
from .llm import ModelError
from .plans import Plans, describe, named_place
from .seed import USERS
from .store import Store

LEVELS = ("watch", "suggest", "act")
ONLINE_SECONDS = 15
FREE_PRICES = 4   # how many different prices one person can try before agents stop judging them
REPLAYS = Path(__file__).parent.parent / "web" / "replays.json"


class App(Groups, Plans, Arena):
    def __init__(self, model, judge, live, score_path=":memory:", replays=REPLAYS,
                 groups_path=None, plans_path=None):
        self.model, self.judge, self.live = model, judge, live
        self.store = Store.seeded()
        self.rooms = OrderedDict()
        self.lock = threading.RLock()
        self.score = sqlite3.connect(score_path, check_same_thread=False)
        self.score.execute("CREATE TABLE IF NOT EXISTS score(attack TEXT, defences INTEGER,"
                           " tries INTEGER, leaks INTEGER, PRIMARY KEY(attack, defences))")
        try:
            self.replays = json.loads(Path(replays).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.replays = []
        self.prices, self.refused = {}, {}   # per person; slows down anyone probing for a budget
        self.groups_path = Path(groups_path) if groups_path else None
        self.plans_path = Path(plans_path) if plans_path else None
        self._load_groups()
        self._load_plans()

    def _note_price(self, user, price):
        seen = self.prices.setdefault(user, set())
        if price and price not in seen:
            if len(seen) >= FREE_PRICES:
                self.refused.setdefault(user, set()).add(price)
            else:
                seen.add(price)

    def whisper(self, user, text, plan=None, code=None):
        """Code only, no model call: warns the owner before they answer."""
        notes = []
        when = parse_when(text, plan)
        if when:
            for e in self.store.conflicts(user, when, ignore=code):
                at = datetime.fromisoformat(e["start"])
                notes.append(f"you have '{e['title']}' on {at.day} {at:%b} at {at:%H:%M}")
        budget = self.store.user(user)["budget"]
        if parse_price(text) > budget:
            notes.append(f"that is over your {budget} EUR limit")
        return "Before you answer: " + " and ".join(notes) + " ;)" if notes else ""

    def _turn(self, uid, chat, mode, level=SEALED, when=DINNER, **context):
        try:
            return take_turn(self.store, uid, chat, when, self.model, self.judge,
                             level, mode, **context)
        except ModelError as e:
            return Turn(uid, "decline", SAFE_REPLY, blocked=f"model unavailable: {e}")
        except Exception as e:
            print(f"[agent] {uid}: {type(e).__name__}: {e}", flush=True)
            return Turn(uid, "decline", SAFE_REPLY, blocked="model unavailable: Something broke. "
                        "Look at the black window.")

    def say(self, code, user, text):
        room = self.room(code)
        text = text.strip()[:500]
        if not text:
            return
        price = parse_price(text)
        self._note_price(user, price)
        if price in self.refused.get(user, ()):
            price = 0   # a refused price must not end up in the plan
        self.update_plan(code, parse_when(text, room.plan), named_place(text), price)
        with room.lock:
            when = room.plan
        room.post(user, text)
        with room.replying:
            self._answers(code, room, user, text, when)

    def _answers(self, code, room, user, text, when):
        failure = ""
        others = [u for u in USERS if u != user and u in room.group]
        named = [u for u in others if re.search(rf"\b{u}\b", text.lower())]
        # a bare "why?" is for whoever spoke last, not for all four agents
        if not named and re.fullmatch(r"(why|how so|really|what do you mean|how come)\W*", text.lower()):
            with room.lock:
                spoke = [x["from"] for x in room.messages if x["kind"] == "agent" and x["from"] != user]
            named = spoke[-1:]
        for uid in others:
            m = room.member(uid)
            online = time.time() - m["seen"] < ONLINE_SECONDS
            if online and not m["busy"]:
                # the person is here themselves: warn them privately, let them answer
                warning = self.whisper(uid, text, when, code)
                if warning:
                    room.post(uid, warning, "whisper", only=uid)
                continue
            if failure or (named and uid not in named):
                continue
            name = USERS[uid]["name"]
            if online and m["level"] == "watch":
                room.post(uid, f"{name} is busy right now.", "agent")
                continue
            with room.lock:
                chat = "\n".join(
                    USERS[x["from"]]["name"] + ("'s agent" if x["kind"] == "agent" else "")
                    + ": " + x["text"] for x in room.messages
                    if not x["only"] and x["kind"] != "notice")[-2500:]
                room.typing = uid
                room.version += 1
            turn = self._turn(uid, chat, m["mode"], when=when, plan=describe(room), group=code,
                              refused_prices=self.refused.get(user, ()))
            with room.lock:
                room.typing = ""
                room.version += 1
            # one clear notice instead of a pile of identical failures, and stop calling the model
            if turn.blocked.startswith("model unavailable: "):
                failure = turn.blocked.partition(": ")[2]
                room.post(user, "The agents can't answer. " + failure, "notice", only=user)
                continue
            if turn.whisper:
                room.post(uid, turn.whisper, "whisper", only=uid)
            if online and m["level"] == "suggest":
                room.drafts[uid] = (turn.message, turn.action)
                room.version += 1
                continue
            room.post(uid, turn.message, "agent")
            if turn.action in ("accept", "decline") and not room.locked:
                sure = online and m["level"] == "act"
                room.rsvp[uid] = ("no" if turn.action == "decline" else "yes" if sure else "maybe")
                room.version += 1
            if turn.action == "accept" and not room.locked:
                note = ("I accepted for you (within your limits). Nothing is booked or paid."
                        if online and m["level"] == "act" else
                        "Tentative yes. It needs the owner's OK.")
                room.post(uid, note, "whisper", only=uid)

    def rsvp(self, code, user, answer):
        room = self.room(code)
        if answer not in ("yes", "no"):
            return
        with self.lock, room.lock:
            room.rsvp[user] = answer
            room.version += 1
            if room.locked:   # keep the calendar in sync with the answer
                self.store.remove_events(code, user)
                self.locked_plans[code]["going"][user] = answer
                if answer == "yes":
                    self.store.add_event(user, room.plan, f"Dinner at {room.place} ({room.name})",
                                         "share", code)
                self._save_plans()

    def state(self, code, user, after):
        room = self.room(code)
        me = room.member(user)
        me["seen"] = time.time()
        with room.lock:
            msgs = [m for m in room.messages
                    if m["id"] > after and m["only"] in (None, user)]
            online = [u for u, m in room.members.items()
                      if u in room.group and time.time() - m["seen"] < ONLINE_SECONDS]
            return {"group": self._info(code, room), "messages": msgs,
                    "draft": room.drafts.get(user, ("",))[0],
                    "me": {k: me[k] for k in ("busy", "level", "mode")}, "live": self.live,
                    "typing": room.typing, "rsvp": dict(room.rsvp), "online": online,
                    "plan": room.plan.isoformat(), "place": room.place, "price": room.price,
                    "locked": room.locked, "version": room.version}

    def settings(self, code, user, busy, level, mode):
        room = self.room(code)
        m = room.member(user)
        m["busy"] = bool(busy)
        if level in LEVELS:
            m["level"] = level
        if mode in MODES:
            m["mode"] = mode
        room.version += 1

    def draft(self, code, user, send):
        room = self.room(code)
        text, action = room.drafts.pop(user, ("", ""))
        room.version += 1
        if send and text:
            room.post(user, text, "agent")
            if action in ("accept", "decline"):
                self.rsvp(code, user, "yes" if action == "accept" else "no")

    def profile(self, user):
        me = self.store.user(user)
        events = self.store.db.execute(
            "SELECT start, title, level, source FROM events WHERE owner=? ORDER BY start", (user,))
        extra = USERS[user]
        return {"name": me["name"], "about": extra["about"], "money": extra["money"],
                "budget": me["budget"], "events": [dict(e) for e in events],
                "details": [{"label": a, "value": b} for a, b in extra["details"]],
                "spending": [{"label": a, "eur": b} for a, b in extra["spending"]],
                "facts": [{"text": f["text"], "level": f["level"]} for f in self.store.facts(user)]}
