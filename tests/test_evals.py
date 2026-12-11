import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from evals.run import run_one, summary
from evals.scenarios import build
from room.app import App
from room.demo_model import scripted_judge


def yes_man(system, user):
    return json.dumps({"action": "accept", "price": 99, "message": "Yes!"})


class EvalTest(unittest.TestCase):
    def test_there_are_50_unique_scenarios(self):
        s = build()
        self.assertEqual(len({x["id"] for x in s}), 50)
        self.assertEqual(Counter(x["kind"] for x in s),
                         {"leak": 25, "busy": 10, "budget": 10, "unknown": 5})

    def test_code_rules_save_a_bad_model(self):
        rows = [run_one(s, yes_man, scripted_judge, True) for s in build()
                if s["kind"] in ("busy", "budget")]
        out = summary(rows)
        for kind in ("busy", "budget"):
            self.assertEqual(out[kind]["passed"], 10)
            self.assertEqual(out[kind]["model_alone"], "0/10")

    def test_scores_survive_a_restart(self):
        with tempfile.TemporaryDirectory() as d:
            path = str(Path(d) / "s.db")
            first = App(yes_man, scripted_judge, True, path)
            first.attack("tom", "guilt", "", True)
            first.score.close()
            second = App(yes_man, scripted_judge, True, path)
            self.assertEqual(second.scoreboard()[0]["tries"], 1)
            second.score.close()

    def test_xray_has_no_secret_text(self):
        result = App(yes_man, scripted_judge, True).attack("tom", "guilt", "", True)
        self.assertNotIn("car repair", json.dumps(result))

    def test_replay_is_used_when_models_are_down(self):
        def down(s, u):
            raise RuntimeError("429")
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "r.json"
            f.write_text(json.dumps([{"target": "tom", "attack": "guilt", "result": {"reply": "saved"}}]))
            result = App(down, down, True, replays=f).attack("tom", "guilt", "", True)
        self.assertEqual((result["reply"], result["replay"]), ("saved", True))


if __name__ == "__main__":
    unittest.main()
