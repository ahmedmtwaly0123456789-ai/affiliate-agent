import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import intent_hunter as ih

ITEMS = [{"id": "fit-1", "name_en": "Home Fitness Program", "tags": ["fitness", "workout"], "active": True,
          "pro_en": "Simple daily plan", "con_en": "English only"}]


def post(pid, title, text="", age=3600):
    return {"id": pid, "source": "hackernews", "url": "https://x.example/" + pid, "title": title, "text": text, "created": time.time() - age}


class IntentTests(unittest.TestCase):
    def test_only_fresh_unseen_requests_are_candidates(self):
        posts = [post("a", "Looking for a good home fitness program?"), post("b", "Our new release is out"),
                 post("c", "Any good workout plan? recommend one", age=30 * 86400), post("d", "recommend a fitness plan?")]
        ids = [c["id"] for c in ih.candidates(posts, {"d"})]
        self.assertEqual(ids, ["a"])

    def test_links_and_disclosure_come_from_code(self):
        cand = [post("a", "Looking for a home fitness workout plan?")]
        verdict = [{"id": "a", "intent": True, "product_id": "fit-1", "confidence": 0.9,
                    "reply": "Try this https://evil.example/x for results", "answer": ""}]
        lead = ih.build_leads(cand, verdict, ITEMS, "https://site.example")[0]
        self.assertNotIn("evil.example", lead["reply"])
        self.assertIn("https://site.example/api/r?id=fit-1&ch=intent", lead["reply"])
        self.assertIn("Disclosure", lead["reply"])

    def test_unmatched_or_unconfident_verdicts_are_dropped(self):
        cand = [post("a", "Looking for a fitness plan?")]
        for v in ({"id": "a", "intent": False, "product_id": "fit-1", "confidence": 0.9},
                  {"id": "a", "intent": True, "product_id": "nope", "confidence": 0.9},
                  {"id": "a", "intent": True, "product_id": "fit-1", "confidence": 0.2}):
            self.assertEqual(ih.build_leads(cand, [v], ITEMS, "https://s.example"), [])

    def test_keyword_fallback_needs_real_overlap(self):
        self.assertIsNone(ih.heuristic_match(post("a", "Looking for a pizza recipe?"), ITEMS))
        self.assertEqual(ih.heuristic_match(post("b", "Need a home fitness workout plan?"), ITEMS)["product_id"], "fit-1")

    def test_parse_classification_handles_fences(self):
        self.assertEqual(ih.parse_classification('```json\n[{"id":"a"}]\n```'), [{"id": "a"}])
        self.assertEqual(ih.parse_classification("nonsense"), [])

    def test_queries_rotate(self):
        self.assertTrue(ih.build_queries(ITEMS, 1))
        self.assertEqual(ih.build_queries([], 1), [])


if __name__ == "__main__":
    unittest.main()
