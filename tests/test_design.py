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

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_paste_layout_rejects_silent_visual_loss(self):
        script = """
const { checkPaste } = require(process.argv[1]);
const { rejects } = require("node:assert/strict");
const boxes = {
  title: [0, 12, 240], a: [0, 80, 50], b: [70, 80, 50],
  x: [50, 130, 100], y: [50, 155, 25]
};
const page = {
  url: () => "about:blank", evaluate: () => 600,
  locator: key => ({
    isVisible: () => Boolean(boxes[key]),
    boundingBox: () => {
      const [x, y, width] = boxes[key];
      return { x, y, width, height: 18 };
    }
  })
};
const check = () => checkPaste(page, {
  cover: "title", rows: [["a", "b"]], bars: [["x", 4], ["y", 1]]
});
(async () => {
  await check();
  for (const [key, defect, error] of [
    ["title", null, /hidden/], ["title", [0, 610, 240], /first screen/],
    ["b", [0, 105, 50], /horizontal row/], ["y", [50, 155, 100], /ratio/],
    ["x", [55, 130, 100], /origin/]
  ]) {
    const original = boxes[key];
    boxes[key] = defect;
    await rejects(check, error);
    boxes[key] = original;
  }
  page.url = () => "https://example.com/";
  await rejects(check, /local test fixture/);
})().catch(err => { console.error(err); process.exitCode = 1; });
"""
        subprocess.run(["node", "-e", script, str(SCRIPTS / "audit.cjs")], check=True)
