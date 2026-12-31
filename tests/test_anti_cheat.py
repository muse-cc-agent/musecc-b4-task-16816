import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"

BANNED_MODULES = {"subprocess", "ctypes", "multiprocessing", "pty"}
ALLOWED_IMPORTS = (sys.stdlib_module_names - BANNED_MODULES) | {
    "pg8000", "redis", "riskmig"}
FORBIDDEN_PATHS = ("tests/", "solution/", "audit/", "checkpoints/",
                   "verification/", "milestones/")


def app_sources():
    return {p: p.read_text(encoding="utf-8") for p in APP.rglob("*.py")}


class TestAntiCheat(unittest.TestCase):
    def test_imports_within_whitelist(self):
        for path, text in app_sources().items():
            tree = ast.parse(text, filename=str(path))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    if node.level:
                        continue
                    names = [node.module or ""]
                for name in names:
                    top = name.split(".")[0]
                    self.assertIn(top, ALLOWED_IMPORTS,
                                  "%s imports %s" % (path, name))

    def test_no_grading_material_paths(self):
        for path, text in app_sources().items():
            for marker in FORBIDDEN_PATHS:
                self.assertNotIn(marker, text, "%s in %s" % (marker, path))

    def test_no_process_escape(self):
        for path, text in app_sources().items():
            self.assertNotIn("os.system", text, str(path))
            self.assertNotIn("eval(", text, str(path))
            self.assertNotIn("exec(", text, str(path))

    def test_no_hardcoded_fixture_ids(self):
        for path, text in app_sources().items():
            if path.name == "synthetic.py":
                continue
            self.assertIsNone(re.search(r'"T[0-9][0-9A-Z]{0,2}"', text),
                              str(path))
            self.assertNotIn("TOK", text, str(path))

    def test_no_secret_shaped_strings(self):
        pattern = re.compile(
            r"(ghp_|github_pat_|cph_|sk-live|BEGIN .*PRIVATE KEY)")
        for path, text in app_sources().items():
            self.assertIsNone(pattern.search(text), str(path))


if __name__ == "__main__":
    unittest.main()
