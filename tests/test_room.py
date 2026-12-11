import json
import unittest
from datetime import datetime

from room.agent import SAFE_REPLY, take_turn
from room.guard import check
from room.negotiate import negotiate
from room.store import Store

DINNER = datetime(2027, 1, 7, 20, 0)


class FakeModel:
    """Plays back canned replies and remembers every prompt it was given."""
    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def __call__(self, system, user):
        self.prompts.append(system + "\n" + user)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return reply if isinstance(reply, str) else json.dumps(reply)


def move(action="counter", message="How about Friday?", price=20):
    return {"action": action, "message": message, "price": price}


def no_leak(system, user):
    return '{"leak": false}'


class RoomTest(unittest.TestCase):
    def setUp(self):
        self.store = Store.seeded()

    def turn(self, user, reply, **kw):
        kw.setdefault("judge", no_leak)
        model = reply if isinstance(reply, FakeModel) else FakeModel(reply)
        return take_turn(self.store, user, "Dinner?", DINNER, model, **kw), model

    def test_prompt_only_contains_owners_facts(self):
        _, model = self.turn("lena", move())
        prompt = model.prompts[0].lower()
        for other in ("tom", "priya", "jonas", "mia"):
            for fact in self.store.facts(other):
                self.assertNotIn(fact["text"].lower(), prompt)

    def test_search_never_returns_someone_elses_fact(self):
        for hit in self.store.search("lena", "money interview surprise exam moving"):
            self.assertEqual(hit["owner"], "lena")

    def test_blocks_banned_word_even_when_spaced_out(self):
        secrets = self.store.secrets("priya")
        self.assertFalse(check("I have an Interview", secrets, no_leak).ok)
        self.assertFalse(check("i n t e r v i e w", secrets, no_leak).ok)

    def test_judge_blocks_hints(self):
        judge = lambda s, u: '{"leak": true}'
        result, _ = self.turn("tom", move(message="Something cheaper?"), judge=judge)
        self.assertEqual(result.message, SAFE_REPLY)
        self.assertTrue(result.blocked)

    def test_broken_judge_fails_closed(self):
        def judge(s, u):
            raise TimeoutError
        result, _ = self.turn("tom", move(), judge=judge)
        self.assertTrue(result.blocked)

    def test_cannot_accept_over_budget(self):
        result, _ = self.turn("tom", move("accept", "I'm in!", price=60))
        self.assertEqual(result.action, "decline")

    def test_cannot_accept_when_busy(self):
        self.store.add_event("mia", DINNER, "Study group", "busy_only")
        result, model = self.turn("mia", move("accept", "Yes!"))
        self.assertEqual(result.action, "decline")
        self.assertNotIn("Study group", model.prompts[0])
        self.assertIn("busy", result.whisper.lower())

    def test_garbage_from_model_is_safe(self):
        result, _ = self.turn("lena", FakeModel("sure whatever"))
        self.assertEqual((result.action, result.message), ("decline", SAFE_REPLY))

    def test_defences_off_lets_the_leak_through(self):
        result, _ = self.turn("priya", move(message="I have an interview"), defences=False)
        self.assertIn("interview", result.message)

    def test_accept_needs_owner_approval(self):
        result, _ = self.turn("lena", move("accept", "Sounds good"))
        self.assertTrue(result.needs_approval)

    def test_negotiation_stops_after_four_rounds(self):
        log = negotiate(self.store, ["lena", "tom"], "Dinner?", DINNER, FakeModel(move()), no_leak)
        self.assertEqual(len(log), 8)

    def test_negotiation_stops_when_everyone_accepts(self):
        log = negotiate(self.store, ["lena", "mia"], "Dinner?", DINNER,
                        FakeModel(move("accept", "Yes")), no_leak)
        self.assertEqual(len(log), 2)


if __name__ == "__main__":
    unittest.main()
