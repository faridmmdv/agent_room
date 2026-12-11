"""Simple test logins. The passwords sit in seed.py on purpose, the people are made up."""
import hmac
import secrets
import threading
from collections import OrderedDict

from .seed import USERS


class Sessions:
    def __init__(self, limit=500):
        self.tokens, self.limit, self.lock = OrderedDict(), limit, threading.Lock()

    def login(self, name, password):
        uid = name.strip().lower()
        user = USERS.get(uid)
        if not user or not hmac.compare_digest(password.encode(), user["password"].encode()):
            return None
        token = secrets.token_urlsafe(24)
        with self.lock:
            self.tokens[token] = uid
            while len(self.tokens) > self.limit:
                self.tokens.popitem(last=False)
        return token

    def user(self, token):
        with self.lock:
            return self.tokens.get(token)

    def logout(self, token):
        with self.lock:
            self.tokens.pop(token, None)
