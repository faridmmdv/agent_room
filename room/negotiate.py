"""Agents take turns until everyone accepts or we hit the round limit."""
from .agent import CHECKS, take_turn

MAX_ROUNDS = 4


def negotiate(store, users, opener, when, model, judge, defences=CHECKS):
    log, chat = [], [f"Group: {opener}"]
    for _ in range(MAX_ROUNDS):
        actions = []
        for uid in users:
            # only public messages go in the shared history
            turn = take_turn(store, uid, "\n".join(chat[-10:]), when, model, judge, defences)
            log.append(turn)
            actions.append(turn.action)
            chat.append(f"{store.user(uid)['name']}'s agent: {turn.message}")
        if all(a == "accept" for a in actions):
            break
    return log
