"""Exercise the skill-only restore with synthetic releases and isolated homes."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import extras
import prepare_housecarl
import restore


OLD = {"SKILL.md": b"first\r\nkeep\r\nlast\r\n", "alpha.md": b"first\nkeep\nlast\n"}
NEW = {name: data.replace(b"first", b"new").replace(b"last", b"end") for name, data in OLD.items()}
HOUSE = "kid-authoring"


def put(folder, files):
    for name, data in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def spec(name, data):
    return f"""[[file]]
path = "{name}"
original = "{hashlib.sha256(data).hexdigest()}"
[[file.edit]]
start = 1
remove = 1
text = "new\\n"
[[file.edit]]
start = 3
remove = 1
text = "end\\n"
"""


class PinnedEdits(unittest.TestCase):
    def test_recipes_cover_the_manifest_and_do_not_overlap(self):
        folder = ROOT / "templates/skill-updates"
        data = json.loads((folder.parent / "components.json").read_text(encoding="utf8"))
        pinned = {name for side in data.values() if isinstance(side, dict)
                  for name, item in side.items() if "base_sha256" in item}
        self.assertEqual(pinned, {p.stem for p in folder.glob("*.toml")})
        for key in pinned:
            files = tomllib.loads((folder / (key + ".toml")).read_text(encoding="utf8"))["file"]
            self.assertEqual(len(files), len({f["path"] for f in files}))
            self.assertIn("SKILL.md", {f["path"] for f in files})
            for entry in files:
                self.assertRegex(entry["original"], r"^[0-9a-f]{64}$")
                next_line = 1
                for edit in entry["edit"]:
                    self.assertGreaterEqual(edit["start"], next_line)
                    self.assertGreaterEqual(edit["remove"], 0)
                    self.assertIsInstance(edit["text"], str)
                    next_line = edit["start"] + edit["remove"]


class SkillUpdates(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = root / "user"
        self.skills = self.home / ".agents/skills"
        self.shared = root / "windows/.agents/skills" / HOUSE
        self.bundle = root / "bundle"
        self.templates = root / "checkout/templates"
        self.enterContext(patch.object(restore, "ROOT", self.templates.parent))
        self.enterContext(patch.object(extras, "TEMPLATES", self.templates))
        self.enterContext(patch.object(extras, "HOUSE", (HOUSE, "unchanged")))
        for name in ("design-direction", "interview-me"):
            files = {"SKILL.md": b"own"}
            if name == "design-direction":
                files.update(dict.fromkeys(restore.DESIGN_FILES, b"helper"))
            else:
                files.update(dict.fromkeys(restore.INTERVIEW_FILES, b"helper"))
            put(self.templates.parent / "skills" / name, files)
        known = {"windows": {"unchanged": {"sha256": "unused"}}, "wsl": {}}
        for side, name in (("windows", HOUSE), ("wsl", "refactor")):
            source = self.bundle / side / name
            put(source, OLD)
            put(root / "new", NEW)
            base = extras.fingerprint(source, side=side)
            known[side][name] = {"base_sha256": base, "sha256": extras.fingerprint(root / "new", side=side)}
            put(source.parent, {"sha256.json": json.dumps({name: base}).encode()})
            put(self.templates, {f"skill-updates/{name}.toml": "".join(spec(k, v) for k, v in OLD.items()).encode()})
        put(self.templates, {"components.json": json.dumps(known).encode()})
        put(self.shared, NEW)
        put(self.home, {".codex/config.toml": b"# local", ".codex/AGENTS.md": b"local"})

    def cli(self, mode, *args):
        argv = ["restore.py", mode, "--home", str(self.home), "--skills-only",
                "--windows-home", str(self.shared.parents[2]), *map(str, args)]
        self.output = io.StringIO()
        with patch.object(sys, "argv", argv), redirect_stdout(self.output), redirect_stderr(self.output):
            return restore.main()

    def test_fresh_then_resume_and_check(self):
        self.assertEqual(self.cli("plan", "--bundle", self.bundle), 0)
        self.assertFalse(self.skills.exists())
        self.assertEqual(self.cli("apply", "--bundle", self.bundle), 0, self.output.getvalue())
        self.assertEqual({p.name for p in self.skills.iterdir()},
                         {"design-direction", "interview-me", HOUSE, "refactor"})
        house = self.skills / HOUSE
        self.assertEqual(house.samefile(self.shared), not restore.WINDOWS)
        self.assertFalse(extras.linked(self.skills / "refactor"))
        for name, data in NEW.items():
            self.assertEqual((house / name).read_bytes(), data)
            self.assertEqual((self.skills / "refactor" / name).read_bytes(), data)
            self.assertEqual((self.bundle / "wsl/refactor" / name).read_bytes(), OLD[name])
        # One file already updated, the other still at its previous release.
        put(self.skills / "refactor", {"alpha.md": OLD["alpha.md"]})
        self.assertEqual(self.cli("check"), 1)
        self.assertEqual(self.cli("apply"), 0, self.output.getvalue())
        self.assertEqual(self.cli("check"), 0)
        copies = list((self.home / ".codex-skills/backups").rglob("*.md"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_bytes(), OLD["alpha.md"])
        self.assertEqual((self.home / ".codex/config.toml").read_bytes(), b"# local")
        self.assertEqual((self.home / ".codex/AGENTS.md").read_bytes(), b"local")

    def test_local_edit_blocks_other_writes(self):
        put(self.skills / "refactor", {"alpha.md": b"mine"})
        self.assertEqual(self.cli("apply", "--bundle", self.bundle), 1)
        self.assertIn("refactor", self.output.getvalue())
        self.assertEqual(list(self.skills.rglob("*.*")), [self.skills / "refactor/alpha.md"])
        self.assertEqual((self.skills / "refactor/alpha.md").read_bytes(), b"mine")

    def test_truncated_new_file_is_preserved_until_set_aside(self):
        folder = self.skills / "refactor"
        partial = OLD["SKILL.md"][:3]
        put(folder, {"SKILL.md": partial})
        self.assertEqual(self.cli("apply", "--bundle", self.bundle), 1)
        self.assertEqual((folder / "SKILL.md").read_bytes(), partial)
        saved = self.home / "saved-refactor"
        folder.rename(saved)
        self.assertEqual(self.cli("apply", "--bundle", self.bundle), 0)
        self.assertEqual((folder / "SKILL.md").read_bytes(), NEW["SKILL.md"])
        self.assertEqual((saved / "SKILL.md").read_bytes(), partial)

    def test_modified_patch_rejected_before_any_writes(self):
        spec_file = self.templates / "skill-updates/refactor.toml"
        spec_file.write_bytes(spec_file.read_bytes().replace(b"new", b"wrong"))
        self.assertEqual(self.cli("apply", "--bundle", self.bundle), 1)
        self.assertFalse(self.skills.exists())

    def test_only_pinned_backups_allowed(self):
        folder = self.bundle / "wsl/refactor"
        put(folder, NEW)
        with self.assertRaisesRegex(ValueError, "integrity"):
            self.cli("apply", "--bundle", self.bundle)
        for data in (NEW, {"alpha.md": b"unexpected"}):
            put(folder, data)
            manifest = {"refactor": extras.fingerprint(folder, side="wsl")}
            put(folder.parent, {"sha256.json": json.dumps(manifest).encode()})
            if data == NEW:
                self.assertEqual(self.cli("plan", "--bundle", self.bundle), 0)
                self.assertIn("0 to review", self.output.getvalue())
            else:
                with self.assertRaisesRegex(ValueError, "changed since"):
                    self.cli("apply", "--bundle", self.bundle)
        self.assertFalse(self.skills.exists())

    def test_wsl_does_not_upgrade_windows_source(self):
        put(self.shared, OLD)
        put(self.skills / "refactor", OLD)
        with patch.object(restore, "WINDOWS", False), patch.object(extras, "WINDOWS", False), \
                patch.object(extras, "SIDE", "wsl"):
            self.assertEqual(self.cli("apply"), 1)
            self.assertIn(HOUSE, self.output.getvalue())
        self.assertEqual((self.skills / "refactor/SKILL.md").read_bytes(), OLD["SKILL.md"])
        self.assertEqual((self.shared / "SKILL.md").read_bytes(), OLD["SKILL.md"])

    def test_archive_updates_before_install(self):
        archive = self.bundle / "fixture.zip"
        base = "houseCARL/housecarl/"
        with zipfile.ZipFile(archive, "w") as package:
            package.writestr(base + "server/housecarl-mcp.exe", b"fixture")
            for name, data in OLD.items():
                package.writestr(base + f"skills/{HOUSE}/{name}", data)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        # The synthetic release already has the layout produced by adapt_skills.
        with patch.multiple(prepare_housecarl, TEMPLATES=self.templates, HOUSE=(HOUSE,),
                            ARCHIVE_SHA256=digest, adapt_skills=lambda skills: None):
            prepare_housecarl.install(archive, self.home)
            put(self.skills / HOUSE, OLD)
            prepare_housecarl.install(archive, self.home)
            prepare_housecarl.install(archive, self.home)
            self.assertEqual(len(list((self.home / ".codex-skills/backups").rglob("*.md"))), 2)
        for name, data in NEW.items():
            self.assertEqual((self.skills / HOUSE / name).read_bytes(), data)
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), digest)

    def test_archive_writer_checks_backup_before_replacing(self):
        # Archive preparation uses the writer directly, without the CLI planning step.
        path = self.skills / "refactor/SKILL.md"
        put(path.parent, OLD)
        writer = restore.Restore(SimpleNamespace(
            home=self.home, windows_home=self.home, agents_only=False))
        writer.file(path, NEW["SKILL.md"], update=True)
        writer.saved = self.home.parent / "outside"
        with self.assertRaisesRegex(ValueError, "Backup path"):
            writer.apply()
        self.assertEqual(path.read_bytes(), OLD["SKILL.md"])
        self.assertFalse(writer.saved.exists())

    def test_incompatible_modes(self):
        for arg in ("--current-profile", "--guidance-only", "--agents-only", "--full"):
            with self.subTest(arg=arg), self.assertRaises(SystemExit) as caught:
                self.cli("apply", arg)
            self.assertEqual(caught.exception.code, 2)
        self.assertFalse(self.skills.exists())


if __name__ == "__main__":
    unittest.main()
