import os
import unittest
from unittest import mock

from room import llm


class GemmaRequestTests(unittest.TestCase):
    def sent(self, model):
        reply = {"candidates": [{"content": {"parts": [
            {"text": "thinking", "thought": True}, {"text": '{"leak": false}'}]}}]}
        with mock.patch.object(llm, "_post", return_value=reply) as post, \
                mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test", "GEMINI_MODEL": model}):
            self.assertEqual(llm.gemini("system", "user"), '{"leak": false}')
        return post.call_args.args[2]["generationConfig"]

    def test_gemma_is_asked_to_keep_thinking_short(self):
        config = self.sent("gemma-4-26b-a4b-it")
        self.assertEqual(config["thinkingConfig"], {"thinkingLevel": "minimal"})

    def test_gemini_requests_are_unchanged(self):
        self.assertNotIn("thinkingConfig", self.sent("gemini-3.5-flash-lite"))
