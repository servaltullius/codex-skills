"""Exercise the Codex hook scripts as Codex runs them: JSON on stdin, JSON on stdout."""
from pathlib import Path
import json
import re
import subprocess
import sys
import tempfile
import time
import unittest

HOOKS = Path(__file__).resolve().parents[1] / "scripts/hooks"


def run_hook(name, event):
    raw = event if isinstance(event, (bytes, str)) else json.dumps(event, ensure_ascii=False)
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    result = subprocess.run(
        [sys.executable, "-I", str(HOOKS / name)],
        input=raw,
        capture_output=True,
        check=True,
        timeout=60,
    )
    return json.loads(result.stdout.decode("utf-8"))


def stop_event(message, **extra):
    event = {
        "hook_event_name": "Stop",
        "session_id": "s",
        "turn_id": "t",
        "cwd": ".",
        "model": "m",
        "permission_mode": "default",
        "transcript_path": None,
        "stop_hook_active": False,
        "last_assistant_message": message,
    }
    event.update(extra)
    return event


def user_line(text):
    """A user message as current Codex writes it to the rollout."""
    return {
        "type": "event_msg",
        "payload": {
            "type": "item_completed",
            "thread_id": "th",
            "turn_id": "t",
            "item": {"type": "UserMessage", "id": "u", "content": [{"type": "text", "text": text, "text_elements": []}]},
        },
    }


def legacy_user_line(text):
    return {"type": "event_msg", "payload": {"type": "user_message", "message": text}}


def bash_event(command, tool_name="Bash"):
    return {
        "hook_event_name": "PreToolUse",
        "session_id": "s",
        "turn_id": "t",
        "cwd": ".",
        "model": "m",
        "permission_mode": "default",
        "transcript_path": None,
        "tool_name": tool_name,
        "tool_use_id": "u",
        "tool_input": {"command": command},
    }


class TestLanguageGuard(unittest.TestCase):
    def run_with_transcript(self, lines, answer, filler_bytes=0):
        with tempfile.TemporaryDirectory() as folder:
            transcript = Path(folder) / "rollout.jsonl"
            with open(transcript, "w", encoding="utf-8", newline="\n") as handle:
                for line in lines:
                    handle.write((line if isinstance(line, str) else json.dumps(line, ensure_ascii=False)) + "\n")
                filler = json.dumps({"type": "response_item", "payload": {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "x" * 4000}]}})
                for _ in range(filler_bytes // len(filler) + (1 if filler_bytes else 0)):
                    handle.write(filler + "\n")
            return run_hook("language_guard.py", stop_event(answer, transcript_path=str(transcript)))

    def test_blocks_chinese_prose_once(self):
        out = run_hook("language_guard.py", stop_event("측정 결과입니다. 我把游戏原始函数放进了隔离的模拟器."))
        self.assertEqual(out["decision"], "block")
        self.assertIn("한국어로 다시", out["reason"])
        self.assertIn("我把游戏原始函数放进了隔离的模拟器", out["reason"])

    def test_allows_when_already_continued(self):
        self.assertEqual(run_hook("language_guard.py", stop_event("第一次", stop_hook_active=True)), {})

    def test_rechecks_bare_continuations_once(self):
        for request, answer in [
            ("네 진행해주세요", "목표까지 32초가 남았습니다. 다음은 초기화를 분석하는 게 좋겠습니다."),
            ("계속 진행해 줘요", "### 다음 목표\n두 번째 환경에서도 검증할 예정입니다."),
            ("진행합시다", "이어서 진행할까요?"),
            ("다음 작업 진행", "**다음 작업은** 원자료 확인을 권장합니다."),
        ]:
            with self.subTest(request=request):
                out = self.run_with_transcript([user_line(request)], answer)
                self.assertEqual(out["decision"], "block")
                self.assertIn("추가 승인이 아닙니다", out["reason"])
                self.assertNotIn(answer, out["reason"])

    def test_no_continuation_on_stale_or_ambiguous_input(self):
        answer = "다음 단계는 실기기 검증을 추천합니다."
        stale = user_line("진행해줘")
        stale["payload"]["turn_id"] = "old"
        for lines in ([stale], [legacy_user_line("진행해줘")], [], [user_line("조사만 진행해줘")],
                      [user_line("진행해주세요"), user_line("일단 중단")], [user_line("방법만 추천해줘")]):
            self.assertEqual(self.run_with_transcript(lines, answer), {})

    def test_respects_boundaries_and_completion(self):
        for answer in ("테스트를 완료했습니다.", "목표를 달성했습니다. 다음 단계는 문서화를 추천합니다.",
                       "다음 작업은 배포를 권장합니다.", "### 다음 단계\n사용자 선택이 필요합니다.",
                       "다음 단계는 검증을 추천합니다. 권한이 없습니다.", "다음 작업은 보류합니다.",
                       "다음 단계는 검증을 추천합니다. 요청 범위 밖입니다.", "~~~\n### 다음 작업\n~~~"):
            with self.subTest(answer=answer):
                self.assertEqual(self.run_with_transcript([user_line("진행해주세요")], answer), {})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "session.jsonl"
            path.write_text(json.dumps(user_line("진행해줘")), encoding="utf-8")
            for override in ({"stop_hook_active": True}, {"agent_id": "child"}, {"turn_id": None}):
                event = stop_event("계속 진행할까요?", transcript_path=str(path), **override)
                self.assertEqual(run_hook("language_guard.py", event), {})

    def test_allows_korean_short_hanja_and_japanese(self):
        self.assertEqual(run_hook("language_guard.py", stop_event("한국어로만 답합니다. 漢字 두 글자는 허용합니다.")), {})
        self.assertEqual(run_hook("language_guard.py", stop_event("日本語の説明です。設定を確認しました。")), {})
        self.assertEqual(run_hook("language_guard.py", stop_event("")), {})
        self.assertEqual(run_hook("language_guard.py", stop_event(None)), {})

    def test_ignores_code_and_urls(self):
        message = (
            "파일 이름은 `我把游戏.txt`입니다.\n```\nprint('第一次試驗')\n```\n~~~\n第一次試驗發現\n~~~\n"
            "    indented = '第一次試驗'\nhttps://example.com/第一次試驗"
        )
        self.assertEqual(run_hook("language_guard.py", stop_event(message)), {})

    def test_allows_when_user_wrote_chinese(self):
        out = self.run_with_transcript([user_line("이 문장 뜻 알려 줘: 我把游戏原始函数")], "我把游戏原始函数 는 이런 뜻입니다.")
        self.assertEqual(out, {})

    def test_allows_when_user_asked_for_chinese(self):
        for request in ("이 문장을 중국어로 바꿔 줘", "한자로 적어 줘", "Translate this", "번역해 줘", "일본어로 써 줘"):
            with self.subTest(request=request):
                self.assertEqual(self.run_with_transcript([user_line(request)], "我把游戏原始函数"), {})

    def test_reads_legacy_rollouts(self):
        self.assertEqual(self.run_with_transcript([legacy_user_line("번역해 줘")], "我把游戏原始函数"), {})

    def test_uses_latest_user_message_only(self):
        lines = [user_line("이 문장 번역해 줘: 第一次試驗"), user_line("로딩 시간을 재 줘")]
        out = self.run_with_transcript(lines, "第一次試驗發現 로딩 시간은 50초입니다.")
        self.assertEqual(out["decision"], "block")

    def test_finds_user_message_far_back(self):
        out = self.run_with_transcript([user_line("번역해 줘")], "我把游戏原始函数", filler_bytes=6 * 1024 * 1024)
        self.assertEqual(out, {})

    def test_survives_odd_transcripts(self):
        lines = ['["UserMessage"]', '"UserMessage"', "{broken UserMessage", user_line("로딩 시간을 재 줘")]
        self.assertEqual(self.run_with_transcript(lines, "第一次試驗發現")["decision"], "block")
        lines = [user_line("로딩 시간을 재 줘"), '["UserMessage"]', '"user_message"']
        self.assertEqual(self.run_with_transcript(lines, "第一次試驗發現")["decision"], "block")
        for path in ("Z:/missing/rollout.jsonl", "bad\u0000path", 5):
            with self.subTest(path=path):
                self.assertEqual(run_hook("language_guard.py", stop_event("第一次試驗發現", transcript_path=path))["decision"], "block")

    def test_bad_input_allows(self):
        self.assertEqual(run_hook("language_guard.py", b""), {})
        self.assertEqual(run_hook("language_guard.py", b"not json"), {})
        self.assertEqual(run_hook("language_guard.py", b"[1, 2]"), {})


class TestPublishGate(unittest.TestCase):
    DENIED = [
        "gh release create v1.2.0 dist/a.zip --notes x",
        "gh release upload v1.2.0 a.zip",
        "gh -R a/b release create v1",
        "gh --repo a/b pr create --fill",
        "gh repo create servaltullius/x --public",
        "gh repo edit servaltullius/x --visibility public --accept-visibility-change-consequences",
        "gh repo delete servaltullius/x --yes",
        "gh repo fork a/b",
        "gh gist create notes.md --public",
        "gh issue create --repo a/b --title t --body b",
        "gh pr comment 5 --body hi",
        "gh pr merge 5 --squash",
        "gh workflow run release.yml",
        "gh api repos/a/b/issues -f title=t",
        "gh api -X POST repos/a/b/releases",
        "gh api -XPOST repos/a/b/releases",
        "gh api -XDELETE repos/a/b",
        "gh api --method=DELETE repos/a/b/git/refs/tags/v1",
        "gh api graphql -f query='mutation { addStar(input: {starrableId: \"x\"}) { clientMutationId } }'",
        "gh api repos/a/b/releases \\\n -f tag_name=v1",
        "gh.exe release create v1",
        '& "C:\\Program Files\\GitHub CLI\\gh.exe" release create v1',
        'bash -c "gh release create v1 --notes x"',
        'pwsh -Command "git push --tags"',
        "cmd /c gh release create v1",
        "wsl gh pr create --fill",
        'iex "gh release create v1"',
        "git push --tags",
        "git -C repo push origin --follow-tags",
        "git push --force origin main",
        "git push \\\n --force origin main",
        "git push `\r\n --force origin main",
        "git push --force-with-lease origin main",
        "git push -f origin main",
        "git push origin --delete old-branch",
        "git push --prune origin",
        "git push origin :refs/tags/v1",
        "git push origin +main",
        "git push origin refs/tags/v1.2.3",
        "git push origin tag v1",
        "git push origin v1.2.0",
        "git tag release-candidate && git push origin release-candidate",
        "pwsh -File nexus-api.ps1 run -- python publish_nexus.py --publish",
        "curl -X POST https://api.nexusmods.com/v3/files -H apikey:x",
        "curl -F file=@a.zip https://api.nexusmods.com/v3/uploads",
        "Invoke-RestMethod -Method Post -Uri https://api.nexusmods.com/v3/files",
        "git status; gh release create v1 --notes x",
        "cd repo && git push --tags",
    ]
    ALLOWED = [
        "git push origin main",
        "git push -u origin feature",
        "git push --set-upstream origin feature-diff",
        "git push -n origin dev-fix",
        "git push --dry-run origin HEAD:main",
        "git -C repo push origin df",
        "git checkout -b push-fix",
        "git branch -D push-docs",
        "git diff main..fix/push-defaults",
        "git add docs/push-guide",
        'git commit -m "fix push --tags handling"',
        "git status",
        "gh release view v1.2.0",
        "gh release list -R a/b",
        "gh issue list --repo a/b",
        "gh pr view 5",
        "gh api repos/a/b/releases",
        "gh api -X GET search/issues -f q=hooks",
        "gh api graphql -f query='query { viewer { login } }'",
        "gh repo view a/b",
        "gh repo create servaltullius/x --private",
        'rg -n "gh release create" docs',
        'grep -r "gh pr create" .',
        'echo "run gh release create later"',
        "curl https://api.nexusmods.com/v1/games/skyrimspecialedition/mods/1.json",
        'curl -H "apikey: x" https://api.nexusmods.com/v1/users/validate.json',
        "python publish_nexus.py --dry-run",
        "python publish_nexus.py --publish-dry-run",
        "winget install gh",
    ]

    def reason(self, command):
        return run_hook("publish_gate.py", bash_event(command))["hookSpecificOutput"]["permissionDecisionReason"]

    def marker(self, command):
        return re.search(r"CODEX_PUBLISH_REVIEWED=([0-9a-f]{12})", self.reason(command)).group(1)

    def test_denies_publishing_commands(self):
        for command in self.DENIED:
            with self.subTest(command=command):
                specific = run_hook("publish_gate.py", bash_event(command))["hookSpecificOutput"]
                self.assertEqual(specific["hookEventName"], "PreToolUse")
                self.assertEqual(specific["permissionDecision"], "deny")
                self.assertIn("CODEX_PUBLISH_REVIEWED=", specific["permissionDecisionReason"])

    def test_allows_ordinary_commands(self):
        for command in self.ALLOWED:
            with self.subTest(command=command):
                self.assertEqual(run_hook("publish_gate.py", bash_event(command)), {})

    def test_review_marker_is_bound_to_the_command(self):
        command = "gh release create v1 --notes x"
        token = self.marker(command)
        self.assertEqual(run_hook("publish_gate.py", bash_event(f"CODEX_PUBLISH_REVIEWED={token} {command}")), {})
        self.assertEqual(run_hook("publish_gate.py", bash_event(f"$env:CODEX_PUBLISH_REVIEWED='{token}'; {command}")), {})
        for forged in ("1", "0" * 12, token[::-1]):
            with self.subTest(marker=forged):
                out = run_hook("publish_gate.py", bash_event(f"CODEX_PUBLISH_REVIEWED={forged} {command}"))
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        changed = run_hook("publish_gate.py", bash_event(f"CODEX_PUBLISH_REVIEWED={token} gh release create v2 --notes x"))
        self.assertEqual(changed["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_names_every_matched_category(self):
        reason = self.reason("git push --tags && gh release create v1 --notes x")
        self.assertIn("GitHub 릴리스", reason)
        self.assertIn("태그·강제·삭제 푸시", reason)

    def test_accepts_argv_commands_and_ignores_other_tools(self):
        event = bash_event(["gh", "release", "create", "v1"])
        self.assertEqual(run_hook("publish_gate.py", event)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(run_hook("publish_gate.py", bash_event("gh release create v1", tool_name="apply_patch")), {})

    def test_long_commands_finish_quickly(self):
        start = time.monotonic()
        self.assertEqual(run_hook("publish_gate.py", bash_event("git " * 20000)), {})
        self.assertEqual(run_hook("publish_gate.py", bash_event("echo " + "a" * 200000)), {})
        self.assertLess(time.monotonic() - start, 8)

    def test_bad_input_allows(self):
        self.assertEqual(run_hook("publish_gate.py", b""), {})
        self.assertEqual(run_hook("publish_gate.py", b"not json"), {})
        self.assertEqual(run_hook("publish_gate.py", {"tool_name": "Bash", "tool_input": 5}), {})
        unclosed = run_hook("publish_gate.py", bash_event('gh release create "unclosed'))
        self.assertEqual(unclosed["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
