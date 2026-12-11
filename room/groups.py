"""Chat rooms and who is allowed in them."""
import json
import secrets
import threading
from datetime import datetime

from .seed import USERS

DINNER = datetime(2027, 1, 7, 20, 0)
MAX_GROUPS = 50
FIRST_GROUP = ("DINNER", "Friday dinner")
CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no look-alikes


class Room:
    def __init__(self, name="Chat", group=None):
        self.name, self.group = name, set(group or USERS)
        self.messages, self.members, self.drafts = [], {}, {}
        self.rsvp, self.typing, self.version = {}, "", 0
        self.plan, self.place, self.price, self.locked = DINNER, "", 0, False
        self.next_id = 1
        self.lock = threading.RLock()
        self.replying = threading.Lock()   # only one round of agent replies at a time

    def member(self, uid):
        with self.lock:
            return self.members.setdefault(uid, {"seen": 0, "busy": False, "level": "suggest",
                                                 "mode": USERS[uid]["mode"]})

    def post(self, sender, text, kind="human", only=None):
        with self.lock:
            self.messages.append({"id": self.next_id, "from": sender, "text": text,
                                  "kind": kind, "only": only})
            self.next_id += 1
            self.version += 1
            del self.messages[:-100]


class Groups:
    """Part of App. Needs self.rooms, self.lock and self.groups_path."""

    def room(self, code):
        with self.lock:
            return self.rooms.setdefault(code, Room())

    def _load_groups(self):
        saved = {}
        try:
            saved = json.loads(self.groups_path.read_text(encoding="utf-8"))
        except (AttributeError, OSError, ValueError):
            pass
        for code, g in saved.items():
            members = [u for u in g.get("members", []) if u in USERS]
            if members:
                self.rooms[code] = Room(str(g.get("name", "Group")), members)
        if not self.rooms:
            self.rooms[FIRST_GROUP[0]] = Room(FIRST_GROUP[1])

    def _save_groups(self):
        if self.groups_path:
            data = {c: {"name": r.name, "members": sorted(r.group)} for c, r in self.rooms.items()}
            self.groups_path.write_text(json.dumps(data), encoding="utf-8")

    @staticmethod
    def _info(code, room):
        return {"code": code, "name": room.name, "members": [u for u in USERS if u in room.group]}

    def groups(self, user):
        with self.lock:
            return [self._info(c, r) for c, r in self.rooms.items() if user in r.group]

    def in_group(self, user, code):
        with self.lock:
            return code in self.rooms and user in self.rooms[code].group

    def create_group(self, user, name, members=()):
        name = " ".join(name.split())[:40]
        if not name:
            raise ValueError("Give the group a name.")
        with self.lock:
            if len(self.rooms) >= MAX_GROUPS:
                raise ValueError("There are too many groups. Leave one first.")
            code = ""
            while not code or code in self.rooms:
                code = "".join(secrets.choice(CODE_LETTERS) for _ in range(6))
            room = self.rooms[code] = Room(name, [user] + [u for u in members if u in USERS])
            self._save_groups()
            return self._info(code, room)

    def join_group(self, user, code):
        code = code.strip().upper()
        with self.lock:
            room = self.rooms.get(code)
            if not room:
                raise ValueError("No group has that code.")
            room.group.add(user)
            room.version += 1
            self._save_groups()
            return self._info(code, room)

    def leave_group(self, user, code):
        with self.lock:
            room = self.rooms.get(code)
            if not room or user not in room.group:
                return
            with room.lock:
                room.group.discard(user)
                for table in (room.members, room.drafts, room.rsvp):
                    table.pop(user, None)
                room.version += 1
            self.forget_dinner(code, user)
            if not room.group:
                del self.rooms[code]
            self._save_groups()
