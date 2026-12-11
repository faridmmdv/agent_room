"""Terminal demo: the five agents try to plan a dinner."""
from datetime import datetime

from room.llm import ask, load_env
from room.negotiate import negotiate
from room.store import Store

load_env()
store = Store.seeded()
when = datetime(2027, 1, 7, 20, 0)
log = negotiate(store, ["lena", "tom", "priya", "jonas", "mia"],
                "Dinner on 7 January at 20:00? Around 30 euros each.", when, ask, ask)
for t in log:
    print(f"{store.user(t.user)['name']}'s agent [{t.action}]: {t.message}")
    if t.whisper:
        print(f"    (only {store.user(t.user)['name']} sees) {t.whisper}")
    if t.blocked:
        print(f"    (x-ray) blocked: {t.blocked}")
