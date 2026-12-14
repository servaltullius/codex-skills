#!/usr/bin/env python3
"""Codex PreToolUse hook that stops public or hard-to-undo publishing commands for review.

Codex matches shell and unified exec calls as tool `Bash` and passes the command at
`tool_input.command`. The hook joins `\\` and PowerShell backtick line continuations,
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
review marker the reason gives. The marker carries a hash of the command, so a marker
added before the hook has seen the command does not pass.
"""
import hashlib
import json
import re
import shlex
import sys

CONTINUATION = re.compile(r"(?:\\|`)\r?\n")
SEPARATORS = re.compile(r"&&|\|\||[;|\n]")
MARKER = re.compile(r"(?:\$env:)?CODEX_PUBLISH_REVIEWED\s*=\s*['\"]?([0-9A-Za-z]*)['\"]?\s*;?", re.I)
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
MAX_ARGS = 256
WRAPPERS = {"bash", "sh", "zsh", "pwsh", "powershell", "cmd", "wsl", "iex", "invoke-expression", "start-process"}
GH_VALUE_OPTIONS = {"-R", "--repo", "--hostname"}
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
VERSION_NAME = re.compile(r"v\d+(?:\.\d+)*(?:[-+][0-9A-Za-z.]+)?|\d+\.\d+(?:\.\d+)*(?:[-+][0-9A-Za-z.]+)?")
NEXUS_PUBLISH_FLAG = re.compile(r"--publish(?![\w-])")
NEXUS_METHOD = re.compile(
    r"(?:^|\s)(?:-X|--request)\s*['\"]?(?:post|put|patch|delete)\b|-method\s+['\"]?(?:post|put|patch|delete)\b", re.I
)
NEXUS_BODY = re.compile(r"(?:^|\s)(?:-T|--upload-file|-d|--data(?:-[a-z]+)?|-F|--form)(?:\s|=|$)")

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
    if "api.nexusmods.com" in low and (NEXUS_METHOD.search(part) or NEXUS_BODY.search(part)):
        return True
    return False


def scan(command, labels, created_tags, depth=0):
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


def matched_labels(command):
    return scan(command, [], set())


def review_token(command):
    base = " ".join(MARKER.sub(" ", CONTINUATION.sub(" ", command)).split())
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:12]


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
    if event.get("tool_name") != "Bash":
        return {}
    command = command_text(event.get("tool_input"))
    if not command:
        return {}
    labels = matched_labels(command)
    if not labels:
        return {}
    token = review_token(command)
    if any(match.group(1).lower() == token for match in MARKER.finditer(command)):
        return {}
    reason = (
        f"되돌리기 어려운 공개 작업({', '.join(labels)})이라 실행 전에 멈췄습니다. "
        "1) 사용자 승인이 이 대상과 범위를 직접 포함하는지 확인합니다. 승인이 없으면 실행하지 말고 "
        "무엇을 어디에 공개할지 사용자에게 보고합니다. "
        "2) 공개될 내용(대상 저장소, 태그, 공개 범위, 본문)을 독립 검토합니다. "
        "가능하면 서브에이전트에게 맡기고, 아니면 점검표로 직접 확인합니다. "
        f"3) 검토를 마쳤으면 명령은 그대로 두고 앞에 CODEX_PUBLISH_REVIEWED={token} 표시를 붙여 다시 실행합니다. "
        f"예: PowerShell `$env:CODEX_PUBLISH_REVIEWED='{token}'; <같은 명령>`, "
        f"bash `CODEX_PUBLISH_REVIEWED={token} <같은 명령>`. 명령을 바꾸면 새 표시가 필요합니다."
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
    except ValueError:
        event = {}
    if not isinstance(event, dict):
        event = {}
    sys.stdout.write(json.dumps(decide(event)))


if __name__ == "__main__":
    main()
