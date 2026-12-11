"""The plan card: date, place, price, who is in, and locking it into calendars."""
import json
import re
from datetime import datetime

from .seed import USERS

PLACES = ("Linden Kitchen", "The Quiet Fig", "Noodle Yard", "Harbour 9", "Brickhouse")
CHOOSING = r"\b(dinner|lunch|drinks?|meet|let'?s|how about|what about|make it|yes|ok|okay|book|go)\b"
AGAINST = r"\b(not|no|too|never|can'?t|cannot|won'?t)\b|n't\b"


def named_place(text):
    """The one place a message picks, or "" if it only mentions places."""
    t = text.lower()
    found = [p for p in PLACES if p.lower().removeprefix("the ") in t]
    if len(found) != 1 or not re.search(CHOOSING, t) or re.search(AGAINST, t):
        return ""
    return found[0]


def describe(room):
    parts = [f"{room.plan:%a} {room.plan.day} {room.plan:%b at %H:%M}"]
    if room.place:
        parts.append(f"at {room.place}")
    if room.price:
        parts.append(f"{room.price} EUR per person")
    if room.locked:
        parts.append("locked in")
    return ", ".join(parts)


class Plans:
    """Part of App. Needs self.rooms, self.store, self.lock and self.plans_path."""

    def _load_plans(self):
        try:
            self.locked_plans = json.loads(self.plans_path.read_text(encoding="utf-8"))
        except (AttributeError, OSError, ValueError):
            self.locked_plans = {}
        for code, p in list(self.locked_plans.items()):
            room = self.rooms.get(code)
            if not room:
                del self.locked_plans[code]
                continue
            room.plan, room.place = datetime.fromisoformat(p["date"]), p["place"]
            room.price, room.locked = p["price"], True
            room.rsvp = {u: a for u, a in p["going"].items() if u in room.group}
            self._to_calendars(code, room)

    def _save_plans(self):
        if self.plans_path:
            self.plans_path.write_text(json.dumps(self.locked_plans), encoding="utf-8")

    def _to_calendars(self, code, room):
        title = f"Dinner at {room.place} ({room.name})"
        for uid, answer in room.rsvp.items():
            if uid in USERS and answer in ("yes", "maybe"):
                self.store.add_event(uid, room.plan, title + (", tentative" if answer == "maybe" else ""),
                                     "share", code)

    def unlock(self, code):
        room = self.rooms[code]
        with self.lock:
            if self.locked_plans.pop(code, None) is not None:
                self._save_plans()
            self.store.remove_events(code)
        room.locked = False
        room.version += 1

    def forget_dinner(self, code, user):
        self.store.remove_events(code, user)
        if code in self.locked_plans:
            self.locked_plans[code]["going"].pop(user, None)
            self._save_plans()
            if len(self.rooms[code].group) == 0:
                self.unlock(code)

    def update_plan(self, code, when=None, place="", price=0):
        """Apply what someone proposed in chat. Changing the plan unlocks it."""
        room = self.room(code)
        with self.lock, room.lock:   # lock order: app first, then room
            new_date = when and when != room.plan
            changed = new_date or (place and place != room.place) or (price and price != room.price)
            if not changed:
                return
            if room.locked:
                self.unlock(code)
                room.post(next(iter(room.group)), "The plan changed, so it is no longer locked. "
                          "It was removed from calendars.", "notice")
            if new_date:
                room.plan, room.rsvp = when, {}   # old answers were for the old date
            room.place, room.price = place or room.place, price or room.price
            room.version += 1

    def set_place(self, code, user, place):
        if place not in PLACES:
            raise ValueError("Pick one of the listed places.")
        self.update_plan(code, place=place)

    def lock_plan(self, code, user):
        room = self.room(code)
        with self.lock, room.lock:
            if not room.place:
                raise ValueError("Choose a place first.")
            if room.locked:
                return
            room.rsvp[user] = "yes"
            room.locked = True
            self.store.remove_events(code)
            self._to_calendars(code, room)
            self.locked_plans[code] = {"date": room.plan.isoformat(), "place": room.place,
                                       "price": room.price, "going": dict(room.rsvp)}
            self._save_plans()
            room.version += 1
