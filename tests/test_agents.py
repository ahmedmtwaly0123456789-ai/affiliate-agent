import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts" / "agents"))

import fixer
import publish
import shared


class AgentTests(unittest.TestCase):
    def test_protected_files_are_out_of_reach(self):
        for path in (".github/workflows/ci_check.yml", "tests/api.test.mjs", "scripts/agents/fixer.py", "api/../package.json", "vercel.json"):
            self.assertFalse(fixer.allowed(path), path)
        self.assertTrue(fixer.allowed("lib/catalog.js"))
        for path in ("lib/crm-b2b.js", "scripts/safety_controls.py", "api/[...path].js"):
            self.assertFalse(fixer.allowed(path), path)

    def test_edits_are_all_or_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "lib").mkdir()
            (root / "lib" / "a.js").write_text("one two", encoding="utf-8")
            good = {"path": "lib/a.js", "old": "one", "new": "1"}
            with self.assertRaises(ValueError):
                fixer.apply_edits([good, {"path": "lib/a.js", "old": "missing", "new": "x"}], root)
            self.assertEqual((root / "lib" / "a.js").read_text(encoding="utf-8"), "one two")
            fixer.apply_edits([good], root)
            self.assertEqual((root / "lib" / "a.js").read_text(encoding="utf-8"), "1 two")

    def test_sensitive_changes_are_refused(self):
        for old, new in (("a = 1", "a = process.env.X"), ("if (!token) return", "if (false) return"), ("a", "fetch('x')"), ("a", "'https://evil.example/x'")):
            with self.assertRaises(ValueError, msg=new):
                fixer.check_change(old, new, "a = 1")
        fixer.check_change("a = 1", "a = 2", "a = 1")

    def test_merge_needs_tests_and_review(self):
        good = {"changed": ["lib/a.js"]}
        self.assertTrue(publish.should_merge(good, {"approve": True}, "success"))
        self.assertFalse(publish.should_merge(good, {"approve": True}, "failure"))
        self.assertFalse(publish.should_merge(good, {}, "success"))
        self.assertFalse(publish.should_merge({"changed": []}, {"approve": True}, "success"))

    def test_credentials_are_redacted(self):
        out = shared.redact("bot123456789:AAHabcdefghijklmnopqrstuvwxyz012345 ?key=abc123")
        self.assertNotIn("AAHabc", out)
        self.assertNotIn("abc123", out)


if __name__ == "__main__":
    unittest.main()
