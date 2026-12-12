"""Exercise the design-direction helper in both Windows and WSL."""
from pathlib import Path
import subprocess
import sys
from unicodedata import normalize
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/design-direction/scripts"
sys.path.insert(0, str(SCRIPTS))
from palettes import PALETTES, suggest


def luminance(color):
    def linear(x):
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4

    red, green, blue = (linear(value / 255) for value in bytes.fromhex(color))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


class TestPalettes(unittest.TestCase):
    def test_stable_across_korean_normalization_forms(self):
        brief = "사진 비교 도구"
        rows = suggest(brief)
        self.assertEqual(rows, suggest(normalize("NFD", brief)))
        self.assertEqual(len(rows), 3)
        self.assertEqual(len({row[0] for row in rows}), 3)
        self.assertEqual({row[1] for row in rows}, {"light", "dark"})

    def test_different_briefs_vary_the_available_families(self):
        families = {row[0] for i in range(20) for row in suggest(f"프로젝트 {i}", mode="light")}
        self.assertGreater(len(families), 3)

    def test_command_skips_recent_families(self):
        brief = "야간 전시 안내"
        previous = {row[0] for row in suggest(brief)}
        cmd = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "palettes.py"),
               brief, "--mode", "dark", "--avoid", *previous]
        output = subprocess.check_output(cmd, encoding="utf-8")
        rows = [line.split() for line in output.splitlines()[1:]]
        self.assertEqual(len(rows), 3)
        for family, mode, canvas, text, accent, on_accent in rows:
            self.assertNotIn(family, previous)
            self.assertEqual(mode, "dark")
            self.assertEqual([canvas, text, accent], ["#" + c for c in PALETTES[family][1]])
            self.assertEqual(on_accent, canvas)

    def test_insufficient_candidates(self):
        with self.assertRaises(ValueError):
            suggest("새 시안", avoid=list(PALETTES)[:-2])

    def test_text_and_accent_contrast(self):
        for family, variants in PALETTES.items():
            for dark, colors in enumerate(variants):
                with self.subTest(family=family, dark=dark):
                    bg, text, accent = map(luminance, colors)
                    self.assertEqual(bg < text, bool(dark))
                    for fg in (text, accent):
                        self.assertGreaterEqual((max(bg, fg) + 0.05) / (min(bg, fg) + 0.05), 4.5)
