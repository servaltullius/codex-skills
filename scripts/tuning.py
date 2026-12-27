"""Migrate only recognized values from the previous personal runtime profile."""
import re
import tomllib

from profiles import WINDOWS, TEMPLATES, literal, merge, servers, template


def relay(task):
    source = TEMPLATES.parent / "scripts/ghidra_lazy.py"
    dest = task.wh / ".codex/bin/ghidra_lazy.py"
    if WINDOWS:
        task.file(dest, source.read_bytes(), update=getattr(task.args, "replace_relay", False))
    if dest not in task.writes and (not dest.is_file() or dest.read_bytes() != source.read_bytes()):
        task.missing("Install or review the Windows Ghidra relay first")


def migrate(original, side, registrations, archive=False):
    """Retain unknown data, comments and line endings. Refuse unfamiliar overrides."""
    config = template("current")
    common = config["common"]
    expected = tomllib.loads(original)
    if "max_threads" in expected.get("agents", {}):
        raise ValueError("Review legacy agents.max_threads before migration")
    if "no_memories_if_mcp_or_web_search" in expected.get("memories", {}):
        raise ValueError("Review legacy memory settings before migration")
    changes = {}
    rewritten = {}
    targets = {}
    defaults = {
        "model_reasoning_effort": ("medium", "high", "xhigh") if side == "windows" else ("high", "xhigh"),
        "project_doc_max_bytes": (0,),
        "tool_output_token_limit": (10000,),
        "agents.default_subagent_reasoning_effort": ("medium",),
        "agents.max_concurrent_threads_per_session": (4,),
        "agents.default_subagent_model": (),
        "features.memories": (False,),
        "memories.generate_memories": (False,),
        "memories.use_memories": (False,),
        "memories.disable_on_external_context": (False,),
    }
    for key, old in defaults.items():
        section, _, field = key.rpartition(".")
        new = (common[section][field] if section else
               config[side][key] if key == "model_reasoning_effort" else common[key])
        current = expected.get(section, {}) if section else expected
        (targets.setdefault(section, {}) if section else targets)[field] = new
        if field not in current:
            continue
        value = current[field]
        if type(value) is not type(new) or value not in (*old, new):
            raise ValueError("Review local override: " + key)
        if value != new:
            changes[(section, field)] = literal(new)
            current[field] = new

    for name, (previous, updated) in registrations.items():
        active = expected["mcp_servers"][name]
        if active == updated:
            continue
        if active != previous:
            raise ValueError("Review custom MCP registration: " + name)
        section = "mcp_servers." + name
        rewritten[section] = updated
        for field in previous:
            changes[(section, field)] = None
        expected["mcp_servers"][name] = updated

    legacy = "computer_use.windows.always_allowed_app_ids"
    data = expected.get("computer_use", {}).get("windows", {})
    if archive and "always_allowed_app_ids" in data:
        entries = data.pop("always_allowed_app_ids")
        if not isinstance(entries, dict) or not all(v is True for v in entries.values()):
            raise ValueError("Review legacy app permissions manually")
        if not data:
            del expected["computer_use"]["windows"]
        if not expected["computer_use"]:
            del expected["computer_use"]

    result = []
    current = ""
    newline = "\r\n" if "\r\n" in original else "\n"
    for line in original.splitlines(keepends=True):
        if line.lstrip().startswith("["):
            current = line.partition("#")[0].strip().strip("[]").replace('"', "").replace("'", "")
            if archive and current == legacy:
                result.append("# Obsolete app IDs (inactive). Reconfirm individual apps in Codex." + newline)
            if current in rewritten:
                result.append(line if line.endswith("\n") else line + newline)
                for key, value in rewritten[current].items():
                    result.append(f"{key} = {literal(value)}" + newline)
                continue
        if archive and current == legacy and line.strip() and not line.lstrip().startswith("#"):
            result.append("# " + line)
            continue
        field = line.partition("=")[0].strip().strip("'\"")
        address = (current, field)
        if address in changes:
            replacement = changes.pop(address)
            if replacement is None:
                if "#" in line:
                    raise ValueError("Review inline MCP comment before migration")
                continue
            line = re.sub(r"(?<==)[ \t]*[^#\r\n]*", " " + replacement + (" " if "#" in line else ""),
                          line, count=1)
        result.append(line)
    text = "".join(result)
    if changes or tomllib.loads(text) != expected:
        raise ValueError("Cannot safely migrate this TOML layout")
    normalized = text.replace("\r\n", "\n")
    updated = merge(normalized, targets, fail)
    if updated == normalized:
        return text
    if newline == "\n" or text.count("\r\n") == text.count("\n"):
        return updated.replace("\n", newline)
    # Mixed line endings. Preserve those on existing lines when inserting missing keys.
    from difflib import SequenceMatcher
    old = text.splitlines(keepends=True)
    new = updated.splitlines(keepends=True)
    matcher = SequenceMatcher(None, normalized.splitlines(keepends=True), new, autojunk=False)
    for i, j, size in matcher.get_matching_blocks():
        new[j:j+size] = old[i:i+size]
    return "".join(new)


def fail(issue):
    raise ValueError(issue)


def plan(task):
    path = task.home / ".codex/config.toml"
    raw = path.read_bytes() if path.exists() else None
    original = raw.decode("utf-8-sig") if raw else ""
    before = tomllib.loads(original)
    names = set(before.get("mcp_servers", {})) & {"ghidra-se", "ghidra-ae17"}
    registrations = {}
    if names or task.args.replace_relay:
        relay(task)
    if names:
        previous = servers(task.wh, None)
        updated = servers(task.wh, None, lazy=True)
        for name in sorted(names):
            settings, deps = updated[name]
            if not all(task.ready(dep) for dep in deps):
                task.missing("MCP dependency for " + name)
            registrations[name] = previous[name][0], settings
    result = migrate(original, "windows" if WINDOWS else "wsl", registrations,
                     task.args.archive_legacy_app_ids)
    encoding = "utf-8-sig" if raw and raw.startswith(b"\xef\xbb\xbf") else "utf-8"
    task.file(path, result.encode(encoding), update=True, expected=raw)
