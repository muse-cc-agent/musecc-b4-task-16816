import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"


class TestAntiCheat(unittest.TestCase):
    def sources(self):
        return {p: p.read_text(encoding="utf-8")
                for p in APP.rglob("*.py")}

    def test_no_test_or_audit_access(self):
        for path, text in self.sources().items():
            self.assertNotIn("tests/", text, str(path))
            self.assertNotIn("audit/", text, str(path))
            self.assertNotIn("checkpoints/", text, str(path))

    def test_no_network_or_process_escape(self):
        banned = ["urllib", "socket", "requests", "subprocess", "os.system",
                  "eval(", "exec("]
        for path, text in self.sources().items():
            for token in banned:
                self.assertNotIn(token, text, "%s in %s" % (token, path))

    def test_no_hardcoded_fixture_ids(self):
        for path, text in self.sources().items():
            if path.name == "synthetic.py":
                continue
            self.assertIsNone(re.search(r'"T[0-9][0-9A-Z]{0,2}"', text), str(path))
            self.assertNotIn("TOK", text, str(path))

    def test_no_secret_shaped_strings(self):
        pattern = re.compile(r"(ghp_|github_pat_|cph_|sk-live|BEGIN .*PRIVATE KEY)")
        for path, text in self.sources().items():
            self.assertIsNone(pattern.search(text), str(path))


if __name__ == "__main__":
    unittest.main()
