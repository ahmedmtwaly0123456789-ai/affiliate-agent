import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts" / "agents"))

import fixer
import shared


class AgentTests(unittest.TestCase):
    def test_protected_files_are_out_of_reach(self):
        for path in (".github/workflows/ci_check.yml", "tests/api.test.mjs", "scripts/agents/fixer.py", "api/../package.json", "vercel.json"):
            self.assertFalse(fixer.allowed(path), path)
        self.assertTrue(fixer.allowed("api/lib/catalog.js"))

    def test_edits_are_all_or_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "api").mkdir()
            (root / "api" / "a.js").write_text("one two", encoding="utf-8")
            good = {"path": "api/a.js", "old": "one", "new": "1"}
            with self.assertRaises(ValueError):
                fixer.apply_edits([good, {"path": "api/a.js", "old": "missing", "new": "x"}], root)
            self.assertEqual((root / "api" / "a.js").read_text(encoding="utf-8"), "one two")
            fixer.apply_edits([good], root)
            self.assertEqual((root / "api" / "a.js").read_text(encoding="utf-8"), "1 two")

    def test_credentials_are_redacted(self):
        out = shared.redact("bot123456789:AAHabcdefghijklmnopqrstuvwxyz012345 ?key=abc123")
        self.assertNotIn("AAHabc", out)
        self.assertNotIn("abc123", out)


if __name__ == "__main__":
    unittest.main()
