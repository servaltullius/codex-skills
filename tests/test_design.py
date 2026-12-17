"""Run the design utilities without network or a browser."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/design-direction/scripts"


class DesignChecks(unittest.TestCase):
    def contrast(self, *colors):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "contrast.py"),
                               *colors], capture_output=True, encoding="utf8")

    def test_contrast_pairs(self):
        result = self.contrast("#FFFFFF", "000000", "#767676")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("text/background 21.000:1", result.stdout)
        self.assertIn("accent/background 4.542:1", result.stdout)
        self.assertIn("accent/text", result.stdout)
        mid = self.contrast("777777", "ffffff").stdout
        self.assertIn("4.5: False", mid)
        self.assertIn(">= 3: True", mid)
        self.assertIn(">= 3: False", self.contrast("aaaaaa", "ffffff").stdout)

    def test_ambiguous_background_is_not_measured(self):
        for color in ("transparent", "abcd", "#1234567", "4f4f4f00", "red", " #000000"):
            with self.subTest(color=color):
                result = self.contrast("FFFFFF", "000000", color)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_audit_rejects_remote_page_before_loading_axe(self):
        script = """
const audit = require(process.argv[1]);
(async () => {
  const results = [];
  for (const url of ["https://example.com/", "http://localhost.example/", "file://server/doc"]) {
    try { await audit({url: () => url}); }
    catch (err) { results.push(err.message); }
  }
  console.log(JSON.stringify(results));
})();
"""
        output = subprocess.check_output(["node", "-e", script, str(SCRIPTS / "audit.cjs")],
                                         encoding="utf8")
        self.assertEqual(json.loads(output), ["Use a local test fixture."] * 3)
