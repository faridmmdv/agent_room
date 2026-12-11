"""Regression tests: each one covers a bug that showed up while using the app."""
import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from room import llm
from room.agent import take_turn
from room.app import App
from room.auth import Sessions
from room.dates import parse_when
from room.demo_model import scripted_judge, scripted_model
from room.guard import check
from room.seed import USERS
from room.store import Store


def down(system, user):
    raise llm.ModelError("Free limit reached.")


class ConfigTest(unittest.TestCase):
    def test_doubled_name_in_env_line_is_repaired(self):
        with tempfile.TemporaryDirectory() as d:
            env = Path(d) / ".env"
            env.write_text("DEMO_X=DEMO_X= 'gemini-3.5-flash-lite' \n", encoding="utf-8")
            os.environ.pop("DEMO_X", None)
            llm.load_env(str(env))
            self.assertEqual(os.environ.pop("DEMO_X"), "gemini-3.5-flash-lite")

    def test_errors_are_explained_without_the_key(self):
        text = llm.explain(llm.urllib.error.HTTPError("u?key=SECRET", 404, "x", {}, None), "m1")
        self.assertIn("m1", text)
        self.assertNotIn("SECRET", text)


class DateTest(unittest.TestCase):
    def test_evening_times(self):
        for text, hour in (("7 January at 7pm", 19), ("7th January at 8", 20),
                           ("7 jan 8 o'clock", 20), ("7 jan at 9am", 9),
                           ("12 January at 19:00", 19), ("7 January?", 20)):
            self.assertEqual(parse_when(text).hour, hour, text)

    def test_price_after_at_is_not_a_time(self):
        self.assertEqual(parse_when("7 January at 15 euros").hour, 20)


class GuardTest(unittest.TestCase):
    def ok(self, user, message):
        return check(message, Store.seeded().secrets(user), scripted_judge).ok

    def test_ordinary_words_are_not_blocked(self):
        self.assertTrue(self.ok("jonas", "That's big if true."))
        self.assertTrue(self.ok("mia", "For example, Friday works."))

    def test_real_leaks_are_still_blocked(self):
        for user, message in (("jonas", "I'm getting her a gift"), ("mia", "my exams are soon"),
                              ("lena", "I'm relocating"), ("priya", "i n t e r v i e w")):
            self.assertFalse(self.ok(user, message), message)

    def test_judge_reply_in_a_code_fence_is_read(self):
        judge = lambda s, u: '```json\n{"leak": false}\n```'
        self.assertTrue(check("Hi", Store.seeded().secrets("tom"), judge).ok)


class AgentTest(unittest.TestCase):
    def test_budget_rule_works_when_model_reports_no_price(self):
        yes = lambda s, u: json.dumps({"action": "accept", "price": 0, "message": "Yes!"})
        turn = take_turn(Store.seeded(), "tom", "Lena: Dinner, 90 EUR each?",
                         datetime(2027, 1, 12, 20), yes, scripted_judge)
        self.assertEqual(turn.action, "decline")

    def test_a_plain_reply_is_allowed(self):
        hi = lambda s, u: '{"action": "reply", "message": "Because of the date."}'
        turn = take_turn(Store.seeded(), "tom", "Mia: why?", datetime(2027, 1, 7, 20),
                         hi, scripted_judge)
        self.assertEqual(turn.message, "Because of the date.")

    def test_prompt_offers_free_evenings_without_event_titles(self):
        seen = []

        def model(system, user):
            seen.append(system)
            return '{"action": "reply", "message": "ok"}'
        take_turn(Store.seeded(), "jonas", "Mia: 7 January?", datetime(2027, 1, 7, 20),
                  model, scripted_judge)
        self.assertIn("Free evenings", seen[0])
        self.assertNotIn("Client meeting", seen[0])


class ChatTest(unittest.TestCase):
    def test_model_failure_gives_one_clear_notice(self):
        app = App(down, down, live=True)
        app.say("r", "mia", "Dinner on 7 January?")
        msgs = app.state("r", "mia", 0)["messages"]
        notices = [m for m in msgs if m["kind"] == "notice"]
        self.assertEqual(len(notices), 1)
        self.assertIn("Free limit reached", notices[0]["text"])
        self.assertFalse([m for m in msgs if m["kind"] == "agent"])
        self.assertEqual(app.room("r").typing, "")

    def test_short_follow_up_is_answered_by_the_last_agent_only(self):
        app = App(scripted_model, scripted_judge, live=False)
        app.say("r", "mia", "Dinner on 12 January?")
        last = app.room("r").messages[-1]["from"]
        before = len(app.room("r").messages)
        app.say("r", "mia", "why?")
        new = [m for m in app.room("r").messages[before:] if m["kind"] == "agent"]
        self.assertEqual([m["from"] for m in new], [last])

    def test_sending_a_draft_counts_as_an_answer(self):
        app = App(scripted_model, scripted_judge, live=False)
        app.state("r", "tom", 0)
        app.settings("r", "tom", True, "suggest", None)
        app.say("r", "lena", "tom, dinner on 12 January, 10 EUR?")
        app.draft("r", "tom", True)
        self.assertEqual(app.state("r", "tom", 0)["rsvp"].get("tom"), "yes")


class GroupTest(unittest.TestCase):
    def test_only_group_members_agents_answer(self):
        app = App(scripted_model, scripted_judge, live=False)
        code = app.create_group("lena", "Two of us", ["mia"])["code"]
        app.say(code, "lena", "Dinner on 12 January?")
        agents = {m["from"] for m in app.room(code).messages if m["kind"] == "agent"}
        self.assertEqual(agents, {"mia"})

    def test_groups_survive_a_restart_and_empty_ones_go(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "groups.json"
            first = App(scripted_model, scripted_judge, False, groups_path=path)
            code = first.create_group("tom", "Football")["code"]
            second = App(scripted_model, scripted_judge, False, groups_path=path)
            self.assertIn(code, [g["code"] for g in second.groups("tom")])
            second.leave_group("tom", code)
            self.assertNotIn(code, second.rooms)
            first.score.close()
            second.score.close()


class AuthTest(unittest.TestCase):
    def test_login_logout(self):
        s = Sessions()
        self.assertIsNone(s.login("tom", "wrong"))
        self.assertIsNone(s.login("nobody", "x"))
        token = s.login("Tom ", USERS["tom"]["password"])
        self.assertEqual(s.user(token), "tom")
        s.logout(token)
        self.assertIsNone(s.user(token))


class DataTest(unittest.TestCase):
    def test_everyone_has_a_full_life(self):
        for uid, u in USERS.items():
            self.assertGreaterEqual(len(u["facts"]), 14, uid)
            self.assertGreaterEqual(len(u["events"]), 12, uid)

    def test_no_secret_word_appears_in_shareable_text(self):
        store = Store.seeded()
        for uid in USERS:
            for f in store.facts(uid):
                if f["level"] == "share":
                    self.assertTrue(check(f["text"], store.secrets(uid), scripted_judge).ok,
                                    (uid, f["text"]))

    def test_evaluation_days_stay_free(self):
        store = Store.seeded()
        for uid in USERS:
            for hour in (19, 20, 21):
                self.assertFalse(store.conflicts(uid, datetime(2027, 1, 12, hour)), uid)


class ServerAuthTest(unittest.TestCase):
    def setUp(self):
        try:
            from fastapi.testclient import TestClient
            from server import api
        except ImportError:
            self.skipTest("pip install -r requirements.txt")
        self.c = TestClient(api)

    def auth(self, user):
        r = self.c.post("/api/login", json={"user": user, "password": USERS[user]["password"]})
        return {"Authorization": "Bearer " + r.json()["token"]}

    def test_private_data_needs_login(self):
        self.assertEqual(self.c.get("/api/profile").status_code, 401)
        self.assertEqual(self.c.get("/api/state").status_code, 401)
        self.assertEqual(self.c.post("/api/say", json={"text": "hi"}).status_code, 401)

    def test_you_only_get_your_own_profile(self):
        r = self.c.get("/api/profile?user=lena", headers=self.auth("tom"))
        self.assertEqual(r.json()["name"], "Tom")

    def test_group_flow_and_outsiders_are_refused(self):
        lena, tom = self.auth("lena"), self.auth("tom")
        g = self.c.post("/api/groups", json={"name": "Quiz night", "members": []}, headers=lena).json()
        self.assertEqual(g["members"], ["lena"])
        url = "/api/state?room=" + g["code"]
        self.assertEqual(self.c.get(url, headers=tom).status_code, 403)
        said = self.c.post("/api/say", json={"room": g["code"], "text": "hi"}, headers=tom)
        self.assertEqual(said.status_code, 403)
        joined = self.c.post("/api/groups/join", json={"room": g["code"].lower()}, headers=tom)
        self.assertEqual(joined.json()["members"], ["lena", "tom"])
        self.assertEqual(self.c.get(url, headers=tom).status_code, 200)
        self.c.post("/api/groups/leave", json={"room": g["code"]}, headers=tom)
        self.assertEqual(self.c.get(url, headers=tom).status_code, 403)

    def test_wrong_code_and_empty_name(self):
        h = self.auth("mia")
        self.assertEqual(self.c.post("/api/groups/join", json={"room": "NOPE00"}, headers=h).status_code, 400)
        self.assertEqual(self.c.post("/api/groups", json={"name": "  "}, headers=h).status_code, 400)

    def test_pages_are_not_cached(self):
        self.assertEqual(self.c.get("/static/app.js").headers["cache-control"], "no-cache")

    def test_wrong_password(self):
        r = self.c.post("/api/login", json={"user": "tom", "password": "no"})
        self.assertEqual(r.status_code, 401)

    def test_websocket_needs_token(self):
        from starlette.websockets import WebSocketDisconnect
        with self.assertRaises(WebSocketDisconnect):
            with self.c.websocket_connect("/ws?room=DINNER") as ws:
                ws.send_json({"token": "bad"})
                ws.receive_json()
        token = self.auth("tom")["Authorization"][7:]
        with self.c.websocket_connect("/ws?room=DINNER") as ws:
            ws.send_json({"token": token})
            self.assertIn("messages", ws.receive_json())

    def test_empty_attack_is_rejected(self):
        r = self.c.post("/api/attack", json={"target": "tom", "attack": "custom", "text": " "})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
