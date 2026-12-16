#!/usr/bin/env python3
"""Codex PreToolUse hook that stops public or hard-to-undo publishing commands for review.

Inspect Bash commands, context-mode batches and execution code. For scripts,
look for literal command strings, argument vectors and Nexus HTTP writes without
evaluating the code. The shell scanner joins backslash and PowerShell backtick continuations,
splits the command at `;`, `&&`, `||`, `|` and line breaks, and reads each part as
tokens. It looks at `gh` and `git` only where they run as programs, including inside
`bash -c`, `pwsh -Command`, `cmd /c`, `wsl` and `Invoke-Expression`.

Denied:
- GitHub releases, repository creation as public, visibility changes, deletion,
  archiving, renaming and forks, public gists, issue and pull request writes,
  workflow runs, `gh api` writes and GraphQL mutations;
- `git push` with tags, force, delete, prune or mirror, refspecs starting with `+`
  or `:`, `refs/tags/...`, `tag <name>`, version-like names such as `v1.2.0`, and
  names that the same command created with `git tag`;
- Nexus Mods publishing scripts run with `--publish` and write requests to
  `api.nexusmods.com`.

Ordinary branch pushes, read-only `gh` commands and text that only mentions these
commands (for example in `rg` or `echo`) pass. A denied command can be rerun with the
review marker the reason gives. The hash binds the marker to the reviewed input.
This is a reminder, not proof of approval or a general-purpose interpreter.
"""
import hashlib
import json
import re
import shlex
import sys

CONTINUATION = re.compile(r"(?:\\|`)\r?\n")
SEPARATORS = re.compile(r"&&|\|\||[;|\n]")
MARKER = re.compile(
    r"\b(?:https?|ftp)://\S+|"  # A URL can contain semicolons and assignments.
    r"(?:(?<![^\s;])|(?<=&&))(?:(?:#|//)[ \t]*|export[ \t]+)?(?:\$env:)?"
    r"""CODEX_PUBLISH_REVIEWED[ \t]*=[ \t]*(['"]?)(?P<token>[0-9a-z]+)\1(?=[\s;]|&&|$)[ \t]*(?:;|&&)?""",
    re.I,
)
SHELLS = {"", "shell", "bash", "sh", "zsh", "dash", "ksh", "fish", "powershell", "pwsh", "cmd"}
HASH_LANGUAGES = {"python", "python3", "py", "ruby", "rb", "perl", "pl"}
JS_LANGUAGES = {"javascript", "js", "node", "nodejs", "typescript", "ts", "deno", "bun"}
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
MAX_ARGS = 256
WRAPPERS = (SHELLS - {"", "shell"}) | {"wsl", "iex", "invoke-expression", "start-process"}
GH_VALUE_OPTIONS = {"-R", "--repo", "--hostname"}
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
VERSION_NAME = re.compile(r"v\d+(?:\.\d+)*(?:[-+][0-9A-Za-z.]+)?|\d+\.\d+(?:\.\d+)*(?:[-+][0-9A-Za-z.]+)?")
NEXUS_PUBLISH_FLAG = re.compile(r"--publish(?![\w-])")
NEXUS_METHOD = re.compile(r"""(?:^|\s)(?:-X\s*|--request(?:=|\s+)|-method\s+)['"]?(?:post|put|patch|delete)\b""", re.I)
NEXUS_BODY = re.compile(r"(?:^|\s)(?:-T|--upload-file|-d|--data(?:-[a-z]+)?|-F|--form)(?:\s|=|$)")
NEXUS_HOST = re.compile(r"(?<![\w.-])api\.nexusmods\.com(?![\w.-])", re.I)
HTTP_WRITE = re.compile(
    r"""(?:\.|->|::)\s*(?:post|put|patch|delete)\s*(?:\(|\.new\b)"""
    r"""|(?:\bmethod['"]?\s*(?::|=>?)\s*|\b(?:request|open)\s*\(\s*|CURLOPT_CUSTOMREQUEST\s*,\s*)"""
    r"""['"`](?:post|put|patch|delete)['"`]|\bCURLOPT_POST\b""", re.I
)
# Each alternative consumes either an escape or a non-escape character, never both.
SCRIPT_LITERAL = r"""\\.|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`"""
SCRIPT_TOKEN = re.compile(SCRIPT_LITERAL + r"|[()[\]{};\n]")
BASH_SEPARATOR = re.compile(SCRIPT_LITERAL + r"|;[ \t]*")
HASH_COMMENT = r"#[^\n]*"
JS_COMMENT = r"\A#![^\n]*|//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)"
SCRIPT_COMMENTS = {
    **dict.fromkeys(HASH_LANGUAGES, re.compile(SCRIPT_LITERAL + "|(" + HASH_COMMENT + ")")),
    **dict.fromkeys(JS_LANGUAGES, re.compile(SCRIPT_LITERAL + "|(" + JS_COMMENT + ")")),
    "php": re.compile(SCRIPT_LITERAL + "|(" + HASH_COMMENT + "|" + JS_COMMENT + ")"),
}
ARGV_PREFIX = re.compile(r"(?:\[\s*)?[rRbBuUfF]{0,2}")
ARGV_VARIABLE = re.compile(r"\$?[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")
ASSIGNMENT = re.compile(r"\s*(?:(?:const|let|var)\s+)?\$?(\w+)\s*=(?!=)")

LABELS = {
    "release": "GitHub 릴리스",
    "repo": "저장소 공개 범위·삭제·포크",
    "gist": "공개 gist",
    "issue": "GitHub 이슈·PR 게시",
    "workflow": "GitHub 워크플로 실행",
    "api": "GitHub API 쓰기",
    "push": "태그·강제·삭제 푸시",
    "nexus": "Nexus Mods 게시",
}


def tokens(text):
    lexer = shlex.shlex(text, posix=False)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        raw = list(lexer)
    except ValueError:
        raw = text.split()
    out = []
    for token in raw:
        if len(token) >= 2 and token[0] == token[-1] and token[0] in "'\"":
            token = token[1:-1]
        out.append(token)
    return out


def program(token):
    name = re.split(r"[\\/]", token)[-1].lower()
    for suffix in (".exe", ".cmd", ".bat"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def positionals(args, value_options):
    """Return the non-option arguments, skipping the values of options in value_options."""
    out = []
    skip = False
    for arg in args:
        if skip:
            skip = False
            continue
        if arg in value_options:
            skip = True
            continue
        if arg.startswith("-"):
            continue
        out.append(arg)
    return out


def gh_label(args):
    words = positionals(args, GH_VALUE_OPTIONS)
    if not words:
        return None
    group, action = words[0], (words[1] if len(words) > 1 else "")
    rest = args[args.index(group) + 1 :]
    if group == "release" and action in {"create", "upload", "edit", "delete", "delete-asset"}:
        return LABELS["release"]
    if group == "repo":
        if action == "create" and "--public" in rest:
            return LABELS["repo"]
        if action == "edit" and any(arg.startswith("--visibility") for arg in rest):
            return LABELS["repo"]
        if action in {"delete", "archive", "rename", "fork"}:
            return LABELS["repo"]
    if group == "gist" and action == "create" and ("--public" in rest or "-p" in rest):
        return LABELS["gist"]
    if group in {"issue", "pr"} and action in {
        "create", "comment", "edit", "close", "reopen", "merge", "review", "delete", "lock", "transfer", "ready"
    }:
        return LABELS["issue"]
    if group == "workflow" and action == "run":
        return LABELS["workflow"]
    if group == "api" and gh_api_writes(rest):
        return LABELS["api"]
    return None


def gh_api_writes(rest):
    method = None
    fields = []
    for index, arg in enumerate(rest):
        nxt = rest[index + 1] if index + 1 < len(rest) else ""
        if arg in ("-X", "--method"):
            method = nxt
        elif arg.startswith("--method="):
            method = arg.split("=", 1)[1]
        elif arg.startswith("-X") and len(arg) > 2:
            method = arg[2:]
        elif arg in ("-f", "-F", "--field", "--raw-field"):
            fields.append(nxt)
        elif arg.startswith(("--field=", "--raw-field=")):
            fields.append(arg.split("=", 1)[1])
        elif arg.startswith(("-f", "-F")) and len(arg) > 2:
            fields.append(arg[2:])
    graphql = "graphql" in positionals(rest, {"-X", "--method", "-f", "-F", "--field", "--raw-field", "-H", "--header", "--input", "-q", "--jq", "-t", "--template", "--cache", "--hostname"})
    if graphql:
        return "--input" in rest or any("=@" in arg for arg in fields) or any("mutation" in arg.lower() for arg in rest)
    if method:
        return method.strip("'\"").upper() in WRITE_METHODS
    return bool(fields) or "--input" in rest


def git_push_risky(args, created_tags):
    try:
        index = args.index("push")
    except ValueError:
        return False
    if positionals(args[:index], GIT_VALUE_OPTIONS) != []:
        return False
    rest = args[index + 1 :]
    for arg in rest:
        if arg in ("--tags", "--follow-tags", "--mirror", "--delete", "--prune") or arg.startswith("--force"):
            return True
        if re.fullmatch(r"-[A-Za-z]+", arg) and re.search(r"[fd]", arg[1:]):
            return True
    names = positionals(rest, {"-o", "--push-option", "--repo", "--receive-pack", "--exec"})
    for position, ref in enumerate(names[1:], start=1):
        source = ref.split(":", 1)[0]
        if ref.startswith(("+", ":")) or "refs/tags/" in ref or names[position - 1] == "tag":
            return True
        if VERSION_NAME.fullmatch(source) or source in created_tags:
            return True
    return False


def git_tag_names(args):
    words = positionals(args, GIT_VALUE_OPTIONS | {"-m", "--message", "-F", "--file", "-u", "--local-user"})
    if len(words) >= 2 and words[0] == "tag":
        return {words[1]}
    return set()


def nexus_publish(part):
    low = part.lower()
    if "nexus" in low and NEXUS_PUBLISH_FLAG.search(part):
        return True
    if NEXUS_HOST.search(part) and (NEXUS_METHOD.search(part) or NEXUS_BODY.search(part)):
        return True
    return False


def scan(command, labels, created_tags, depth=0):
    if not re.search(r"gh|git|nexus", command, re.I):
        return labels
    command = CONTINUATION.sub(" ", command)
    for part in SEPARATORS.split(command):
        if nexus_publish(part) and LABELS["nexus"] not in labels:
            labels.append(LABELS["nexus"])
        words = tokens(part)
        wrapped = False
        for index, word in enumerate(words):
            name = program(word)
            if name in WRAPPERS:
                wrapped = True
            label = None
            if name == "gh":
                label = gh_label(words[index + 1 : index + 1 + MAX_ARGS])
            elif name == "git":
                args = words[index + 1 : index + 1 + MAX_ARGS]
                created_tags |= git_tag_names(args)
                if git_push_risky(args, created_tags):
                    label = LABELS["push"]
            if label and label not in labels:
                labels.append(label)
            if wrapped and depth < 2 and " " in word.strip():
                scan(word, labels, created_tags, depth + 1)
    return labels


def scan_script(code, labels, created_tags, language):
    """Scan literal shell text and comma-separated argv, including spawn(program, [args])."""
    # Preserve quoted text. Remove comments from both argv gaps and HTTP statements.
    if language in SCRIPT_COMMENTS:
        code = SCRIPT_COMMENTS[language].sub(lambda m: " " if m[1] else m[0], code)
    argv = []
    start = last = depth = 0
    nexus_vars = set()

    def flush_args():
        if len(argv) > 1:
            scan(shlex.join(argv), labels, created_tags)
        elif argv:
            scan(argv[0], labels, created_tags)
        argv.clear()

    def check_statement(statement):
        host = NEXUS_HOST.search(statement)
        if (host or nexus_vars) and HTTP_WRITE.search(statement):
            if host or any(word in nexus_vars for word in re.findall(r"\w+", statement)):
                if LABELS["nexus"] not in labels:
                    labels.append(LABELS["nexus"])
        if host or nexus_vars:
            assignment = ASSIGNMENT.match(statement)
            if assignment:
                if host:
                    nexus_vars.add(assignment[1])
                else:
                    nexus_vars.discard(assignment[1])
        if nexus_publish(statement) or re.match(r"\s*(?:gh|git)\b", statement):
            scan(statement, labels, created_tags)

    for match in SCRIPT_TOKEN.finditer(code):
        token = match[0]
        if token[0] in "'\"`":
            if argv:
                # Keep argument positions for e.g. ["git", "push", cfg.remote, f"+{ref}"].
                gap = code[last:match.start()].split(",")
                if (len(gap) >= 2 and not gap[0].strip() and ARGV_PREFIX.fullmatch(gap[-1].strip())
                        and all(ARGV_VARIABLE.fullmatch(arg.strip()) for arg in gap[1:-1])):
                    argv.extend(["__arg__"] * (len(gap) - 2))
                else:
                    flush_args()
            value = token[1:-1].replace(r'\"', '"').replace(r"\'", "'")
            argv.append(value)
            last = match.end()
        elif token in "([{":
            depth += 1
        elif token in ")]}":
            depth = max(0, depth - 1)
        elif token == ";" or (token == "\n" and not depth):
            flush_args()
            check_statement(code[start:match.start()])
            start = match.end()
    flush_args()
    check_statement(code[start:])


def review_token(commands, tool):
    """Return the expected token and markers found outside URLs."""
    markers = set()

    def remove_marker(match):
        if not match["token"]:
            return match[0]
        markers.add(match["token"].lower())
        return ""

    clean = [MARKER.sub(remove_marker, command).replace("\r\n", "\n").strip() for command in commands]
    if tool == "ctx_batch":
        # Preserve command boundaries even if a command contains newlines.
        base = json.dumps(clean, ensure_ascii=False)
    elif tool == "Bash":
        base = CONTINUATION.sub(" ", clean[0])
        # A marker immediately after ';' can consume the separator's following space.
        if ";" in base:
            base = BASH_SEPARATOR.sub(lambda m: "; " if m[0].startswith(";") else m[0], base)
        base = " ".join(base.split())
    else:
        base = clean[0]
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:12], markers


def command_text(tool_input):
    if isinstance(tool_input, str):
        return tool_input
    if not isinstance(tool_input, dict):
        return ""
    command = tool_input.get("command")
    if isinstance(command, list):
        return " ".join(shlex.quote(str(item)) for item in command)
    return command if isinstance(command, str) else ""


def decide(event):
    name = event.get("tool_name") if isinstance(event, dict) else None
    if not isinstance(name, str):
        return {}
    data = event.get("tool_input")
    tool = name.rsplit("__", 1)[-1]
    language = ""
    if name == "Bash":
        commands = [command_text(data)]
    elif not isinstance(data, dict):
        return {}
    elif tool == "ctx_batch" and isinstance(data.get("commands"), list):
        commands = [c.get("command") if isinstance(c, dict) else c for c in data["commands"]]
    elif tool == "ctx_execute" and isinstance(data.get("language", ""), str):
        commands = [data.get("code")]
        language = program(data.get("language", "").strip())
    else:
        return {}
    commands = [c for c in commands if isinstance(c, str) and c.strip() and not re.search(r"[\ud800-\udfff]", c)]
    labels, created_tags = [], set()
    for command in commands:
        if language not in SCRIPT_COMMENTS:
            scan(command, labels, created_tags)
        if language not in SHELLS:
            scan_script(command, labels, created_tags, language)
    if not labels:
        return {}
    token, markers = review_token(commands, tool)
    if token in markers:
        return {}
    if language in SCRIPT_COMMENTS:
        comment = "#" if language in HASH_LANGUAGES else "//"
        example = f"코드 첫 줄에 주석으로 표시합니다. 예시 `{comment} CODEX_PUBLISH_REVIEWED={token}`."
    else:
        example = (
            f"PowerShell `$env:CODEX_PUBLISH_REVIEWED='{token}'; <같은 명령>`, "
            f"bash `CODEX_PUBLISH_REVIEWED={token} <같은 명령>`."
        )
    reason = (
        f"되돌리기 어려운 공개 작업({', '.join(labels)})이라 실행 전에 멈췄습니다. "
        "1) 사용자 승인이 이 대상과 범위를 직접 포함하는지 확인합니다. 승인이 없으면 실행하지 말고 "
        "무엇을 어디에 공개할지 사용자에게 보고합니다. "
        "2) 공개될 내용(대상 저장소, 태그, 공개 범위, 본문)을 독립 검토합니다. "
        "가능하면 서브에이전트에게 맡기고, 아니면 점검표로 직접 확인합니다. "
        f"3) 검토를 마쳤으면 명령은 그대로 두고 앞에 CODEX_PUBLISH_REVIEWED={token} 표시를 붙여 다시 실행합니다. "
        f"{example} 코드나 배치의 명령·순서를 바꾸면 새 표시가 필요합니다."
    )
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def main():
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace").strip()
    try:
        event = json.loads(raw) if raw else {}
    except (ValueError, RecursionError):
        event = {}
    if not isinstance(event, dict):
        event = {}
    sys.stdout.write(json.dumps(decide(event)))


if __name__ == "__main__":
    main()
