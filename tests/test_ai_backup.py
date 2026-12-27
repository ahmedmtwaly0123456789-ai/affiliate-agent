import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import common


class Response:
    def __init__(self, payload):
        self.payload = payload

    def read(self):
        return json.dumps(self.payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class BackupTests(unittest.TestCase):
    def test_zai_answers_when_gemini_fails(self):
        seen = {}

        def fake(req, timeout=0):
            seen["url"], seen["auth"] = req.full_url, req.headers.get("Authorization")
            if "googleapis" in req.full_url:
                raise OSError("quota")
            return Response({"choices": [{"message": {"content": " backup answer "}}]})

        env = {"GEMINI_API_KEY": "g", "ZAI_API_KEY": "z"}
        with mock.patch.dict(common.os.environ, env), mock.patch.object(common.urllib.request, "urlopen", side_effect=fake):
            self.assertEqual(common.generate_with_gemini("hi"), "backup answer")
        self.assertEqual(seen["url"], common.ZAI_URL)
        self.assertEqual(seen["auth"], "Bearer z")

    def test_gemini_wins_when_it_answers(self):
        good = Response({"candidates": [{"content": {"parts": [{"text": "from gemini"}]}}]})
        with mock.patch.dict(common.os.environ, {"GEMINI_API_KEY": "g", "ZAI_API_KEY": "z"}), \
             mock.patch.object(common.urllib.request, "urlopen", return_value=good) as call:
            self.assertEqual(common.generate_with_gemini("hi"), "from gemini")
        self.assertEqual(call.call_count, 1)

    def test_no_keys_returns_none(self):
        with mock.patch.dict(common.os.environ, {"GEMINI_API_KEY": "", "GEMINI_API_KEY_FALLBACK": "", "ZAI_API_KEY": ""}):
            self.assertIsNone(common.generate_with_gemini("hi"))


if __name__ == "__main__":
    unittest.main()
