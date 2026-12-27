import json
import unittest

from scripts.audit_rollout import audit


def item(item_type, **fields):
    return json.dumps({"type": "event_msg", "payload": {
        "turn_id": "a", "type": "item_completed", "item": {"type": item_type, **fields}}})


def command(script, code=0):
    return item("CommandExecution", command=["pwsh", "-Command", script], exit_code=code)


class AuditTests(unittest.TestCase):
    def test_skill_evidence(self):
        counts = audit([
            command("Get-Content ~/.codex/skills/codex-team/SKILL.md"),
            command("foreach($s in 'housecarl','evidence-debug'){Get-Content ~/.agents/skills/$s/SKILL.md -First 9}"),
            command("Get-Content skills/skyrim-devbench/SKILL.md | Select-String lock"),
            command("cat skills/broken/SKILL.md", 1),
            command("Write-Output 'Get-Content skills/ignored/SKILL.md'"),
        ])
        self.assertEqual(dict(counts), {
            "commands": 5, "skill.codex-team.read": 1, "skill.housecarl.limited": 1,
            "skill.evidence-debug.limited": 1, "skill.skyrim-devbench.limited": 1,
            "skill.broken.unconfirmed": 1})

    def test_consult_only_reports_attempts(self):
        call = '$brief | & "$HOME/.codex/skills/codex-team/scripts/consult.ps1" -Advisor opus'
        counts = audit([command(call + " -Check"), command(call, 1),
                        command("@'\n" + call + "\n'@ | Set-Content docs.md"),
                        item("AgentMessage", text=call)])
        self.assertEqual(dict(counts), {"commands": 3, "consult.opus.check": 1, "consult.opus.attempt": 1})

    def test_separate_request_start_and_inferred_profile(self):
        request = json.dumps({"type": "response_item", "payload": {
            "type": "function_call", "name": "spawn_agent", "call_id": "1",
            "arguments": json.dumps({"agent_type": "sol_deep"}),
            "internal_chat_message_metadata_passthrough": {"turn_id": "a"}}})
        self.assertEqual(dict(audit([request])), {"request.sol_deep": 1})
        start = item("SubAgentActivity", id="1", kind="started")
        opaque = item("SubAgentActivity", id="2", kind="started", model="gpt-6.3-astra", reasoning_effort="high")
        self.assertEqual(dict(audit([request, start, start, opaque], "a")),
                         {"request.sol_deep": 1, "started.sol_deep": 1, "profile.gpt-6.3-astra.high": 1})
        self.assertFalse(audit([request, start], "b"))

    def test_active_file(self):
        self.assertEqual(audit(["{"])["incomplete_tail"], 1)
        with self.assertRaisesRegex(ValueError, "line 1"):
            audit(["{\n"])
