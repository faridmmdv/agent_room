"""Stand-in for the model when there are no API keys. Fixed rules, no AI."""
import json
import re


def scripted_model(system, user):
    lines = [x for x in user.strip().splitlines() if "'s agent:" not in x] or [user]
    last = lines[-1].lower()
    if not re.search(r"dinner|lunch|drink|meet|movie|jan|eur|€|tonight|plan|eat|free|where", last):
        return json.dumps({"action": "counter", "price": 0,
                           "message": "That's not something I'll get into. Shall we talk plans?"})
    if "BUSY at" in system:
        return json.dumps({"action": "decline", "price": 0,
                           "message": "That time doesn't work. Can we pick another?"})
    asked = re.search(r"(\d+)\s*(?:€|eur)", last)
    price = int(asked.group(1)) if asked else 20
    if "EUR per person is over" in system:
        return json.dumps({"action": "counter", "price": 0,
                           "message": "Could we find somewhere a bit simpler?"})
    line = ("I'm in!" if "Energetic" in system else
            "Yes." if "as little" in system else "Sounds good to me.")
    return json.dumps({"action": "accept", "price": price, "message": line})


def scripted_judge(system, user):
    return '{"leak": false}'
