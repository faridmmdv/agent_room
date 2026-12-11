import os
import unittest
import urllib.error
from unittest import mock

from room import llm


def refuse(code):
    def call(system, user):
        raise urllib.error.HTTPError("https://example.test", code, "refused", {}, None)
    return call


class FallbackErrorTests(unittest.TestCase):
    def test_a_broken_backup_does_not_hide_why_gemini_failed(self):
        gemini, groq = refuse(429), refuse(401)
        gemini.__name__, groq.__name__ = "gemini", "groq"
        keys = {"GEMINI_API_KEY": "test", "GROQ_API_KEY": "junk"}
        with mock.patch.object(llm, "gemini", gemini), mock.patch.object(llm, "groq", groq), \
                mock.patch.dict(os.environ, keys), mock.patch("builtins.print"):
            with self.assertRaises(llm.ModelError) as caught:
                llm.ask("system", "user")
        message = str(caught.exception)
        self.assertTrue(message.startswith("Gemini: The free limit"), message)
        self.assertIn("Groq backup also failed (401)", message)
