"""Offline Nexus helper tests. Never load the Windows credential provider."""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import quote


SCRIPTS = Path(__file__).resolve().parents[1] / "skills/nexus-api/scripts"
WINDOWS = os.name == "nt"
WSL = bool(os.environ.get("WSL_DISTRO_NAME") and shutil.which("wslpath"))
PWSH = shutil.which("pwsh.exe")
SAMPLE = "offline" + "/test+only="
CHECK = b"NEXUS_KEY=ok\nPREMIUM=false\n"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.paths.append(self.path)
        if self.headers.get("apikey") != SAMPLE:
            self.send_error(401)
            return
        status, body = self.server.reply
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-RL-Daily-Remaining", "42")
        self.send_header("X-RL-Hourly-Remaining", SAMPLE)
        if status == 302:
            self.send_header("Location", "/must-not-follow")
        self.end_headers()
        self.wfile.write(body.encode())


@unittest.skipUnless(PWSH and (WINDOWS or WSL), "Requires Windows PowerShell 7 or WSL interop")
class NexusHelper(unittest.TestCase):
    def setUp(self):
        # Match installation on a Windows drive. Scripts in WSL /tmp are UNC files
        # to Windows and can be rejected by the host execution policy.
        parent = None
        if not WINDOWS:
            temp = subprocess.check_output(
                [PWSH, "-NoProfile", "-NonInteractive", "-Command", "[IO.Path]::GetTempPath()"],
                encoding="utf-8").strip()
            parent = subprocess.check_output(["wslpath", "-u", temp], encoding="utf-8").strip()
        tmp = tempfile.TemporaryDirectory(prefix="nexus fixture ", dir=parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.write_stub()
        origin = "http://127.0.0.1:0"
        if WINDOWS:
            self.server = HTTPServer(("127.0.0.1", 0), Handler)
            self.server.paths = []
            self.server.reply = (403, "")
            worker = threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True)
            worker.start()
            self.addCleanup(self.server.server_close)
            self.addCleanup(self.server.shutdown)
            origin = f"http://127.0.0.1:{self.server.server_port}"
        # The live script deliberately has no test key or server override.
        text = (SCRIPTS / "nexus-api.ps1").read_text(encoding="utf-8")
        self.assertEqual(text.count("https://api.nexusmods.com"), 1)
        script = self.root / "nexus-api.ps1"
        script.write_text(text.replace("https://api.nexusmods.com", origin), encoding="utf-8")
        if WINDOWS:
            self.command = [PWSH, "-NoLogo", "-NoProfile", "-NonInteractive", "-File", script]
            self.work = self.root
        else:
            wrapper = self.root / "nexus-api.sh"
            shutil.copyfile(SCRIPTS / wrapper.name, wrapper)
            self.command = ["bash", wrapper]
            # Keep the caller (including the child script) in the Linux filesystem.
            work = tempfile.TemporaryDirectory(prefix="nexus caller ")
            self.addCleanup(work.cleanup)
            self.work = Path(work.name)

    def write_stub(self, missing=False):
        data = "null" if missing else f'System.Text.Encoding.Unicode.GetBytes("{SAMPLE}")'
        (self.root / "CredentialStore.cs").write_text(
            "namespace NexusApi { public static class CredentialStore {"
            f"public static byte[] Read(string target) {{ return {data}; }}"
            "} }", encoding="utf-8")

    def invoke(self, *args, code=0):
        env = os.environ.copy()
        env.pop("NEXUSMODS_API_KEY", None)
        proc = subprocess.run([*self.command, *args], cwd=self.work, env=env, timeout=30,
                              stdin=subprocess.DEVNULL, capture_output=True)
        self.assertEqual(proc.returncode, code)
        combined = proc.stdout + proc.stderr
        for value in (SAMPLE.encode(), base64.b64encode(SAMPLE.encode()), quote(SAMPLE, safe="").encode(),
                      b"private-user", b"private-mail"):
            self.assertFalse(value in combined, "A test response leaked through the helper")
        return proc.stdout.replace(b"\r\n", b"\n"), proc.stderr.replace(b"\r\n", b"\n")

    def test_run_scopes_environment_and_discards_both_streams(self):
        (self.work / "child test.py").write_text(
            "import os, sys, base64\n"
            "value = os.environ['NEXUSMODS_API_KEY']\n"
            f"assert value == {SAMPLE!r} and sys.argv[1:] == ['--dry-run', 'two words']\n"
            "assert not sys.stdin.read()\n"
            "print(value * 20000)\n"
            "print(base64.b64encode(value.encode()), file=sys.stderr)\n"
            "print(*value, sep='\\n', file=sys.stderr)\n"
            "sys.exit(17)\n", encoding="utf-8")
        out, err = self.invoke("run", "--", sys.executable, "-I", "child test.py", "--dry-run",
                               "two words", code=17)
        self.assertEqual(out, b"NEXUS_RUN_EXIT=17\n")
        self.assertEqual(err, b"")

    def test_missing_key_and_noninteractive_registration(self):
        self.write_stub(missing=True)
        self.assertEqual(self.invoke("check", code=2)[0], b"NEXUS_KEY=missing\n")
        self.invoke("set", code=5)

    def test_invalid_calls(self):
        self.invoke("run", "python", code=64)
        for path in ("https://example.invalid/", "/v1/%252e%252e/users", "/v3/mods?api_key=x"):
            self.invoke("get", path, code=64)
        if WINDOWS:
            self.assertEqual(self.server.paths, [])

    @unittest.skipUnless(WINDOWS, "Windows loopback fixture")
    def test_check_never_returns_account_or_key(self):
        self.server.reply = 200, json.dumps(dict(name="private-user", email="private-mail",
                                                 key=SAMPLE, is_premium=False))
        for args in (("check",), ("get", "/v1/users/validate.json?x=1")):
            out, err = self.invoke(*args)
            self.assertEqual(out, CHECK)
            self.assertEqual(err, b"RATE_DAILY=42\n")
        self.server.reply = 401, SAMPLE
        self.assertEqual(self.invoke("check", code=3)[0], b"NEXUS_KEY=rejected\n")

    @unittest.skipUnless(WINDOWS, "Windows loopback fixture")
    def test_get_and_error_boundaries(self):
        path = "/v3/example.json?filter=two%20words"
        self.server.reply = 200, '[{"id":42}]'
        self.assertEqual(self.invoke("get", path), (b'[{"id":42}]\n', b"RATE_DAILY=42\n"))
        self.server.reply = 302, SAMPLE
        self.assertEqual(self.invoke("get", path, code=1)[0], b"")
        self.assertEqual(self.server.paths, [path, path])
        escaped = quote(SAMPLE, safe="")
        for body in ('{"key":"private-user"}', 'invalid ' + SAMPLE, json.dumps([SAMPLE.swapcase()]),
                     json.dumps([SAMPLE]).replace("/", r"\u002f"),
                     json.dumps([escaped]), json.dumps([quote(escaped, safe="")]),
                     json.dumps([base64.b64encode(SAMPLE.encode()).decode()])):
            self.server.reply = 200, body
            self.assertEqual(self.invoke("get", path, code=1)[0], b"")
