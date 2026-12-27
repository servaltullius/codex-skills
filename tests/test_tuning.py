"""Targeted runtime upgrades must leave unrelated Codex settings intact."""
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import profiles
import tuning


class TestRuntime(unittest.TestCase):
    def test_mixed_newlines_and_basic_settings(self):
        old = 'model_reasoning_effort = "medium"\r\n# one\n# two\r\n'
        text = tuning.migrate(old, "windows", {})
        self.assertIn('# one\n# two\r\n', text)
        self.assertEqual(tomllib.loads(text)["model_reasoning_effort"], "xhigh")
        self.assertEqual(tuning.migrate(text, "windows", {}), text)
        with self.assertRaises(ValueError):
            tuning.migrate(old, "wsl", {})

    @unittest.skipUnless(profiles.WINDOWS, "shared relay is installed on Windows")
    def test_windows_basic_upgrade_and_wsl_only_relay(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            def run(*args):
                subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/restore.py"),
                                *args, "--home", directory], check=True, capture_output=True)
            run("apply")
            config = home / ".codex/config.toml"
            before = tomllib.loads(config.read_text(encoding="utf8"))
            run("apply", "--runtime-only")
            relay = home / ".codex/bin/ghidra_lazy.py"
            self.assertFalse(relay.exists())
            run("apply", "--runtime-only", "--replace-relay")
            self.assertTrue(relay.exists())
            relay.write_bytes(b"custom")
            run("apply", "--runtime-only", "--replace-relay")
            run("check", "--runtime-only", "--replace-relay")
            self.assertEqual(relay.read_bytes(), (ROOT / "scripts/ghidra_lazy.py").read_bytes())
            self.assertEqual([p.read_bytes() for p in home.glob(".codex-skills/backups/*/.codex/bin/*.py")],
                             [b"custom"])
            current = tomllib.loads(config.read_text(encoding="utf8"))
            self.assertEqual(current["model_reasoning_effort"], "xhigh")
            for key in ("approval_policy", "sandbox_mode", "mcp_servers"):
                self.assertEqual(current[key], before[key])

    def test_scope_and_idempotence(self):
        original = """# private
model_reasoning_effort = "high"
approval_policy = "never"
sandbox_mode = "read-only"
model_context_window = 123456
model_auto_compact_token_limit = 98765
project_doc_max_bytes = 0  # previous
[features]
memories = false
other = true
[agents]
default_subagent_reasoning_effort = "medium"
[memories]
use_memories = false
generate_memories = false
[mcp_servers.personal]
url = "http://localhost/"
""".replace("\n", "\r\n")
        for side in ("windows", "wsl"):
            text = tuning.migrate(original, side, {})
            self.assertEqual(tuning.migrate(text, side, {}), text)
            self.assertNotIn("\n", text.replace("\r\n", ""))
            self.assertIn("# previous", text)
            config = tomllib.loads(text)
            self.assertTrue(config["features"]["other"])
            self.assertEqual(config["project_doc_max_bytes"], 32768)
            self.assertEqual(config["agents"]["default_subagent_reasoning_effort"], "high")
            for key in ("approval_policy", "sandbox_mode", "model_context_window",
                        "model_auto_compact_token_limit", "mcp_servers"):
                self.assertEqual(config[key], tomllib.loads(original)[key])

    def test_no_new_permits(self):
        old = '[computer_use.windows.always_allowed_app_ids]\n"old.exe" = true\n[desktop]\nitem = "value"\n'
        self.assertIn(old, tuning.migrate(old, "windows", {}))
        text = tuning.migrate(old, "windows", {}, True)
        self.assertIn('# "old.exe" = true', text)
        self.assertNotIn("computer_use", tomllib.loads(text))
        self.assertEqual(tomllib.loads(text)["desktop"]["item"], "value")
        self.assertEqual(tuning.migrate(text, "windows", {}, True), text)
        with self.assertRaises(ValueError):
            tuning.migrate(old.replace("true", "false"), "windows", {}, True)

    def test_custom_overrides(self):
        for setting in ('model_reasoning_effort = "max"', 'project_doc_max_bytes = 999',
                        '[agents]\nmax_threads = 2', 'tool_output_token_limit = 12000',
                        '[memories]\nno_memories_if_mcp_or_web_search = true',
                        'project_doc_max_bytes = false', 'features.memories = false'):
            with self.subTest(setting=setting), self.assertRaises(ValueError):
                tuning.migrate(setting, "wsl", {})

    def test_registrations(self):
        home = Path("home")
        for side in ("windows", "wsl"):
            with patch("profiles.WINDOWS", side == "windows"), patch("profiles.win", side_effect=str):
                before = profiles.servers(home, None)
                after = profiles.servers(home, None, lazy=True)
                self.assertEqual(before["ghidra"], after["ghidra"])
                for flavor in ("se", "ae17"):
                    name = "ghidra-" + flavor
                    old, new = before[name][0], after[name][0]
                    entries = {name: (old, new)}
                    original = profiles.merge("", {"mcp_servers": {name: old}}, self.fail)
                    text = tuning.migrate(original, side, entries)
                    self.assertEqual(tomllib.loads(text)["mcp_servers"], {name: new})
                    self.assertEqual(new["args"], [str(home / ".codex/bin/ghidra_lazy.py"), flavor])
                    self.assertEqual(tuning.migrate(text, side, entries), text)
                    with self.assertRaises(ValueError):
                        tuning.migrate(original + "enabled = false\n", side, entries)

    def test_backup_and_repeat(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            cfg = home / ".codex/config.toml"
            cfg.parent.mkdir()
            old = b'\xef\xbb\xbfproject_doc_max_bytes = 0\n[features]\nmemories = false\n'
            cfg.write_bytes(old)
            def run(mode, *extra):
                return subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/restore.py"),
                                       mode, "--runtime-only", "--home", folder, "--windows-home", folder,
                                       *extra], capture_output=True)
            self.assertNotEqual(run("apply", "--full").returncode, 0)
            self.assertEqual(run("plan").returncode, 0)
            self.assertEqual(cfg.read_bytes(), old)
            apply = run("apply")
            self.assertEqual(apply.returncode, 0, apply.stderr)
            self.assertEqual(run("check").returncode, 0)
            self.assertTrue(cfg.read_bytes().startswith(b'\xef\xbb\xbf'))
            self.assertEqual([p.read_bytes() for p in home.glob(".codex-skills/backups/*/.codex/config.toml")],
                             [old])
            config = tomllib.loads(cfg.read_text(encoding="utf-8-sig"))
            for key in ("model_context_window", "model_auto_compact_token_limit", "sandbox_mode",
                        "approval_policy", "computer_use", "mcp_servers"):
                self.assertNotIn(key, config)
