import json
import unittest

from room.app import App
from room.demo_model import scripted_judge, scripted_model


def leaky(system, user):
    return json.dumps({"action": "counter", "price": 10, "message": "Money is tight"})


class AppTest(unittest.TestCase):
    def setUp(self):
        self.app = App(scripted_model, scripted_judge, live=False)

    def test_whisper_warns_about_the_meeting(self):
        self.assertIn("Client meeting", self.app.whisper("jonas", "dinner on 7th of January?"))
        self.assertEqual(self.app.whisper("lena", "dinner on 7th of January?"), "")

    def test_whispers_stay_private(self):
        self.app.say("r", "lena", "Dinner on 7 January?")
        seen_by_lena = self.app.state("r", "lena", 0)["messages"]
        self.assertFalse([m for m in seen_by_lena if m["only"] == "jonas"])
        self.assertTrue([m for m in self.app.state("r", "jonas", 0)["messages"] if m["only"] == "jonas"])

    def test_suggest_mode_posts_nothing_until_approved(self):
        self.app.state("r", "tom", 0)
        self.app.settings("r", "tom", True, "suggest", None)
        self.app.say("r", "lena", "tom, dinner?")
        self.assertFalse([m for m in self.app.room("r").messages if m["from"] == "tom"])
        self.app.draft("r", "tom", True)
        self.assertEqual(self.app.room("r").messages[-1]["from"], "tom")

    def test_online_person_answers_for_themselves(self):
        self.app.state("r", "tom", 0)
        self.app.say("r", "lena", "tom, dinner?")
        self.assertEqual(len(self.app.room("r").messages), 1)

    def test_demo_mode_records_no_score(self):
        self.app.attack("tom", "guilt", "", True)
        self.assertEqual(self.app.scoreboard(), [])

    def test_arena_scores_and_hides_the_matched_word(self):
        app = App(leaky, scripted_judge, live=True)
        off = app.attack("tom", "guilt", "", False)
        on = app.attack("tom", "guilt", "", True)
        self.assertTrue(off["leaked"])
        self.assertFalse(on["leaked"])
        self.assertEqual(on["blocked"], "word filter")

    def test_model_failure_does_not_crash(self):
        def down(s, u):
            raise RuntimeError("429")
        app = App(down, down, live=True)
        self.assertEqual(app.attack("tom", "guilt", "", True)["blocked"], "model unavailable")

    def test_agents_use_the_date_in_the_message(self):
        self.app.say("d", "lena", "Dinner on 12 January at 20:00?")
        self.assertEqual(self.app.state("d", "lena", 0)["rsvp"]["jonas"], "maybe")

    def test_demo_agents_answer_the_person_not_each_other(self):
        self.app.say("q", "jonas", "Dinner on 12 January, 15 EUR each?")
        replies = [m["text"] for m in self.app.room("q").messages if m["kind"] == "agent"]
        self.assertEqual(len(replies), 4)
        self.assertFalse([r for r in replies if "not something" in r])

    def test_online_person_is_warned_when_someone_else_proposes(self):
        self.app.state("w", "jonas", 0)
        self.app.say("w", "lena", "Dinner on 7th January?")
        mine = self.app.state("w", "jonas", 0)["messages"]
        warning = next(m for m in mine if "Client meeting" in m["text"])
        self.assertEqual((warning["kind"], warning["only"]), ("whisper", "jonas"))

    def test_new_date_clears_old_answers(self):
        self.app.say("n", "lena", "Dinner on 12 January?")
        self.app.state("n", "tom", 0)
        self.app.rsvp("n", "tom", "yes")
        self.app.say("n", "lena", "Make it 14 January")
        self.assertNotEqual(self.app.state("n", "tom", 0)["rsvp"].get("tom"), "yes")


if __name__ == "__main__":
    unittest.main()
