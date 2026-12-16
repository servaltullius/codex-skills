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


class TestContextModeGate(unittest.TestCase):
    def call(self, name, **data):
        event = bash_event("", name)
        event["tool_input"] = data
        return run_hook("publish_gate.py", event)

    def denied(self, name, **data):
        specific = self.call(name, **data)["hookSpecificOutput"]
        self.assertEqual(specific["hookEventName"], "PreToolUse")
        self.assertEqual(specific["permissionDecision"], "deny")
        return specific["permissionDecisionReason"]

    def token(self, name, **data):
        return re.search(r"CODEX_PUBLISH_REVIEWED=([0-9a-f]{12})", self.denied(name, **data))[1]

    def test_exact_tool_names_and_suffixes(self):
        for prefix in ("", "mcp__context_mode__", "mcp__context-mode__", "mcp__plugin_context-mode_context-mode__"):
            with self.subTest(prefix=prefix):
                self.denied(prefix + "ctx_execute", code="git push --tags")
                self.denied(prefix + "ctx_batch", commands=["git push --tags"], queries=["status"])
        for name in ("ctx_search", "ctx_index", "ctx_stats", "ctx_doctor", "apply_patch",
                     "mcp__ctx_execute_file", "x_ctx_batch", "myctx_execute", "mcp__Bash", "ctx_batch_extra"):
            with self.subTest(name=name):
                self.assertEqual(self.call(name, code="git push --tags", commands=["git push --tags"]), {})

    def test_shell_languages_and_wrappers(self):
        for lang in ("shell", "bash", "sh", "zsh", "dash", "ksh", "fish", "powershell", "pwsh", "cmd", "", " PwSh "):
            with self.subTest(lang=lang):
                self.denied("ctx_execute", language=lang, code='pwsh -Command "git push --tags"')
        self.assertEqual(self.call("ctx_execute", language="shell", code='echo "gh release create v1"',
                                   file="git push --tags", intent="gh pr create"), {})

    def test_bash_cases_apply_to_both_tools(self):
        for name, data in (("ctx_batch", dict(commands=TestPublishGate.ALLOWED)),
                           ("ctx_execute", dict(code="\n".join(TestPublishGate.ALLOWED)))):
            self.assertEqual(self.call(name, **data), {})
        for name, data in (("ctx_batch", dict(commands=TestPublishGate.DENIED)),
                           ("ctx_execute", dict(language="powershell", code="\n".join(TestPublishGate.DENIED)))):
            reason = self.denied(name, **data)
            for label in ("GitHub 릴리스", "공개 범위·삭제·포크", "공개 gist", "이슈·PR 게시",
                          "워크플로 실행", "GitHub API 쓰기", "태그·강제·삭제 푸시", "Nexus Mods 게시"):
                self.assertEqual(reason.count(label), 1, (name, label))

    def test_batch_uses_all_commands_and_ignores_queries(self):
        commands = ["git tag nightly", {"command": "git push origin nightly"}, "gh release create nightly"]
        reason = self.denied("ctx_batch", commands=commands)
        self.assertIn("태그·강제·삭제 푸시", reason)
        self.assertIn("GitHub 릴리스", reason)
        token = self.token("ctx_batch", commands=commands)
        self.assertEqual(self.call("ctx_batch", commands=["git status"], queries=["git push --tags"]), {})
        self.denied("ctx_batch", commands=commands, queries=[f"CODEX_PUBLISH_REVIEWED={token}"])
        marked = [commands[0], {"command": f"$env:CODEX_PUBLISH_REVIEWED='{token}'; git push origin nightly"}, commands[2]]
        self.assertEqual(self.call("ctx_batch", commands=marked, queries=["other"]), {})
        for changed in (marked[::-1], marked[1:], ["git status", *marked[1:]], [*marked, "git status"],
                        [marked[0], marked[1], "gh release create v2"]):
            with self.subTest(commands=changed):
                self.denied("ctx_batch", commands=changed)
        self.assertNotEqual(self.token("ctx_batch", commands=["git status", "git push --tags"]),
                            self.token("ctx_batch", commands=["git status\ngit push --tags"]))

    def test_script_literals_and_process_arguments(self):
        for lang, code, label in [
            ("python", 'subprocess.run(["gh","release","create","v1"])', "릴리스"),
            ("python", 'subprocess.run(["gh",\n # command\n "release","create",tag])', "릴리스"),
            ("python", "subprocess.Popen(('gh', '-R', 'a/b',\n 'pr', 'create'))", "이슈·PR"),
            ("python", 'os.system("git push --tags")', "푸시"),
            ("javascript", 'execSync("gh pr create --fill")', "이슈·PR"),
            ("typescript", 'spawn("git", ["push","--force","origin","main"])', "푸시"),
            ("javascript", "execSync(`gh release upload v1 archive.zip`)", "릴리스"),
            ("ruby", "system('git', 'push', '--mirror')", "푸시"),
            ("perl", 'system "gh", "api", "-XPOST", "/repos/a/b/releases";', "API 쓰기"),
            ("php", "shell_exec('python publish_nexus.py --publish');", "Nexus Mods"),
            ("python", "args = ['python', 'publish_nexus.py', '--publish']", "Nexus Mods"),
            ("other", 'cmd = "gh workflow run build.yml"', "워크플로"),
            ("other", "python publish_nexus.py --publish", "Nexus Mods"),
        ]:
            with self.subTest(lang=lang, code=code):
                self.assertIn(label, self.denied("ctx_execute", language=lang, code=code))

    def test_nexus_write_requests(self):
        url = "https://api.nexusmods.com/v3/files"
        for code in (
            f'requests.post("{url}", json=data)', f'httpx.put(\n "{url}",\n data=data)',
            f'fetch("{url}", {{\n method: "PATCH"\n}})', f'axios.delete("{url}")',
            f'requests.request("DELETE", "{url}")', f'urllib.request.Request("{url}", method="PUT")',
            f'const url = "{url}"; fetch(url, {{"method":"post"}})',
            f'subprocess.run(["curl","-X","PATCH","{url}"])',
            f'subprocess.run(["curl","--request=PATCH","{url}"])',
            f'Net::HTTP::Post.new(URI("{url}"))',
        ):
            with self.subTest(code=code):
                self.assertIn("Nexus Mods", self.denied("ctx_execute", language="python", code=code))

    def test_read_only_and_unrelated_writes(self):
        for code in (
            'requests.get("https://api.nexusmods.com/v1/files")\nrequests.post("https://example.com")',
            'url = "https://api.nexusmods.com/v1"\nrequests.get(url)\nurl = "https://example.org/"\nrequests.post(url)',
            'fetch("https://api.nexusmods.com/v1/files", {method:"GET"})',
            'requests.post("https://api.nexusmods.com.example.org/")',
            'subprocess.run(["gh", "release", "view", "v1"]); os.system("git status")',
            'execSync("gh api -X GET search/issues -f q=hooks")',
            'spawn("git", ["push", "origin", "main"])',
            'cmd = "python publish_nexus.py --publish-dry-run"',
        ):
            with self.subTest(code=code):
                self.assertEqual(self.call("ctx_execute", code=code, language="javascript"), {})

    def test_execute_review_covers_the_entire_code(self):
        for lang, code, marker in (
            ("shell", "git push --tags", "CODEX_PUBLISH_REVIEWED={} "),
            ("powershell", "git push --tags", "$env:CODEX_PUBLISH_REVIEWED='{}'; "),
            ("python", 'os.system("gh release create v1")\nprint(1)', "# CODEX_PUBLISH_REVIEWED={}\r\n"),
            ("javascript", 'execSync("git push --tags")', "// CODEX_PUBLISH_REVIEWED={}\n"),
        ):
            with self.subTest(lang=lang):
                token = self.token("ctx_execute", code=code, language=lang)
                marked = marker.format(token) + code
                self.assertEqual(self.call("ctx_execute", language=lang, code=marked), {})
                for changed in (marked + "\necho changed", marker.format("0" * 12) + code,
                                marker.format(token + "x") + code):
                    self.denied("ctx_execute", language=lang, code=changed)

    def test_script_labels_and_changes_inside_strings(self):
        code = 'os.system("git push --tags")\nargs = ["gh", "pr", "create"]\nprint("a b")'
        reason = self.denied("ctx_execute", language="python", code=code)
        self.assertIn("태그·강제·삭제 푸시", reason)
        self.assertIn("이슈·PR 게시", reason)
        token = self.token("ctx_execute", language="python", code=code)
        changed = f"# CODEX_PUBLISH_REVIEWED={token}\n" + code.replace("a b", "a  b")
        self.denied("ctx_execute", language="python", code=changed)

    def test_executable_names_and_unknown_languages(self):
        for lang in ("bash.exe", "sh.exe", "C:/Windows/system32/bash.exe", r" C:\Tools\PwSH.CMD ", "BASH.BAT"):
            with self.subTest(lang=lang):
                self.denied("ctx_execute", language=lang, code="cd . && gh release create v1.0.0")
        code = 'cd . && gh release create v1.0.0\nrun(["git","push","--tags"])'
        reason = self.denied("ctx_execute", language="custom-runtime", code=code)
        self.assertIn("GitHub 릴리스", reason)
        self.assertIn("태그·강제·삭제 푸시", reason)
        self.assertEqual(self.call("ctx_execute", language="other", code="git status"), {})

    def test_comment_rules_follow_the_language(self):
        for lang, code in [
            ("python", 'n = 7 // 2; os.system("gh release create v1.0.0")'),
            ("rb", 'n = x // y; system("git push --tags")'),
            ("perl", '$n = $x // 2; system("git push --tags")'),
            ("js", 'class A { #p = 1; m() { execSync("gh release create v1") } }'),
            ("typescript", """/* don't */ execSync("gh release create v1"); /* it's */"""),
            ("node", 'spawn("git", /* args */ ["push", "--tags"])'),
            ("php", '/* " */ system("git push --tags");'),
        ]:
            with self.subTest(lang=lang):
                self.denied("ctx_execute", language=lang, code=code)
        for lang, code in [
            ("py", '# os.system("git push --tags")\nprint(1)'),
            ("javascript", '#!/usr/bin/node "git push --tags"\n// execSync("gh pr create")'),
            ("ts", '/* first\nexecSync("git push --tags");\n*/ console.log(1)'),
            ("bun", '/* fetch("https://api.nexusmods.com/", {method:"POST"}) */'),
            ("php", '# system("git push --tags");'),
        ]:
            with self.subTest(lang=lang):
                self.assertEqual(self.call("ctx_execute", language=lang, code=code), {})

    def test_script_argument_prefixes_and_variables(self):
        for args in (
            '["git", "push", "origin", f"+{b}"]',
            '[r"git", b"push", remote, "v1.0.0"]',
            '["git", "push", remote, "v1.0.0"]',
            '["git", "push", cfg.remote.name, RF"+{branch}"]',
            '["gh", "-R", cfg.repo, "release", "create", tag]',
        ):
            with self.subTest(args=args):
                self.denied("ctx_execute", language="python", code=f"subprocess.run({args})")
        self.assertEqual(self.call("ctx_execute", language="py", code='run(["git","push",cfg.remote,"main"])'), {})

    def test_argv_text_arguments_and_wrappers(self):
        for code in ('subprocess.run(["rg", "gh pr create", "."])',
                     'subprocess.run(["echo", "git push --tags"])',
                     'subprocess.run(["rg", "gh pr create", path, "."])'):
            with self.subTest(code=code):
                self.assertEqual(self.call("ctx_execute", language="python", code=code), {})
        for code in ('subprocess.run(["bash", "-c", "gh release create v1"])',
                     'subprocess.run(["pwsh", "-Command", "git push --tags"])',
                     'os.system("git push --tags")'):
            with self.subTest(code=code):
                self.denied("ctx_execute", language="python", code=code)

    def test_compact_marker_boundaries(self):
        cmd = "gh release create v1"
        for original, marked in [
            ("X=1;" + cmd, "X=1;CODEX_PUBLISH_REVIEWED={} " + cmd),
            ("X=1; " + cmd, "X=1;CODEX_PUBLISH_REVIEWED={} " + cmd),
            (cmd, "export CODEX_PUBLISH_REVIEWED={}&&" + cmd),
            (cmd, 'export CODEX_PUBLISH_REVIEWED="{}" && ' + cmd),
        ]:
            with self.subTest(marked=marked):
                token = self.token("Bash", command=original)
                self.assertEqual(self.call("Bash", command=marked.format(token)), {})
                self.denied("Bash", command=marked.format(token).replace("v1", "v2"))
        self.assertNotEqual(self.token("Bash", command=cmd + ' --notes "a;b"'),
                            self.token("Bash", command=cmd + ' --notes "a; b"'))
        for prefix in ("MY_", "https://host/", "https://host/?q=", "https://host/a;"):
            with self.subTest(prefix=prefix):
                text = f"echo {prefix}CODEX_PUBLISH_REVIEWED={{}} ; {cmd}"
                token = self.token("Bash", command=text.format("0" * 12))
                self.denied("Bash", command=text.format(token))

    def test_language_specific_marker_example(self):
        for lang in ("python", "py", "ruby", "pl", "C:/Tools/python.exe",
                     "javascript", "js", "node", "typescript", "ts", "deno", "bun"):
            with self.subTest(lang=lang):
                reason = self.denied("ctx_execute", language=lang, code='run("git push --tags")')
                hash_comment = lang in ("python", "py", "ruby", "pl", "C:/Tools/python.exe")
                expected, other = ("#", "//") if hash_comment else ("//", "#")
                self.assertIn(expected + " CODEX_PUBLISH_REVIEWED=", reason)
                self.assertNotIn(other + " CODEX_PUBLISH_REVIEWED=", reason)

    def test_bad_batch_entries_do_not_hide_commands(self):
        bad = [None, "", "   ", 7, [], {"command": False}]
        for commands in (bad + ["git push --tags"], ["git push --tags"] + bad):
            self.denied("ctx_batch", commands=commands)
        commands = ["git push --tags", *bad, {"command": "gh release create v1"}]
        reason = self.denied("ctx_batch", commands=commands)
        self.assertIn("태그·강제·삭제 푸시", reason)
        self.assertIn("GitHub 릴리스", reason)
        token = self.token("ctx_batch", commands=commands)
        commands[0] = f"CODEX_PUBLISH_REVIEWED={token} " + commands[0]
        self.assertEqual(self.call("ctx_batch", commands=commands), {})
        self.denied("ctx_batch", commands=commands[::-1])
        self.assertEqual(self.call("ctx_batch", commands=bad), {})

    def test_malformed_payloads_fail_open(self):
        for name, data in [
            (None, {}), ([], {}), ("ctx_execute", None), ("ctx_batch", "git push --tags"),
            ("ctx_batch", {"commands": "git push --tags"}), ("ctx_batch", {"commands": []}),
            ("ctx_batch", {"commands": [None, {"command": 12}]}), ("ctx_execute", {"code": []}),
            ("ctx_execute", {"language": [], "code": "git push --tags"}), ("ctx_execute", {}),
        ]:
            with self.subTest(data=data):
                self.assertEqual(run_hook("publish_gate.py", {"tool_name": name, "tool_input": data}), {})
        self.assertEqual(run_hook("publish_gate.py", r'{"tool_name":"ctx_execute","tool_input":{"code":"git push --tags\ud800"}}'), {})

    def test_long_script_scans_to_end(self):
        start = time.monotonic()
        self.denied("ctx_execute", language="js", code="/*" + "*" * 210000 + '*/ execSync("git push --tags")')
        for prefix in ('x = "' + r'\"' * 110000 + '"\n', "'arg'," + " " * 210000 + "fn('x')\n",
                       "requests.get('https://api.nexusmods.com/')\n" * 5000, "execSync('" + "git " * 52000 + "')\n"):
            self.denied("ctx_execute", language="python", code=prefix + 'os.system("git push --tags")')
        self.assertLess(time.monotonic() - start, 8)


if __name__ == "__main__":
    unittest.main()
