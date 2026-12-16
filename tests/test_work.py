"""Exercise work checkpoints using temporary repositories and artifact paths."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "skills/work/scripts/checkpoint.py"


@unittest.skipUnless(shutil.which("git"), "Git is required for checkpoint tests")
class CheckpointTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="work checkpoints ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.repo = self.base / "작업 저장소"
        self.repo.mkdir()
        self.checkpoint = self.base / "기준.json"
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.git("init", "--quiet")
        self.git("config", "user.name", "Checkpoint Test")
        self.git("config", "user.email", "checkpoint@example.invalid")
        self.git("config", "core.autocrlf", "false")

    def run_command(self, args):
        return subprocess.run(
            args, cwd=self.repo, env=self.env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=20,
        )

    def assert_status(self, result, expected):
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

    def git(self, *args):
        self.assert_status(self.run_command(["git", *args]), 0)

    def checkpoint_command(self, action, path, *args):
        return self.run_command([sys.executable, "-B", "-X", "utf8", str(SCRIPT), action, str(path), *args])

    def capture(self, *args, path=None):
        path = self.checkpoint if path is None else path
        self.assert_status(self.checkpoint_command("capture", path, *args), 0)
        self.assertTrue(path.is_file())

    def verify(self, expected=0, path=None):
        self.assert_status(self.checkpoint_command("verify", path or self.checkpoint), expected)

    def test_empty_repository_and_head_change(self):
        self.capture()
        self.verify()
        self.git("commit", "--quiet", "--allow-empty", "-m", "Initial commit")
        self.verify(1)

    def test_tracked_content_and_index_change_independently(self):
        tracked = self.repo / "내용.txt"
        tracked.write_bytes(b"one")
        self.git("add", "--", tracked.name)
        self.git("commit", "--quiet", "-m", "Track a file")
        self.capture()
        tracked.write_bytes(b"two")
        self.verify(1)

        working_checkpoint = self.base / "working.json"
        self.capture(path=working_checkpoint)
        tracked.write_bytes(b"six")
        self.verify(1, working_checkpoint)
        tracked.write_bytes(b"two")
        self.verify(0, working_checkpoint)
        self.git("add", "--", tracked.name)
        self.verify(1, working_checkpoint)

        tracked.write_bytes(b"ten")
        index_checkpoint = self.base / "index.json"
        self.capture(path=index_checkpoint)
        tracked.write_bytes(b"six")
        self.git("add", "--", tracked.name)
        tracked.write_bytes(b"ten")
        self.verify(1, index_checkpoint)

    def test_dirty_untracked_content_and_ignored_file(self):
        (self.repo / ".gitignore").write_bytes(b"ignored.bin\n")
        new_file = self.repo / "notes.txt"
        new_file.write_bytes(b"one")
        self.capture()
        (self.repo / "ignored.bin").write_bytes(b"ignored")
        self.verify()
        new_file.write_bytes(b"two")
        self.verify(1)
        new_file.write_bytes(b"one")
        self.verify()
        new_file.unlink()
        self.verify(1)

    def test_multiple_external_artifacts_are_checked(self):
        first = self.base / "first artifact.bin"
        second = self.base / "second artifact.bin"
        first.write_bytes(b"one")
        second.write_bytes(b"two")
        self.capture("--artifact", str(first), "--artifact", str(second))
        self.verify()
        second.write_bytes(b"six")
        self.verify(1)
        second.write_bytes(b"two")
        first.unlink()
        self.verify(1)

    def test_multiple_watch_paths_detect_creation_and_nested_edits(self):
        missing = self.base / "not yet generated.txt"
        directory = self.base / "external folder"
        nested = directory / "child" / "data.txt"
        nested.parent.mkdir(parents=True)
        nested.write_bytes(b"one")
        self.capture("--watch", str(missing), "--watch", str(directory))
        self.verify()
        missing.write_bytes(b"created")
        self.verify(1)
        missing.unlink()
        self.verify()
        nested.write_bytes(b"two")
        self.verify(1)

    def link_directory(self, link, target):
        if os.name == "nt":
            self.assert_status(self.run_command(["cmd", "/d", "/c", "mklink", "/J", str(link), str(target)]), 0)
        else:
            link.symlink_to(target, target_is_directory=True)

    def test_top_level_watch_directory_link_tracks_target_contents(self):
        target = self.base / "target"
        target.mkdir()
        contents = target / "data.txt"
        contents.write_bytes(b"one")
        link = self.base / "watched link"
        self.link_directory(link, target)
        self.capture("--watch", str(link))
        self.verify()
        contents.write_bytes(b"two")
        self.verify(1)

    def test_top_level_watch_directory_link_detects_retarget_with_same_contents(self):
        targets = [self.base / "first target", self.base / "second target"]
        for target in targets:
            target.mkdir()
            (target / "data.txt").write_bytes(b"same")
        link = self.base / "watched link"
        self.link_directory(link, targets[0])
        self.capture("--watch", str(link))
        if os.name == "nt":
            os.rmdir(link)
        else:
            link.unlink()
        self.link_directory(link, targets[1])
        self.verify(1)

    def test_nested_watch_directory_links_do_not_read_target_contents(self):
        directory = self.base / "watched directory"
        target = self.base / "external target"
        directory.mkdir()
        target.mkdir()
        contents = target / "data.txt"
        contents.write_bytes(b"one")
        self.link_directory(directory / "nested link", target)
        root_link = self.base / "watched link"
        self.link_directory(root_link, directory)
        self.capture("--watch", str(directory), "--watch", str(root_link))
        contents.write_bytes(b"two")
        self.verify()

    def test_verify_reports_emoji_filename_as_ascii_json_on_cp949_pipe(self):
        file = self.repo / "보고서 🌿.txt"
        file.write_bytes(b"one")
        self.capture()
        file.write_bytes(b"two")
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "verify", str(self.checkpoint)],
            cwd=self.repo, env={**self.env, "PYTHONIOENCODING": "cp949:strict"},
            capture_output=True, timeout=20,
        )
        self.assertEqual(result.returncode, 1, result.stderr.decode("cp949", errors="replace"))
        self.assertIn(file.name, json.loads(result.stdout.decode("ascii"))["changes"])

    def test_capture_protects_existing_files_and_repo(self):
        original = b"keep this file exactly"
        self.checkpoint.write_bytes(original)
        result = self.checkpoint_command("capture", self.checkpoint)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.checkpoint.read_bytes(), original)

        internal = self.repo / "checkpoint.json"
        result = self.checkpoint_command("capture", internal)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(internal.exists())

    def test_invalid_checkpoint_input(self):
        self.verify(2)
        self.checkpoint.write_bytes(b"truncated {")
        self.verify(2)
        self.checkpoint.write_bytes(b"{}")
        self.verify(2)

    def test_invalid_artifact_cannot_pass_as_absent(self):
        missing = self.base / "never built.bin"
        self.assert_status(self.checkpoint_command("capture", self.checkpoint, "--artifact", missing), 2)
        self.capture()
        data = json.loads(self.checkpoint.read_text(encoding="utf-8"))
        data["artifacts"] = {str(missing): None}
        self.checkpoint.write_text(json.dumps(data), encoding="utf-8")
        self.verify(2)

    def test_stdio_from_subdirectory(self):
        nested = self.repo / "nested"
        nested.mkdir()
        self.repo = nested
        output = nested / "output"
        output.write_bytes(b"first")
        result = self.checkpoint_command("capture", "-", "--artifact", "output")
        self.assert_status(result, 0)
        self.assertIn(str(output), json.loads(result.stdout)["artifacts"])
        for expected in (0, 1):
            self.assert_status(subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(SCRIPT), "verify", "-"],
                cwd=nested, env=self.env, input=result.stdout, text=True,
                encoding="utf-8", capture_output=True, timeout=20), expected)
            output.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
