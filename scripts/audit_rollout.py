"""Read-only audit of Codex Desktop rollout evidence. Never print prompts or output."""
import argparse
import json
import re
import tomllib
from collections import Counter
from pathlib import Path


def profiles():
    folder = Path(__file__).resolve().parents[1] / "templates/windows-team/agents"
    for path in folder.glob("*.toml"):
        config = tomllib.loads(path.read_text(encoding="utf-8"))
        yield (config["model"], config["model_reasoning_effort"]), config["name"]


PROFILES = dict(profiles())
READ = re.compile(r"""(?:^|[;{(\n])\s*(?:Get-Content|cat)\s+([^;\n}]*?\bskills/([\w$.-]+)/SKILL\.md\b[^;\n}]*)""", re.I)
CONSULT = re.compile(r"""(?:^|[|;\n])\s*(?:&\s*|(?:pwsh|powershell)(?:\.exe)?\s+-File\s+)?["']?[^;|\n\s"']*consult\.ps1["']?\s+([^;|\n]*)""", re.I)


def command_events(item):
    cmd = item["command"]
    text = cmd[-1] if isinstance(cmd, list) else cmd
    text = text.replace("\\", "/")
    # Exclude inline scripts and pasted examples in PowerShell here-strings.
    text = re.sub(r"""@(['"])\r?\n.*?^\1@""", "", text, flags=re.M | re.S)
    for match in READ.finditer(text):
        args, name = match.groups()
        names = [name]
        if name.startswith("$"):
            loop = re.search(r"foreach\s*\(\s*" + re.escape(name) + r"\s+in\s+([^)]+)\)\s*\{\s*$",
                             text[:match.start()+1], re.I)
            names = re.findall(r"""['"]([\w.-]+)['"]""", loop[1]) if loop else ["dynamic"]
        partial = re.search(r"-(?:First|TotalCount|Tail|Head|Last)\b|\|\s*(?:Select-|rg\b|head\b|grep\b|tail\b)", args, re.I)
        state = "limited" if partial else "read"
        if item.get("exit_code") != 0:
            state = "unconfirmed"
        for skill in names:
            yield f"skill.{skill}.{state}"
    for match in CONSULT.finditer(text):
        args = match[1]
        model = re.search(r"""-Advisor\s+['"]?(opus|neon)\b""", args, re.I)
        if model:
            state = "check" if re.search(r"-Check\b", args, re.I) else "attempt"
            yield f"consult.{model[1].lower()}.{state}"


def audit(lines, turn=None):
    counts = Counter()
    roles = {}
    started = {}
    for number, line in enumerate(lines, 1):
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            if not line.endswith("\n"):
                counts["incomplete_tail"] += 1
                break
            raise ValueError(f"Invalid JSON on line {number}") from None
        p = event.get("payload") or {}
        if turn and p.get("turn_id", (p.get("internal_chat_message_metadata_passthrough") or {}).get("turn_id")) != turn:
            continue
        if event["type"] == "response_item" and p.get("type") == "function_call":
            if p.get("name") == "spawn_agent":
                args = p.get("arguments", "{}")
                if isinstance(args, str):
                    args = json.loads(args)
                roles[p["call_id"]] = args.get("agent_type", "default")
            elif p.get("encrypted_content"):
                counts["opaque_calls"] += 1
        if event["type"] != "event_msg" or p.get("type") != "item_completed":
            continue
        item = p["item"]
        if item["type"] == "CommandExecution":
            counts["commands"] += 1
            counts.update(command_events(item))
        elif item["type"] == "SubAgentActivity" and item.get("kind") == "started":
            started[item["id"]] = (item.get("model"), item.get("reasoning_effort"))
    for call, role in roles.items():
        counts[f"request.{role}"] += 1
    for call, profile in started.items():
        if call in roles:
            counts[f"started.{roles[call]}"] += 1
        else:
            # Effort is shared by multiple roles and changes between installations.
            counts[f"profile.{profile[0] or 'unknown'}.{profile[1] or 'unknown'}"] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rollout", type=Path)
    parser.add_argument("--turn", help="Only include events attributed to this turn ID")
    parser.add_argument("--require", action="append", choices=sorted(PROFILES.values()), default=[])
    args = parser.parse_args()
    try:
        with args.rollout.open(encoding="utf-8-sig") as stream:
            counts = audit(stream, args.turn)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    missing = [role for role in args.require if not counts[f"started.{role}"]]
    if args.require and not counts["skill.codex-team.read"]:
        missing.append("codex-team")
    print(json.dumps({"counts": counts, "unverified": missing}, indent=2, sort_keys=True))
    return int(bool(missing))


if __name__ == "__main__":
    raise SystemExit(main())
