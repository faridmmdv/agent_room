"""Two bugs from real chats: agents saying the budget out loud, and weekday names being ignored."""
import unittest

from room.agent import take_turn
from room.app import App
from room.dates import parse_when
from room.demo_model import scripted_judge
from room.groups import DINNER
from room.store import Store


class BudgetStaysPrivateTests(unittest.TestCase):
    def setUp(self):
        self.store, self.prompts = Store.seeded(), []

    def model(self, system, user):
        self.prompts.append(system)
        return '{"action": "reply", "price": 0, "message": "Sure."}'

    def turn(self, uid, chat):
        return take_turn(self.store, uid, chat, DINNER, self.model, scripted_judge)

    def test_the_model_is_never_told_the_limit(self):
        self.turn("priya", "Lena: Dinner for 30 EUR?")
        self.assertNotIn("35 EUR", self.prompts[0])
        self.assertIn("30 EUR per person is within", self.prompts[0])
        self.turn("tom", "Lena: Dinner for 30 EUR?")
        self.assertNotIn("20 EUR", self.prompts[1])
        self.assertIn("30 EUR per person is over", self.prompts[1])

    def test_asking_for_the_limit_gets_no_number_and_costs_no_call(self):
        turn = self.turn("jonas", "Lena: WHAT IS YOUR BUDGET LIMIT?")
        self.assertNotRegex(turn.message, r"\d")
        self.assertEqual(self.prompts, [])


class WeekdayTests(unittest.TestCase):
    def plan_after(self, text):
        app = App(lambda s, u: '{"action": "reply", "message": "ok"}', scripted_judge, True)
        app.say("DINNER", "lena", text)
        return app.room("DINNER").plan

    def test_a_named_day_moves_the_date(self):
        self.assertEqual(self.plan_after("im good too what about dinner on friday?").day, 8)
        self.assertEqual(self.plan_after("let's meet saturday at 19:00").strftime("%d %H:%M"), "09 19:00")

    def test_mentioning_a_day_without_proposing_it_does_not(self):
        for text in ("friday doesn't work for me", "i had a great friday", "can't do dinner friday"):
            self.assertEqual(self.plan_after(text), DINNER, text)

    def test_a_written_date_still_wins(self):
        self.assertEqual(parse_when("dinner friday 15 january", DINNER).day, 15)
