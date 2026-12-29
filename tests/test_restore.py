"""End-to-end exercises in temporary homes. No game, MCP traffic, npm installs or account required."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import extras
import prepare_housecarl
from profiles import WINDOWS, build, house_server, merge, template


class TestFiles(unittest.TestCase):
    def test_discovery_descriptions(self):
        descriptions = json.loads((ROOT / "templates/housecarl/descriptions.json").read_text(encoding="utf-8"))
        for name in ("design-direction", "skyrim-devbench", "interview-me", "jungbung-voice"):
            header = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
            value = header.split("description: >-\n", 1)[1].partition("\nmetadata:")[0]
            descriptions[name] = " ".join(value.split())
        self.assertEqual(len(descriptions), 11)
        for name, value in descriptions.items():
            self.assertTrue(0 < len(value) <= 200, name)
            self.assertNotIn("\n", value)

    def test_current_profile(self):
        args = SimpleNamespace(current_profile=True, model=None, full=True, match_access=False)
        for side in ("windows", "wsl"):
            with self.subTest(side=side), patch("profiles.servers", return_value={}):
                profile = build(side, args, Path("home"), None, lambda _: None, lambda _: False)
                reports = []
                initial = "# keep\n[features]\nother = true\n"
                text = merge(initial, profile, reports.append)
                self.assertEqual(merge(text, profile, reports.append), text)
                self.assertEqual(reports, [])
                parsed = tomllib.loads(text)
                self.assertEqual(parsed["model"], "gpt-6.3-astra")
                self.assertEqual(parsed["agents"]["default_subagent_model"], "gpt-6.3-astra")
                self.assertEqual(parsed["model_reasoning_effort"], "xhigh")
                self.assertEqual(parsed["sandbox_mode"], "danger-full-access")
                self.assertEqual(parsed["approval_policy"], "on-request")
                self.assertEqual(parsed["approvals_reviewer"], "auto_review")
                self.assertEqual(parsed["project_doc_max_bytes"], 32768)
                self.assertEqual(parsed["agents"]["default_subagent_reasoning_effort"], "high")
                self.assertEqual(parsed["agents"]["max_concurrent_threads_per_session"], 6)
                self.assertEqual(parsed["tool_output_token_limit"], 16000)
                self.assertTrue(parsed["features"]["other"])
                self.assertIs(parsed["features"]["omit_skill_descriptions"], False)
                self.assertIs(parsed["features"]["memories"], True)
                self.assertEqual(parsed["memories"], {"generate_memories": True, "use_memories": True,
                                                      "disable_on_external_context": True})
                entries = parsed["skills"]["config"]
                disabled = {e["name"] if "name" in e else Path(e["path"]).parent.name
                            for e in entries if e["enabled"] is False}
                expected = ({"codex-team", "cua-driver", "karpathy-guidelines", "paseo-advisor",
                             "paseo-committee", "paseo-plugin", "paseo", "paseo-handoff", "paseo-help"}
                            if side == "windows" else set(extras.LINUX) - {"refactor"})
                self.assertEqual(disabled, expected | {"work"})
                self.assertEqual(len(entries), len(disabled))

    def test_named_skill_conflict(self):
        original = '[[skills.config]]\nname = "work"\nenabled = true\n'
        target = {"skills": {"config": [{"name": "work", "enabled": False},
                                         {"name": "codex-team", "enabled": False}]}}
        reports = []
        result = merge(original, target, reports.append)
        self.assertEqual(reports, ["Local skill enabled: work"])
        self.assertEqual(tomllib.loads(result)["skills"]["config"],
                         [{"name": "work", "enabled": True}, {"name": "codex-team", "enabled": False}])

    def test_refactor_backup_checks_both_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill = root / "refactor"
            skill.mkdir()
            entry = skill / "SKILL.md"
            entry.write_bytes(b"original")
            (skill / "alpha.md").write_bytes(b"another")
            digest = extras.fingerprint(skill, side="wsl")
            self.assertNotEqual(digest, extras.fingerprint(skill, side="windows"))
            manifest = root / "sha256.json"
            manifest.write_text(json.dumps({"refactor": digest}))
            (root / "components.json").write_text(json.dumps({"wsl": {"refactor": {"sha256": digest}}}))

            def verify():
                return dict(extras.verified_sources(root, root, side="wsl", keys=["refactor"]))

            with patch.object(extras, "TEMPLATES", root):
                self.assertEqual(verify(), {"refactor": skill})
                entry.write_bytes(b"other")
                with self.assertRaisesRegex(ValueError, "integrity"):
                    verify()
                manifest.write_text(json.dumps({"refactor": extras.fingerprint(skill, side="wsl")}))
                with self.assertRaisesRegex(ValueError, "changed since"):
                    verify()

    def test_skills(self):
        for skill in (ROOT / "skills").iterdir():
            if not skill.is_dir():
                continue
            text = (skill / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\nname: " + skill.name + "\ndescription:"))
            for f in skill.rglob("*.md"):
                for ref in re.findall(r"\]\(([^ )#]+)(?:#[^ )]+)?\)", f.read_text(encoding="utf-8")):
                    if "://" not in ref:
                        self.assertTrue((f.parent / ref).is_file(), (f, ref))

    def test_merging(self):
        before = '# original\nmodel = "other"\n[features] # note\nunknown = 11\n[projects."elsewhere"]\nx = 2\n'
        notes = []
        source = template("windows")
        result = merge(before, source, notes.append)
        parsed = tomllib.loads(result)
        self.assertEqual(parsed["model"], "other")
        self.assertEqual(parsed["features"]["unknown"], 11)
        self.assertTrue(parsed["features"]["memories"])
        self.assertIn("# note", result)
        self.assertEqual(merge(result, source, notes.append), result)
        self.assertIn("Local override: model", notes)

    def test_existing_transport(self):
        before = '[mcp_servers.sample]\nurl = "http://localhost/"\n'
        reports = []
        self.assertEqual(merge(before, {"mcp_servers": {"sample": {"command": "foo"}}},
                               reports.append), before)
        self.assertTrue(reports)

    def test_component_inventory(self):
        data = json.loads((ROOT / "templates/components.json").read_text(encoding="utf8"))
        self.assertEqual(set(data[extras.SIDE]), set(extras.targets(Path.home())))
        self.assertEqual(extras.fingerprint(ROOT / "templates/housecarl/housecarl", side="windows"),
                         data["windows"]["housecarl"]["sha256"])
        for side in data.values():
            for item in side.values():
                self.assertRegex(item["sha256"], "^[0-9a-f]{64}$")


class HouseCarl(unittest.TestCase):
    def test_versioned_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            root = home / "AppData/Local/houseCARL"
            side = root / "server-2.2.3"
            side.mkdir(parents=True)
            self.assertEqual(house_server(home), root / "server")
            (side / "housecarl-mcp.exe").touch()
            self.assertEqual(house_server(home), side)

    def test_changed_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "changed.zip"
            archive.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "digest"):
                prepare_housecarl.install(archive, Path(tmp) / "home")
            self.assertFalse((Path(tmp) / "home").exists())

    def test_housecarl_install(self):
        import hashlib

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "한글 사용자"
            archive = Path(tmp) / "test.zip"
            base = "houseCARL/housecarl/"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr(base + "server/housecarl-mcp.exe", b"new")
                for name in extras.HOUSE:
                    if name != "housecarl":
                        z.writestr(base + f"skills/{name}/SKILL.md",
                                   f"---\nname: {name}\ndescription: >-\n  old\n  wording\n"
                                   "compatibility: >-\n  note\n---\nbody\n")
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            templates = Path(tmp) / "templates"
            shutil.copytree(ROOT / "templates/housecarl", templates / "housecarl")
            with zipfile.ZipFile(archive) as z:
                z.extractall(Path(tmp) / "reference")
            reference = Path(tmp) / "reference" / base / "skills"
            prepare_housecarl.adapt_skills(reference)
            known = {n: {"sha256": extras.fingerprint(reference / n, side="windows")} for n in extras.HOUSE}
            (templates / "components.json").write_text(json.dumps({"windows": known}), encoding="utf-8")
            with patch.object(prepare_housecarl, "ARCHIVE_SHA256", digest), \
                    patch.object(prepare_housecarl, "TEMPLATES", templates):
                skills = home / ".agents/skills"
                server = house_server(home)
                server.mkdir(parents=True)
                exe = server / "housecarl-mcp.exe"
                exe.write_bytes(b"old")
                with self.assertRaisesRegex(ValueError, "Existing server"):
                    prepare_housecarl.install(archive, home)
                self.assertEqual(exe.read_bytes(), b"old")
                self.assertFalse(skills.exists())
                exe.unlink()
                server.rmdir()
                for _ in range(2):
                    prepare_housecarl.install(archive, home)
                self.assertEqual(exe.read_bytes(), b"new")
                self.assertEqual({p.name for p in skills.iterdir()}, set(extras.HOUSE))
                self.assertTrue((skills / "texture-reference/SKILL.md").is_file())
                descriptions = json.loads((templates / "housecarl/descriptions.json").read_text(encoding="utf-8"))
                self.assertEqual(set(descriptions), set(extras.HOUSE) - {"housecarl", "kid-authoring"})
                for name, description in descriptions.items():
                    content = (skills / name / "SKILL.md").read_text(encoding="utf-8")
                    self.assertIn(f"\ndescription: >-\n  {description}\nmetadata:", content)
                    self.assertTrue(content.endswith("\n---\nbody\n"))
                self.assertIn(b"metadata:\n  compatibility: >-\n    note",
                              (skills / "texture-reference/SKILL.md").read_bytes())
                self.assertIn(b"body", (skills / "kid-authoring/guide.md").read_bytes())
                self.assertEqual((skills / "kid-authoring/SKILL.md").read_bytes(),
                                 (templates / "housecarl/kid-authoring/SKILL.md").read_bytes())
                changed = skills / "texture-reference/SKILL.md"
                changed.write_bytes(b"local")
                with self.assertRaisesRegex(ValueError, "Existing skill"):
                    prepare_housecarl.install(archive, home)
                self.assertEqual(changed.read_bytes(), b"local")


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="codex skills ")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.home = self.base / "한글 사용자"
        self.args = ["--home", str(self.home)]
        if not WINDOWS:
            wh = self.base / "Windows Home"
            (wh / ".codex").mkdir(parents=True)
            (wh / ".codex/AGENTS.md").write_bytes(b"guidance")
            self.args += ["--windows-home", str(wh)]

    def run_cli(self, *args, expected=0):
        result = subprocess.run([sys.executable, "-X", "utf8", "-B",
                                 str(ROOT / "scripts/restore.py"), *args, *self.args],
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout

    def test_install_twice(self):
        self.run_cli("plan")
        self.assertFalse(self.home.exists())
        self.run_cli("check", expected=1)
        self.run_cli("apply")
        self.run_cli("check")
        self.assertIn("0 files, 0 links", self.run_cli("apply"))
        for source in (ROOT / "skills").glob("*/SKILL.md"):
            installed = self.home / ".agents/skills" / source.parent.name
            self.assertTrue(installed.samefile(source.parent))
        config = tomllib.loads((self.home / ".codex/config.toml").read_text(encoding="utf-8"))
        if WINDOWS:
            self.assertEqual(config["sandbox_mode"], "workspace-write")
            self.assertEqual(config["approval_policy"], "on-request")
            self.assertEqual({p.name for p in self.home.iterdir()}, {".codex", ".agents"})
            self.assertEqual((self.home / ".codex/AGENTS.md").read_bytes(),
                             (ROOT / "templates/AGENTS.md").read_bytes())
        else:
            self.assertTrue((self.home / ".codex/AGENTS.md").is_symlink())
            self.assertTrue(os.access(self.home / ".local/bin/codex", os.X_OK))

    def test_interrupted_skill_resume(self):
        from restore import Restore
        task = Restore(SimpleNamespace(home=self.home, windows_home=self.base, agents_only=False))
        src = self.base / "verified"
        dest = self.home / ".agents/skills/example"
        src.mkdir()
        dest.mkdir(parents=True)
        (src / "SKILL.md").write_bytes(b"main")
        (src / "other.md").write_bytes(b"reference")
        existing = dest / "other.md"
        existing.write_bytes(b"user edit")
        extras.resume_skill(task, "example", src, dest)
        self.assertTrue(task.gaps)
        self.assertFalse(task.writes)
        self.assertEqual(existing.read_bytes(), b"user edit")
        task.gaps.clear()
        existing.write_bytes(b"reference")
        extras.resume_skill(task, "example", src, dest)
        self.assertFalse(task.gaps)
        self.assertEqual(set(task.writes), {dest / "SKILL.md"})
        task.apply()
        self.assertEqual(extras.fingerprint(dest), extras.fingerprint(src))
        task.writes.clear()
        extras.resume_skill(task, "example", src, dest)
        self.assertFalse(task.writes)

    def test_current_profile_conflicts_never_install(self):
        for flag in ("--match-access", "--auto-consult", "--guidance-only", "--agents-only"):
            self.run_cli("apply", "--current-profile", flag, expected=2)
        self.run_cli("snapshot", "--current-profile", "--bundle", str(self.base / "snap"), expected=2)
        self.assertFalse(self.home.exists())
        self.run_cli("apply", "--current-profile", expected=1)
        self.assertFalse(self.home.exists())
        cfg = self.home / ".codex/config.toml"
        cfg.parent.mkdir(parents=True)
        original = b'sandbox_mode = "workspace-write"\n[[skills.config]]\nname = "refactor"\nenabled = false\n'
        original += b'[[skills.config]]\nname = "jungbung-voice"\nenabled = false\n'
        original += ('[[skills.config]]\npath = ' + json.dumps(str(self.home / ".agents/skills/work/SKILL.md"))
                     + '\nenabled = true\n').encode()
        cfg.write_bytes(original)
        output = self.run_cli("apply", "--current-profile", expected=1)
        for role in ("sol_worker.toml", "sol_deep.toml", "astra_review.toml"):
            self.assertIn(f"CREATE {Path('.codex/agents') / role}", output)
        self.assertIn("Active skill disabled: refactor", output)
        self.assertIn("Active skill disabled: jungbung-voice", output)
        self.assertIn("Local skill enabled: work", output)
        self.assertIn("Local override: sandbox_mode", output)
        self.assertIn("no explicit approvals_reviewer", output)
        self.assertEqual(cfg.read_bytes(), original)
        self.assertFalse((self.home / ".agents").exists())

    @unittest.skipUnless(WINDOWS, "Windows personal agents and consultation")
    def test_team(self):
        home = self.home / ".codex"
        handoff = self.home / ".agents/skills/paseo-handoff"
        handoff.mkdir(parents=True)
        (handoff / "SKILL.md").write_bytes(b"upstream")
        self.run_cli("apply")
        cfg = tomllib.loads((home / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual(cfg["model_reasoning_effort"], "medium")
        self.assertEqual(cfg["agents"]["default_subagent_model"], "gpt-6.3-astra")
        self.assertEqual(cfg["agents"]["default_subagent_reasoning_effort"], "medium")
        self.assertEqual({Path(x["path"]).parent.name for x in cfg["skills"]["config"] if not x["enabled"]},
                         {"paseo-advisor", "paseo-committee", "paseo-plugin"})
        self.assertEqual((handoff / "SKILL.md").read_bytes(), b"upstream")
        self.assertIn("allow_implicit_invocation: false", (handoff / "agents/openai.yaml").read_text())
        for name, effort in (("sol_worker", "high"), ("sol_deep", "max"), ("astra_review", "xhigh")):
            agent = tomllib.loads((home / "agents" / (name + ".toml")).read_text(encoding="utf-8"))
            self.assertEqual((agent["name"], agent["model_reasoning_effort"]), (name, effort))
            self.assertEqual(agent["model"], "gpt-6.3-astra")
        self.assertTrue((home / "skills/codex-team/scripts/consult.ps1").is_file())
        self.assertFalse((home / "auto-consult.txt").exists())
        self.assertEqual((home / "skills/codex-team/SKILL.md").read_bytes(),
                         (ROOT / "templates/windows-team/skills/codex-team/SKILL.md").read_bytes())
        self.run_cli("apply", "--auto-consult")
        self.assertEqual((home / "auto-consult.txt").read_bytes(), b"opus neon\n")
        self.run_cli("check", "--auto-consult")
        (handoff / "agents/openai.yaml").write_bytes(b"custom")
        self.run_cli("apply")
        self.assertEqual((handoff / "agents/openai.yaml").read_bytes(), b"custom")

    @unittest.skipUnless(WINDOWS, "Windows personal agents and consultation")
    def test_current_profile_reports_stale_team(self):
        team = self.home / ".codex/skills/codex-team"
        absent = self.run_cli("plan", "--current-profile")
        self.assertNotIn("codex-team", absent)
        shutil.copytree(ROOT / "templates/windows-team/skills/codex-team", team)
        for path in (p for p in team.rglob("*") if p.is_file()):
            data = path.read_bytes()
            lines = data.replace(b"\r\n", b"\n")
            path.write_bytes(lines if data != lines else lines.replace(b"\n", b"\r\n"))
        self.assertEqual(self.run_cli("plan", "--current-profile"), absent, "line endings are not a change")
        script = team / "scripts/consult.ps1"
        script.write_bytes(b"old")
        stale = self.run_cli("plan", "--current-profile")
        self.assertEqual([line for line in stale.splitlines() if "codex-team" in line], [f"KEEP existing {script}"])
        # The skill is off in this profile, so the notice must not add a pending, review or blocked item.
        self.assertEqual(stale.splitlines()[-1], absent.splitlines()[-1])
        self.assertEqual(script.read_bytes(), b"old")
        import msvcrt
        with script.open("rb") as held:
            msvcrt.locking(held.fileno(), msvcrt.LK_NBLCK, 3)
            locked = self.run_cli("plan", "--current-profile")
        self.assertIn(f"KEEP existing {script} (not compared", locked)
        self.assertEqual(locked.splitlines()[-1], absent.splitlines()[-1])

    def test_preserve_local(self):
        home = self.home / ".codex"
        home.mkdir(parents=True)
        cfg = home / "config.toml"
        initial = b'# custom\n[private]\nport=1234\n'
        cfg.write_bytes(initial)
        (home / "auth.json").write_bytes(b"example")
        self.run_cli("apply")
        self.assertEqual((home / "auth.json").read_bytes(), b"example")
        self.assertIn("port=1234", cfg.read_text(encoding="utf-8"))
        backup = list((self.home / ".codex-skills/backups").rglob("config.toml"))
        self.assertEqual(len(backup), 1)
        self.assertEqual(backup[0].read_bytes(), initial)

    def test_agents_only(self):
        self.args = ["--home", str(self.home), "--windows-home", str(self.base / "missing")]
        for flags in (("--replace-agents",), ("--agents-only", "--guidance-only"),
                      ("--agents-only", "--replace-guidance"), ("--agents-only", "--full")):
            self.run_cli("apply", *flags, expected=2)
        self.run_cli("snapshot", "--agents-only", "--bundle", str(self.base / "snap"), expected=2)
        self.run_cli("plan", "--agents-only")
        self.run_cli("check", "--agents-only", expected=1)
        self.assertFalse(self.home.exists())
        self.run_cli("apply", "--agents-only")
        dest = self.home / ".codex/agents"
        roles = {"sol_worker.toml", "sol_deep.toml", "astra_review.toml"}
        self.assertEqual(set(self.home.rglob("*")), {dest.parent, dest} | {dest / role for role in roles})
        for role in roles:
            self.assertEqual((dest / role).read_bytes(), (ROOT / "templates/windows-team/agents" / role).read_bytes())
        self.run_cli("check", "--agents-only")
        self.assertIn("0 files, 0 links", self.run_cli("apply", "--agents-only"))

    def test_agents_only_preserves_custom_roles(self):
        dest = self.home / ".codex/agents"
        dest.mkdir(parents=True)
        config = dest.parent / "config.toml"
        config.write_bytes(b"invalid config")
        custom = dest / "local.toml"
        custom.write_bytes(b"personal")
        role = dest / "sol_deep.toml"
        role.write_bytes(b"old")
        self.assertIn("KEEP", self.run_cli("apply", "--agents-only"))
        options = ("--agents-only", "--replace-agents")
        self.assertIn("UPDATE", self.run_cli("check", *options, expected=1))
        self.assertEqual(role.read_bytes(), b"old")
        self.assertFalse((self.home / ".codex-skills").exists())
        self.run_cli("apply", *options)
        self.run_cli("check", *options)
        self.assertIn("0 files, 0 links", self.run_cli("apply", *options))
        self.assertEqual(role.read_bytes(), (ROOT / "templates/windows-team/agents" / role.name).read_bytes())
        self.assertEqual(custom.read_bytes(), b"personal")
        self.assertEqual(config.read_bytes(), b"invalid config")
        backups = list((self.home / ".codex-skills/backups").glob("*/.codex/agents/*.toml"))
        self.assertEqual([(p.name, p.read_bytes()) for p in backups], [(role.name, b"old")])

    def test_agents_only_blocks_occupied_role_before_writing(self):
        dest = self.home / ".codex/agents"
        dest.mkdir(parents=True)
        occupied = dest / "astra_review.toml"
        if WINDOWS:
            occupied.mkdir()
        else:
            occupied.symlink_to(self.base / "missing")
        output = self.run_cli("apply", "--agents-only", "--replace-agents", expected=1)
        self.assertIn("BLOCKED", output)
        self.assertEqual(list(dest.iterdir()), [occupied])

    def test_guidance_only(self):
        agents = self.home / ".codex/AGENTS.md"
        self.run_cli("plan", "--guidance-only")
        self.run_cli("check", "--guidance-only", expected=1)
        self.run_cli("apply", "--guidance-only", "--full", expected=2)
        self.assertFalse(self.home.exists())
        self.run_cli("apply", "--guidance-only")
        self.assertEqual(set(self.home.rglob("*")), {agents.parent, agents})
        if WINDOWS:
            self.assertEqual(agents.read_bytes(), (ROOT / "templates/AGENTS.md").read_bytes())
        else:
            source = self.base / "Windows Home/.codex/AGENTS.md"
            self.assertTrue(agents.is_symlink() and agents.samefile(source))
            replacement = source.with_suffix(".new")
            replacement.write_bytes(b"updated")
            replacement.replace(source)
            self.assertEqual(agents.read_bytes(), b"updated")
        self.run_cli("check", "--guidance-only")
        self.assertIn("0 files, 0 links", self.run_cli("apply", "--guidance-only"))

    def test_guidance_only_preserves_existing_files(self):
        agents = self.home / ".codex/AGENTS.md"
        agents.parent.mkdir(parents=True)
        agents.write_bytes(b"local")
        config = agents.with_name("config.toml")
        config.write_bytes(b"# custom\n")
        if WINDOWS:
            self.assertIn("KEEP", self.run_cli("apply", "--guidance-only"))
            self.assertEqual(agents.read_bytes(), b"local")
            options = ("--guidance-only", "--replace-guidance")
            self.run_cli("check", *options, expected=1)
            self.run_cli("apply", *options)
            self.assertEqual(agents.read_bytes(), (ROOT / "templates/AGENTS.md").read_bytes())
            self.assertIn("0 files, 0 links", self.run_cli("apply", *options))
            backups = list((self.home / ".codex-skills/backups").rglob("AGENTS.md"))
            self.assertEqual([path.read_bytes() for path in backups], [b"local"])
        else:
            self.assertIn("BLOCKED", self.run_cli("apply", "--guidance-only", "--repair-links", expected=1))
            self.assertEqual(agents.read_bytes(), b"local")
        self.assertEqual(config.read_bytes(), b"# custom\n")
        self.assertFalse((self.home / ".agents").exists())

    @unittest.skipUnless(WINDOWS, "Windows renders the shared instructions")
    def test_personal_build_folder_survives_guidance_refresh(self):
        prefs = self.home / ".codex-skills/paths.json"
        prefs.parent.mkdir(parents=True)
        root = self.base / "공용 빌드"
        prefs.write_text(json.dumps({"skyrim_build_root": str(root)}), encoding="utf-8")
        agents = self.home / ".codex/AGENTS.md"
        agents.parent.mkdir()
        agents.write_bytes(b"local")
        self.run_cli("apply")
        self.assertEqual(agents.read_bytes(), b"local")
        self.run_cli("apply", "--replace-guidance")
        self.assertIn(str(root / "<프로젝트>"), agents.read_text(encoding="utf-8"))
        source = (ROOT / "templates/AGENTS.md").read_text(encoding="utf-8")
        self.assertEqual(agents.read_text(encoding="utf-8"), source.replace(r"G:\skyrim-build", str(root)))
        self.run_cli("check", "--guidance-only", "--replace-guidance")
        backups = list((self.home / ".codex-skills/backups").rglob("AGENTS.md"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), b"local")
        self.assertFalse(root.exists())
        self.run_cli("check", "--replace-guidance")

    def test_block_real_directory(self):
        occupied = self.home / ".agents/skills/evidence-debug"
        occupied.mkdir(parents=True)
        sentinel = occupied / "keep"
        sentinel.write_bytes(b"keep")
        self.run_cli("apply", "--repair-links", expected=1)
        self.assertEqual(sentinel.read_bytes(), b"keep")
        self.assertFalse((self.home / ".codex/config.toml").exists())

    def test_repair_dangling_link(self):
        from restore import create_link
        src = self.base / "old"
        src.mkdir()
        link = self.home / ".agents/skills/evidence-debug"
        link.parent.mkdir(parents=True)
        create_link(link, src)
        src.rmdir()
        self.run_cli("apply", expected=1)
        self.run_cli("apply", "--repair-links")
        self.assertTrue(link.samefile(ROOT / "skills/evidence-debug"))
        self.run_cli("check")

    def test_resume_before_work_link(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        import restore

        create = restore.create_link
        def interrupt(path, target):
            if target == ROOT / "skills/work":
                raise InterruptedError("before work link")
            create(path, target)

        with patch.object(sys, "argv", ["restore.py", "apply", *self.args]), \
                patch.object(restore, "create_link", interrupt), redirect_stdout(StringIO()):
            with self.assertRaisesRegex(InterruptedError, "before work link"):
                restore.main()
        config = self.home / ".codex/config.toml"
        prior = config.read_bytes()
        self.assertFalse((self.home / ".agents/skills/work").exists())
        self.run_cli("apply")
        self.run_cli("check")
        self.assertEqual(config.read_bytes(), prior)
        self.assertIn("0 files, 0 links", self.run_cli("apply"))

    def test_incomplete_work_link(self):
        self.check_incomplete_link("work")

    def test_incomplete_design_link(self):
        self.check_incomplete_link("design-direction")

    def test_incomplete_interview_link(self):
        self.check_incomplete_link("interview-me")

    def test_incomplete_jungbung_link(self):
        self.check_incomplete_link("jungbung-voice")

    def test_incomplete_review_link(self):
        self.check_incomplete_link("opus-final-review")

    def check_incomplete_link(self, skill):
        from types import SimpleNamespace
        from unittest.mock import patch
        import restore
        source = self.base / "skills" / skill
        shutil.copytree(ROOT / "skills" / skill, source)
        link = self.home / ".agents/skills" / skill
        link.parent.mkdir(parents=True)
        restore.create_link(link, source)
        with patch.object(restore, "ROOT", self.base):
            task = restore.Restore(SimpleNamespace(home=self.home, windows_home=self.base, agents_only=False))
            task.link(link, source)
            self.assertFalse(task.gaps)
            for file in [source / "SKILL.md", *sorted((source / "scripts").glob("*.py")),
                         *sorted((source / "scripts").glob("*.ps1")),
                         *sorted((source / "scripts").glob("*.cjs")),
                         *sorted((source / "references").glob("*.md"))]:
                with self.subTest(file=file.name):
                    original = file.read_bytes()
                    file.unlink()
                    task.gaps.clear()
                    task.link(link, source)
                    self.assertTrue(any(str(file) in gap for gap in task.gaps))
                    file.write_bytes(original)
                    task.gaps.clear()
                    task.link(link, source)
                    self.assertFalse(task.gaps)

    def test_missing_bundle(self):
        self.run_cli("apply", "--bundle", str(self.base / "missing"), expected=1)
        self.assertFalse(self.home.exists())

    def test_untrusted_snapshot(self):
        root = self.base / "backup"
        side = root / extras.SIDE
        key = next(iter(extras.targets(self.home)))
        folder = side / key
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_bytes(b"modified")
        digest = extras.fingerprint(folder)
        (side / "sha256.json").write_text(json.dumps({key: digest}), encoding="utf-8")
        self.run_cli("apply", "--bundle", str(root), expected=1)
        self.assertFalse(self.home.exists())

    @unittest.skipUnless(WINDOWS, "Windows PowerShell fixture")
    def test_devbench_start_checks_enabled_dll_providers(self):
        # Run the real Start preflight against a disposable root. Stub the process
        # boundary and use empty files so no game or MO2 binary can be launched.
        tool = self.base / "TOOLS/mo2-lock.ps1"
        tool.parent.mkdir()
        tool.write_bytes((ROOT / "templates/mo2-lock.ps1").read_bytes())
        ps = ["powershell.exe", "-NoProfile"]
        lease = json.loads(subprocess.check_output([
            *ps, "-File", str(tool), "acquire", "-Owner", "test", "-Purpose", "test",
            "-Profile", "fixture", "-ProcessNames", "NoSuchFixtureProcess",
        ], env=os.environ | {"USERPROFILE": str(self.base)}))  # a home without the queue
        env = dict(os.environ, FIXTURE_ROOT=str(self.base), FIXTURE_LOCK=lease["lock"]["id"],
                   SESSION_SCRIPT=str(ROOT / "skills/skyrim-devbench/scripts/session.ps1"))
        command = """
            function Get-Process { }
            function Invoke-CimMethod { @{ ReturnValue = 0; ProcessId = 123 } }
            try {
                & $env:SESSION_SCRIPT Start -Root $env:FIXTURE_ROOT -Profile fixture -LockId $env:FIXTURE_LOCK
            } catch { Write-Output $_.Exception.Message; exit 1 }
        """
        modlist = self.base / "profiles/fixture/modlist.txt"
        modlist.parent.mkdir(parents=True)
        (self.base / "ModOrganizer.exe").touch()
        bridge = tool.parent / "devbench-bridge/devbench-bridge.exe"
        bridge.parent.mkdir()
        bridge.touch()
        for name in ("QA Tools", "devbench-v1.41.0", "[테스트] 도구", ".", ".."):
            dll = self.base / "mods" / name / "SKSE/Plugins/devbench.dll"
            dll.parent.mkdir(parents=True)
            dll.touch()
        for entries, providers in [
            ("+devbench-v1.41.0", 1),
            ("+QA Tools\n-devbench-v1.41.0\n+DevBench Input", 1),
            ("+[테스트] 도구", 1),
            ("-QA Tools\n+DevBench Input", 0),
            ("+QA Tools\n+devbench-v1.41.0", 2),
            ("+../mods/QA Tools\n+..\\mods\\QA Tools\n+.\n+..\n+", 0),
        ]:
            with self.subTest(entries=entries):
                modlist.write_text(entries + "\n", encoding="utf-8-sig")
                result = subprocess.run([*ps, "-Command", command], env=env, capture_output=True)
                if providers == 1:
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(json.loads(result.stdout)["status"], "launched")
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(b"Expected one enabled DevBench", result.stdout)
                    self.assertIn(f"Found {providers} providers".encode(), result.stdout)

    @unittest.skipUnless(WINDOWS, "Windows PowerShell fixture")
    def test_lease_template(self):
        tool = self.base / "TOOLS/mo2-lock.ps1"
        tool.parent.mkdir()
        tool.write_bytes((ROOT / "templates/mo2-lock.ps1").read_bytes())
        ps = ["powershell.exe", "-NoProfile", "-File"]

        def lease(*args):
            out = subprocess.check_output([*ps, str(tool), *args, "-ProcessNames", "NoSuchFixtureProcess"],
                                          env=os.environ | {"USERPROFILE": str(self.base)})  # a home without the queue
            return json.loads(out)

        result = lease("acquire", "-Owner", "test", "-Purpose", "test", "-Profile", "fixture")
        self.assertTrue(result["acquired"])
        self.assertTrue((self.base / ".mo2-lock.json").exists())
        check = subprocess.check_output([*ps, str(ROOT / "skills/skyrim-devbench/scripts/session.ps1"),
                                         "Status", "-Root", str(self.base)])
        self.assertTrue(json.loads(check)["locked"])
        self.assertTrue(lease("release", "-Id", result["lock"]["id"])["released"])
        self.assertFalse((self.base / ".mo2-lock.json").exists())

    def lock_tool(self):
        tool, queue = self.base / "TOOLS/mo2-lock.ps1", self.base / ".claude/pc-queue"
        tool.parent.mkdir()
        tool.write_bytes((ROOT / "templates/mo2-lock.ps1").read_bytes())
        env = {k: v for k, v in os.environ.items() if k not in ("PCQ_HELD", "PCQ_STATE")} | {"USERPROFILE": str(self.base)}

        def start(*args, **extra):
            calls = "; ".join(f"& '{tool}' {call} -ProcessNames NoSuchFixtureProcess" for call in args)
            return subprocess.Popen(["powershell.exe", "-NoProfile", "-Command", calls + "; exit $LASTEXITCODE"], env=env | extra,
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

        def finish(process):
            answers = [json.loads(line) for line in process.communicate()[0].splitlines()]
            self.assertEqual(process.returncode, answers[-1]["exit"])
            return answers[-1]

        return start, finish, queue, self.base / ".mo2-lock.json"

    @unittest.skipUnless(WINDOWS, "Windows PowerShell fixture")
    def test_lease_waits_for_readers(self):
        start, finish, _, path = self.lock_tool()
        held = finish(start("acquire -Owner test -Purpose test"))["lock"]["id"]
        with open(path, encoding="utf-8"):  # pcq.py reads it like this
            writer = start(f"renew -Id {held}")
            self.wait_for_temp(writer)
            time.sleep(0.3)
            self.assertIsNone(writer.poll(), "gave up while another process read the lock")
        self.assertEqual(finish(writer)["exit"], 0)
        with open(path, encoding="utf-8"):
            writer = start(f"renew -Id {held}")
            self.assertEqual(writer.communicate()[0], b"")
        self.assertEqual(writer.returncode, 1)
        self.assertEqual(list(self.base.glob("*.tmp")), [])
        self.assertEqual(finish(start(f"release -Id {held}"))["exit"], 0)

    def wait_for_temp(self, writer):
        deadline = time.time() + 30
        while not list(self.base.glob("*.tmp")):
            self.assertIsNone(writer.poll(), "ended before it replaced the lock")
            self.assertLess(time.time(), deadline)
            time.sleep(0.02)

    @unittest.skipUnless(WINDOWS, "Windows PowerShell fixture")
    def test_lease_and_queue_decide_one_at_a_time(self):
        import ctypes
        import msvcrt
        start, finish, queue, path = self.lock_tool()
        queue.mkdir(parents=True)
        held = finish(start("acquire -Owner test -Purpose test -LeaseMinutes 0"))["lock"]["id"]
        gate, ticket = os.open(queue / "queue.lock", os.O_RDWR | os.O_CREAT), queue / "abc123.ticket"
        self.addCleanup(os.close, gate)

        def hold_queue(mode):  # queue_lock in pcq.py
            os.lseek(gate, 0, os.SEEK_SET)
            msvcrt.locking(gate, mode, 1)

        hold_queue(msvcrt.LK_NBLCK)
        writer = start(f"renew -Id {held}")
        with self.assertRaises(subprocess.TimeoutExpired, msg="decided while the queue was giving a turn"):
            writer.wait(3)
        ticket.write_text(json.dumps({"id": "abc123", "need": {"game": True, "mo2": ""}, "started": time.time(), "until": time.time() + 600,
                                      "ended": 0}), encoding="utf-8")
        hold_queue(msvcrt.LK_UNLCK)
        self.assertEqual(finish(writer)["exit"], 9, "the queue gave the turn first")

        kernel = ctypes.WinDLL("kernel32")
        kernel.CreateFileW.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        unshared = kernel.CreateFileW(str(ticket), 0x80000000, 0, None, 3, 0, None)
        try:
            self.assertEqual(finish(start(f"renew -Id {held}"))["exit"], 9, "a ticket that cannot be read may be the next session's")
        finally:
            kernel.CloseHandle(unshared)

        ticket.unlink()
        with open(path, encoding="utf-8"):
            writer = start(f"renew -Id {held}")
            self.wait_for_temp(writer)
            with self.assertRaises(OSError, msg="the queue could give a turn between the check and the write"):
                hold_queue(msvcrt.LK_NBLCK)
        self.assertEqual(finish(writer)["exit"], 0)
        hold_queue(msvcrt.LK_NBLCK)
        hold_queue(msvcrt.LK_UNLCK)
        self.assertEqual(finish(start(f"release -Id {held}"))["exit"], 0)

        # The queue compares fractions of a second, so a lease or a turn is over at the same moment on both sides.
        time.sleep(1 - time.time() % 1)
        self.assertTrue(finish(start("acquire -Owner test -Purpose test -LeaseMinutes 0", "status"))["expired"])
        time.sleep(1 - time.time() % 1)
        ticket.write_text(json.dumps({"id": "abc123", "need": {"game": True}, "started": 1, "until": time.time(), "ended": 0}), encoding="utf-8")
        (self.base / ".claude/skills/pc-queue").mkdir(parents=True)
        (self.base / ".claude/skills/pc-queue/SKILL.md").touch()
        self.assertEqual(finish(start("acquire -Owner test -Purpose test -Turn abc123"))["exit"], 9)

    @unittest.skipUnless(WINDOWS, "Windows PowerShell fixture")
    def test_lease_needs_a_queue_turn(self):
        start, finish, queue, _ = self.lock_tool()
        skill, now = self.base / ".claude/skills/pc-queue/SKILL.md", time.time()

        def lease(*args, **extra):
            return finish(start(" ".join(arg if arg.startswith("-") else f"'{arg}'" for arg in args), **extra))

        def acquire(owner, *args, **extra):
            answer = lease("acquire", "-Owner", owner, "-Purpose", "test", *args, **extra)
            if answer["exit"] == 0:
                lease("release", "-Id", answer["lock"]["id"])
            return answer["exit"]

        queue.mkdir(parents=True)
        self.assertEqual(acquire("Codex-1"), 0, "the queue was uninstalled")
        shutil.rmtree(queue)
        skill.parent.mkdir(parents=True)
        skill.touch()
        self.assertEqual(acquire("Codex-1"), 9, "nobody has used the queue yet")
        queue.mkdir()
        tickets = {
            "aaaaaa": {"started": now, "until": now + 600},  # take --game
            "bbbbbb": {"started": now, "until": 0},  # run --game
            "b0b0b0": {"started": now, "until": 0},  # run --game whose process was killed
            "cccccc": {"started": 0, "until": 0},  # still waiting
            "dddddd": {"started": now - 900, "until": now - 300},  # expired
            "eeeeee": {"started": now, "until": 0, "ended": now},  # released, file not removed yet
            "ffffff": {"started": now, "until": now + 600, "need": {"game": False}},  # a build
        }
        for name, ticket in tickets.items():
            text = json.dumps({"id": name, "need": {"game": True}, "name": "\uac8c\uc784", "ended": 0} | ticket, ensure_ascii=False)
            (queue / f"{name}.ticket").write_text(text + " " * 40, encoding="utf-8")
        (queue / "abcdef.ticket").write_text("{", encoding="utf-8")
        # pcq.py run holds this byte of its ticket until it ends.
        import msvcrt
        running = os.open(queue / "bbbbbb.ticket", os.O_RDWR)
        self.addCleanup(os.close, running)
        os.lseek(running, 1 << 30, os.SEEK_SET)
        msvcrt.locking(running, msvcrt.LK_NBLCK, 1)
        (queue.parent / "aaaaaa.ticket").write_bytes((queue / "aaaaaa.ticket").read_bytes())
        for turn, code in [("aaaaaa", 0), ("bbbbbb", 0), ("b0b0b0", 9), ("cccccc", 9), ("dddddd", 9), ("eeeeee", 9), ("ffffff", 9),
                           ("abcdef", 9), ("000000", 9), ("../aaaaaa", 9)]:
            with self.subTest(turn=turn):
                self.assertEqual(acquire("Codex-Test-1", "-Turn", turn), code)
        self.assertEqual(acquire("Claude 1234"), 9, "every owner needs a turn")
        self.assertEqual(acquire("Tullius Widgets", "-Turn", "aaaaaa"), 0)
        self.assertEqual(acquire("Claude 1234", "-Turn", "cccccc"), 9, "a waiting ticket is not a turn")
        self.assertEqual(acquire("codex-1", PCQ_HELD='{"game": true, "id": "bbbbbb"}'), 0, "inside pcq.py run --game")
        self.assertEqual(acquire("codex-1", PCQ_HELD='{"game": true, "id": "b0b0b0"}'), 9, "left over from a killed run")
        self.assertEqual(acquire("codex-1", PCQ_HELD='{"cpu": 4, "game": true}'), 9, "a turn is known only by its ticket")
        self.assertEqual(acquire("codex-1", PCQ_HELD='{"cpu": 4, "game": false}'), 9, "inside a build")

        refused = lease("acquire", "-Owner", "Codex-1", "-Purpose", "test")
        self.assertIn("take --game", refused["next"])
        self.assertFalse((self.base / ".mo2-lock.json").exists())
        held = lease("acquire", "-Owner", "Claude 1234", "-Purpose", "test", "-Turn", "aaaaaa")["lock"]["id"]
        self.assertEqual(acquire("Codex-1"), 9, "line up instead of watching the lock")
        self.assertEqual(acquire("Codex-1", "-Turn", "aaaaaa"), 3)
        for action in ("renew", "release"):
            self.assertEqual(lease(action, "-Id", held)["exit"], 0)

        held = lease("acquire", "-Owner", "Codex-1", "-Purpose", "test", "-Turn", "aaaaaa")["lock"]["id"]
        self.assertEqual(lease("renew", "-Id", held)["exit"], 0)
        (queue / "aaaaaa.ticket").unlink()
        expires = json.loads((self.base / ".mo2-lock.json").read_text(encoding="utf-8"))["expiresUnix"]
        self.assertEqual(lease("renew", "-Id", held, "-LeaseMinutes", "60")["exit"], 9, "the next session has the turn")
        self.assertEqual(json.loads((self.base / ".mo2-lock.json").read_text(encoding="utf-8"))["expiresUnix"], expires)
        again = {"id": "abc123", "need": {"game": True, "mo2": held}, "started": now, "until": now + 600, "ended": 0}
        (queue / "abc123.ticket").write_text(json.dumps(again), encoding="utf-8")
        self.assertEqual(lease("renew", "-Id", held)["exit"], 0, "a new turn taken with --mo2-id")
        (queue / "abc123.ticket").unlink()
        self.assertEqual(lease("release", "-Id", held)["exit"], 0)

        # A lock taken before the queue was installed names no turn. The queue gives the next turn only after it has expired.
        skill.unlink()
        held = lease("acquire", "-Owner", "Claude 1234", "-Purpose", "test", "-LeaseMinutes", "0")["lock"]
        skill.touch()
        for name, since_expiry, ticket, code in [
            ("next session's take", 0.5, {"until": now + 600}, 9),
            ("next session's run", 0.5, {"id": "bbbbbb"}, 9),
            ("killed run", 0.5, {}, 0),
            ("own turn that outlasts the lock", -60, {"until": now + 600}, 0),
            ("own new turn that names the lock", 0.5, {"until": now + 600, "need": {"game": True, "mo2": held["id"]}}, 0),
            ("over", 0.5, {"id": "bbbbbb", "ended": now}, 0),
            ("a build", 0.5, {"until": now + 600, "need": {"game": False, "mo2": ""}}, 0),
        ]:
            with self.subTest(name):
                expires = json.loads((self.base / ".mo2-lock.json").read_text(encoding="utf-8"))["expiresUnix"]
                ticket = {"id": "abc123", "need": {"game": True, "mo2": ""}, "until": 0, "ended": 0,
                          "started": expires + since_expiry} | ticket
                path = queue / f"{ticket['id']}.ticket"
                before = path.read_text(encoding="utf-8") if path.exists() else ""
                path.write_text(json.dumps(ticket).ljust(len(before.encode())), encoding="utf-8")
                self.assertEqual(lease("renew", "-Id", held["id"], "-LeaseMinutes", "0")["exit"], code)
                path.write_text(before or "{", encoding="utf-8")
        self.assertEqual(lease("release", "-Id", held["id"])["exit"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
