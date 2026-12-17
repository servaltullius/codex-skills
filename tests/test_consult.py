"""Exercise Windows consultation with an isolated fake Claude executable."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from uuid import UUID


SOURCE = (
    Path(__file__).resolve().parents[1]
    / "templates/windows-team/skills/codex-team/scripts/consult.ps1"
)
PWSH = shutil.which("pwsh")
BRIEF = "검증 자료 한 줄\n두 번째 줄"
RESULT = "검토 결과"
MODE = "bypassPermissions"

FAKE_CLAUDE = """
$record = @{ Args = $args; Input = ($input -join "`n"); Cwd = (Get-Location).Path }
$record | ConvertTo-Json -Compress | Set-Content -LiteralPath $env:TEST_CONSULT_RECORD -Encoding utf8
$global:LASTEXITCODE = [int]$env:TEST_CONSULT_EXIT
if ('--output-format' -notin $args) {
    $env:TEST_CONSULT_REPLY
    return
}
if ($env:TEST_CONSULT_EMPTY -eq '1') { return }
$sessionOption = if ('--resume' -in $args) { '--resume' } else { '--session-id' }
$sessionId = $args[[array]::IndexOf($args, $sessionOption) + 1]
$overrides = ConvertFrom-Json -AsHashtable -InputObject $env:TEST_CONSULT_OVERRIDES
$init = @{type='system'; subtype='init'; session_id=$sessionId; permissionMode='bypassPermissions';
    model='claude-opus-5-5'; tools=@('Bash','Read','Edit','Write','Grep','Glob')}
$assistant = @{type='assistant'; session_id=$sessionId; message=@{content=@(
    @{type='tool_use'; name='Read'; id='read-1'; input=@{file_path='fixture.txt'}},
    @{type='tool_use'; name='Glob'; id='glob-1'; input=@{pattern='*.txt'}}
)}}
$result = @{type='result'; subtype='success'; is_error=$false; session_id=$sessionId;
    result=$env:TEST_CONSULT_REPLY}
foreach ($event in @($init, $assistant, $result)) {
    if ($event.type -eq 'result' -and $env:TEST_CONSULT_SKIP_RESULT -eq '1') { continue }
    foreach ($key in $overrides[$event.type].Keys) {
        $event[$key] = $overrides[$event.type][$key]
    }
    $event | ConvertTo-Json -Depth 6 -Compress
}
"""

RUN_CONSULT = """
# The fake is the only executable reachable through PATH in this process.
$ErrorActionPreference = 'Stop'
$fake = (Get-Command claude.ps1 -CommandType ExternalScript).Source
if ($fake -ne $env:TEST_CONSULT_FAKE) { throw 'Wrong Claude executable' }
$options = ConvertFrom-Json -AsHashtable -InputObject $env:TEST_CONSULT_OPTIONS
$env:TEST_CONSULT_BRIEF -split "`n" | & $env:TEST_CONSULT_SCRIPT @options | ConvertTo-Json -Compress
"""


@unittest.skipUnless(os.name == "nt" and PWSH, "Windows consultation with PowerShell 7.3+")
class Consult(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        version = subprocess.check_output(
            [PWSH, "-NoProfile", "-Command",
             '"{0}.{1}" -f $PSVersionTable.PSVersion.Major,$PSVersionTable.PSVersion.Minor'],
            text=True,
            timeout=20,
        )
        if tuple(map(int, version.strip().split("."))) < (7, 3):
            raise unittest.SkipTest("PowerShell 7.3+ required")

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="codex consult ")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.project = self.root / "감독 프로젝트"
        self.project.mkdir()
        self.script = self.root / "skills/codex-team/scripts/consult.ps1"
        self.script.parent.mkdir(parents=True)
        shutil.copyfile(SOURCE, self.script)
        self.fake = self.root / "claude.ps1"
        self.fake.write_text(FAKE_CLAUDE, encoding="utf-8")
        self.record = self.root / "invocation.json"

    def consult(self, reply=RESULT, expected_failure=False, exit_code=0,
                empty=False, skip_result=False, overrides=None, **options):
        self.record.unlink(missing_ok=True)
        result = subprocess.run(
            [PWSH, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-Command", RUN_CONSULT],
            cwd=self.root,
            env={
                **os.environ,
                "PATH": str(self.root),
                "TEMP": str(self.root),
                "TMP": str(self.root),
                "TEST_CONSULT_FAKE": str(self.fake),
                "TEST_CONSULT_SCRIPT": str(self.script),
                "TEST_CONSULT_OPTIONS": json.dumps({"Advisor": "opus", **options}),
                "TEST_CONSULT_BRIEF": BRIEF,
                "TEST_CONSULT_REPLY": reply,
                "TEST_CONSULT_RECORD": str(self.record),
                "TEST_CONSULT_EXIT": str(exit_code),
                "TEST_CONSULT_EMPTY": str(int(empty)),
                "TEST_CONSULT_SKIP_RESULT": str(int(skip_result)),
                "TEST_CONSULT_OVERRIDES": json.dumps(overrides or {}),
            },
            capture_output=True,
            encoding="utf-8",
            timeout=20,
        )
        if expected_failure:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stdout.strip(), "")
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def invocation(self):
        return json.loads(self.record.read_text(encoding="utf-8"))

    def test_legacy_plain_text_and_default_effort(self):
        self.assertEqual(self.consult(reply="일반 자문", Approved=True), "일반 자문")
        args = self.invocation()["Args"]
        self.assertEqual(args[args.index("--effort") + 1], "xhigh")
        self.assertEqual(args[args.index("--permission-mode") + 1], "dontAsk")
        self.assertNotIn("--output-format", args)
        self.assertNotIn("--session-id", args)

    def test_explicit_opus_effort_is_preserved(self):
        for options in ({}, {"Stage": "start", "ProjectRoot": str(self.project)}):
            for effort in ("medium", "high", "xhigh", "XHigh"):
                with self.subTest(options=options, effort=effort):
                    self.consult(Approved=True, Effort=effort, **options)
                    args = self.invocation()["Args"]
                    self.assertEqual(args[args.index("--effort") + 1], effort.lower())

    def test_check_reports_advisor_defaults_without_calling_provider(self):
        (self.root / "agy.exe").touch()  # Only resolved by Get-Command for -Check.
        for options, expected in (
            ({}, "xhigh"),
            ({"Stage": "start"}, "xhigh"),
            ({"Advisor": "neon"}, "medium"),
            ({"Advisor": "neon", "Effort": "high"}, "high"),
        ):
            with self.subTest(options=options):
                result = self.consult(Check=True, **options)
                self.assertEqual(result["Effort"], expected)
                self.assertIs(result["Sent"], False)
                self.assertFalse(self.record.exists())
                if options.get("Advisor") == "neon":
                    self.assertEqual(result["Model"], f"gemini-4-neon-{expected}")

    def test_neon_rejects_opus_only_effort_before_resolving_executable(self):
        error = self.consult(Advisor="neon", Effort="xhigh", Check=True, expected_failure=True)
        self.assertIn("Opus", error)
        self.assertFalse(self.record.exists())

    def assert_review(self, response, stage, review_id):
        self.assertEqual(response["Stage"], stage)
        self.assertEqual(UUID(response["ReviewId"]), UUID(review_id))
        self.assertEqual(response["Result"], RESULT)
        self.assertEqual(response["Mode"], MODE)
        self.assertEqual(response["Model"], "claude-opus-5-5")
        self.assertIn("Write", response["AvailableTools"])
        self.assertCountEqual(response["Tools"], ["Read", "Glob"])

    def assert_invocation(self, session_option, review_id):
        record = self.invocation()
        args = record["Args"]
        self.assertTrue(Path(record["Cwd"]).samefile(self.project))
        self.assertEqual(args[args.index("--effort") + 1], "xhigh")
        self.assertEqual(args[args.index("--permission-mode") + 1], MODE)
        self.assertEqual(args[args.index("--output-format") + 1], "stream-json")
        self.assertIn("--verbose", args)
        self.assertIn("--strict-mcp-config", args)
        self.assertEqual(args[args.index("--setting-sources") + 1], "project,local")
        tools = set(args[args.index("--tools") + 1].split(","))
        self.assertTrue({"Bash", "Read", "Grep", "Edit", "Write"} <= tools)
        self.assertTrue({"Agent", "Task", "Workflow"}.isdisjoint(tools))
        denied = set(args[args.index("--disallowedTools") + 1].split(","))
        self.assertTrue({"Agent", "Task", "Workflow"} <= denied)
        self.assertEqual(UUID(args[args.index(session_option) + 1]), UUID(review_id))
        other_option = "--resume" if session_option == "--session-id" else "--session-id"
        self.assertNotIn(other_option, args)
        self.assertIn(BRIEF, record["Input"])
        self.assertTrue(all("검증 자료" not in arg for arg in args))

    def test_start_creates_fresh_full_access_session_in_project(self):
        start = {"Stage": "start", "ProjectRoot": str(self.project), "Approved": True}
        first = self.consult(**start)
        self.assert_review(first, "start", first["ReviewId"])
        self.assert_invocation("--session-id", first["ReviewId"])

        second = self.consult(**start)
        self.assertNotEqual(UUID(first["ReviewId"]), UUID(second["ReviewId"]))

    def test_progress_and_final_resume_session_returned_at_start(self):
        shared = {"ProjectRoot": str(self.project), "Approved": True}
        start = self.consult(Stage="start", **shared)
        for stage in ("progress", "final"):
            with self.subTest(stage=stage):
                response = self.consult(Stage=stage, ReviewId=start["ReviewId"], **shared)
                self.assert_review(response, stage, start["ReviewId"])
                self.assert_invocation("--resume", start["ReviewId"])

    def test_invalid_stage_inputs_never_invoke_claude(self):
        blocked = self.project / "trials"
        blocked.mkdir()
        for options in (
            {"Stage": "start", "ProjectRoot": str(blocked)},
            {"Stage": "start", "ProjectRoot": str(Path.home()) + os.sep},
            {"Stage": "start", "ProjectRoot": str(Path.home().parent)},
            {"Stage": "start", "ProjectRoot": self.project.name},
            {"Stage": "start", "ProjectRoot": str(self.project.anchor)},
            {"Stage": "start"},
            {"Stage": "start", "ProjectRoot": str(self.project / "missing")},
            {"Stage": "start", "ProjectRoot": str(self.fake)},
            {"Stage": "progress", "ProjectRoot": str(self.project)},
            {"Stage": "final", "ProjectRoot": str(self.project), "ReviewId": "invalid"},
        ):
            with self.subTest(options=options):
                self.consult(Approved=True, expected_failure=True, **options)
                self.assertFalse(self.record.exists())

    def test_neon_rejects_stage_before_resolving_executable(self):
        error = self.consult(Advisor="neon", Stage="start", ProjectRoot=str(self.project),
                             Approved=True, expected_failure=True)
        self.assertIn("Opus", error)
        self.assertFalse(self.record.exists())

    def test_no_approval_or_check_never_invokes_claude(self):
        start = {"Stage": "start", "ProjectRoot": str(self.project)}
        self.assertIs(self.consult(**start)["Sent"], False)
        self.assertFalse(self.record.exists())

        (self.root / "auto-consult.txt").write_text("opus neon\n", encoding="utf-8")
        self.assertIs(self.consult(**start)["Sent"], False)
        self.assertFalse(self.record.exists())
        access = self.root / "opus-full-access.txt"
        access.write_text("enabled\n", encoding="utf-8")
        response = self.consult(**start)
        self.assert_review(response, "start", response["ReviewId"])
        self.assert_invocation("--session-id", response["ReviewId"])

        self.assertIs(self.consult(Check=True, Approved=True, **start)["Sent"], False)
        self.assertFalse(self.record.exists())

    def test_stage_rejects_invalid_streams_and_exit_status(self):
        for fixture in (
            {"empty": True},
            {"skip_result": True},
            {"overrides": {"system": {"permissionMode": "default"}}},
            {"overrides": {"system": {"model": "other"}}},
            {"overrides": {"system": {"tools": ["Bash", "Read", "Edit", "Workflow"]}}},
            {"overrides": {"system": {"tools": ["Bash", "Read", "Edit", "mcp__example"]}}},
            {"overrides": {"system": {"tools": ["Read"]}}},
            {"overrides": {"result": {"session_id": "ddeadabd-6924-4297-9ee5-a98864365063"}}},
            {"overrides": {"result": {"subtype": "error_during_execution", "is_error": True}}},
            {"overrides": {"result": {"is_error": True}}},
            {"overrides": {"result": {"result": "  "}}},
            {"exit_code": 1},
        ):
            with self.subTest(fixture=fixture):
                self.consult(Stage="start", ProjectRoot=str(self.project), Approved=True,
                             expected_failure=True, **fixture)
                self.assertTrue(self.record.exists())


if __name__ == "__main__":
    unittest.main()
