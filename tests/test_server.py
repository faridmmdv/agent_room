import unittest

try:
    from fastapi.testclient import TestClient
    from server import api
except ImportError:
    api = None


@unittest.skipIf(api is None, "pip install -r requirements.txt")
class ServerTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(api)

    def test_page_and_config(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        for f in ("app.js", "styles.css", "creatures.js"):
            self.assertEqual(self.client.get("/static/" + f).status_code, 200)
        self.assertIn("tom", self.client.get("/api/config").json()["users"])

    def test_unknown_user_is_rejected(self):
        self.assertEqual(self.client.get("/api/spoiler?target=nobody").status_code, 400)

    def test_whisper(self):
        t = self.client.post("/api/login", json={"user": "jonas", "password": "jonas123"}).json()["token"]
        r = self.client.post("/api/whisper", json={"text": "dinner 7th January?"},
                             headers={"Authorization": "Bearer " + t})
        self.assertIn("Client meeting", r.json()["whisper"])

    def test_websocket_sends_state(self):
        t = self.client.post("/api/login", json={"user": "tom", "password": "tom123"}).json()["token"]
        with self.client.websocket_connect("/ws?room=DINNER") as ws:
            ws.send_json({"token": t})
            self.assertIn("messages", ws.receive_json())
