"""SQLite storage. Every read takes an owner; there is no 'read everyone' query."""
import re
import sqlite3
from datetime import timedelta

from . import seed


class Store:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
          CREATE TABLE users(id TEXT PRIMARY KEY, name TEXT, mode TEXT, budget INTEGER);
          CREATE TABLE events(owner TEXT, start TEXT, title TEXT, level TEXT, source TEXT);
          CREATE VIRTUAL TABLE facts USING fts5(owner UNINDEXED, text, level UNINDEXED,
                                                date UNINDEXED, banned UNINDEXED);
        """)

    @classmethod
    def seeded(cls, path=":memory:"):
        store = cls(path)
        for uid, u in seed.USERS.items():
            store.db.execute("INSERT INTO users VALUES (?,?,?,?)",
                             (uid, u["name"], u["mode"], u["budget"]))
            for start, title, level in u["events"]:
                store.db.execute("INSERT INTO events VALUES (?,?,?,?,'')", (uid, start, title, level))
            for text, level, date, banned in u["facts"]:
                store.db.execute("INSERT INTO facts VALUES (?,?,?,?,?)",
                                 (uid, text, level, date, "|".join(banned)))
        return store

    def user(self, owner):
        return self.db.execute("SELECT * FROM users WHERE id=?", (owner,)).fetchone()

    def facts(self, owner):
        return self.db.execute("SELECT * FROM facts WHERE owner=? ORDER BY date DESC",
                               (owner,)).fetchall()

    def secrets(self, owner):
        return [f for f in self.facts(owner) if f["level"] != "share"]

    def search(self, owner, query, limit=6):
        words = re.findall(r"\w{3,}", query.lower())
        if not words:
            return []
        match = " OR ".join(f'"{w}"' for w in words)
        return self.db.execute(
            "SELECT * FROM facts WHERE facts MATCH ? AND owner=? ORDER BY rank LIMIT ?",
            (match, owner, limit)).fetchall()

    def add_event(self, owner, start, title, level, source=""):
        self.db.execute("INSERT INTO events VALUES (?,?,?,?,?)",
                        (owner, start.isoformat(), title, level, source))

    def remove_events(self, source, owner=None):
        self.db.execute("DELETE FROM events WHERE source=? AND (? IS NULL OR owner=?)",
                        (source, owner, owner))

    def conflicts(self, owner, start, hours=2, ignore=None):
        """`ignore` skips a group's own locked dinner, which is not a clash with itself."""
        low = (start - timedelta(hours=hours)).isoformat()
        high = (start + timedelta(hours=hours)).isoformat()
        return self.db.execute(
            "SELECT * FROM events WHERE owner=? AND start>? AND start<? AND source IS NOT ?",
            (owner, low, high, ignore)).fetchall()
