"""Build only the portable part of each Codex profile. Python 3.11+."""
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import subprocess
import tomllib

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
WINDOWS = os.name == "nt"


def command(*args):
    return subprocess.check_output(args, encoding="utf-8").strip()


def windows_home():
    if WINDOWS:
        return Path.home()
    profile = command("powershell.exe", "-NoProfile", "-Command",
                      "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);$env:USERPROFILE")
    return Path(command("wslpath", "-u", profile))


def win(path):
    return str(path) if WINDOWS else command("wslpath", "-w", str(path))


def mounted(path):
    if not re.match(r"^[a-zA-Z]:[\\/].+", str(path)):
        raise ValueError("Use an absolute Windows folder for the MO2 root.")
    return Path(path) if WINDOWS else Path(command("wslpath", "-u", str(path)))


def template(name):
    return tomllib.loads((TEMPLATES / (name + ".toml")).read_text(encoding="utf-8"))


def house_server(wh):
    root = wh / "AppData/Local/houseCARL"
    # Existing sessions can keep using the original installation during a side-by-side upgrade.
    side = root / "server-2.2.3"
    return side if (side / "housecarl-mcp.exe").is_file() else root / "server"


def servers(wh, mo2, *, lazy=False):
    """Commands use the caller's OS. Windows processes receive native arguments."""
    house = house_server(wh) / "housecarl-mcp.exe"
    ghidra = wh / ".local/bin/ghidra-mcp.exe"
    python = wh / "AppData/Roaming/uv/tools/ghidra-mcp/Scripts/python.exe"
    proxy = wh / "Tools/ghidra-se-server/stdio_bridge.py"
    catalog = {"housecarl": ({"command": str(house)}, [house]),
               "ghidra": ({"command": str(ghidra),
                           "args": ["--ghidra-server", "http://127.0.0.1:8080/"]}, [ghidra])}
    if not WINDOWS:
        catalog["housecarl"][0].update(args=["--contentRoot", win(house.parent).replace("\\", "/")],
                                      cwd=str(house.parent), startup_timeout_sec=45)
    for flavor, port in [("se", 8091), ("ae17", 8092)]:
        url = f"http://127.0.0.1:{port}/mcp"
        item = ({"url": url}, [ghidra]) if WINDOWS else (
            {"command": str(python), "args": [win(proxy), url]}, [python, proxy])
        if lazy:
            relay = wh / ".codex/bin/ghidra_lazy.py"
            item = ({"command": str(python), "args": [win(relay), flavor],
                     "startup_timeout_sec": 30, "tool_timeout_sec": 120}, [python, relay])
        catalog["ghidra-" + flavor] = item
    if mo2:
        bridge = mo2 / "TOOLS/devbench-bridge/devbench-bridge.exe"
        catalog["devbench-se"] = ({"command": str(bridge), "args": ["--game", "se"],
                                   "startup_timeout_sec": 40}, [bridge])
    return catalog


def build(name, args, wh, mo2, missing, ready):
    result = template(name)
    if args.model:
        result["model"] = args.model
    if name == "windows":
        if args.match_access:
            result.update(approval_policy="never", approvals_reviewer="user",
                          sandbox_mode="danger-full-access")
        disabled = [wh / ".agents/skills" / name / "SKILL.md"
                    for name in ("paseo-advisor", "paseo-committee", "paseo-plugin")]
        if args.full:
            result.update(template("plugins"))
            disabled.append(wh / ".codex/skills/karpathy-guidelines/SKILL.md")
        result["skills"] = {"config": [{"path": str(path), "enabled": False} for path in disabled]}
    if args.current_profile:
        current = template("current")
        for key, value in current["common"].items():
            if isinstance(value, dict):
                result.setdefault(key, {}).update(value)
            else:
                result[key] = value
        result["model_reasoning_effort"] = current[name]["model_reasoning_effort"]
        entries = result.setdefault("skills", {}).setdefault("config", [])
        entries.extend({"name": skill, "enabled": False} for skill in current[name]["disabled_skills"])
    if args.full:
        if not mo2:
            missing("MO2 root (--mo2-root on Windows)")
        else:
            for filename in ["TOOLS/mo2-lock.ps1", "ModOrganizer.exe", "Stock Game/SkyrimSE.exe"]:
                if not (mo2 / filename).is_file():
                    missing("MO2 dependency " + filename)
    for key, (config, deps) in servers(wh, mo2, lazy=args.current_profile).items():
        if not args.full and key != "devbench-se":
            continue
        if all(ready(path) for path in deps):
            result.setdefault("mcp_servers", {})[key] = config
        else:
            missing("MCP dependency for " + key)
    return result


def literal(value):
    return json.dumps(value, ensure_ascii=False)


def merge(original, wanted, report):
    """Add missing keys. Reparse the entire candidate and compare its exact semantics."""
    before = tomllib.loads(original)
    expected = deepcopy(before)
    prefix, suffix = [], []

    def visit(old, new, path=()):
        additions = []
        for key, value in new.items():
            address = (*path, key)
            label = ".".join(address)
            if isinstance(value, dict):
                if key in old and not isinstance(old[key], dict):
                    raise ValueError("Conflicting table " + label)
                if path == ("mcp_servers",) and key in old:
                    # A server is an indivisible registration. Never mix two transports.
                    if (any(old[key].get(k) != v for k, v in value.items())
                            or old[key].get("enabled") is False):
                        report("MCP registration differs: " + label)
                    continue
                visit(old.setdefault(key, {}), value, address)
            elif address == ("skills", "config"):
                entries = old.setdefault(key, [])
                for item in value:
                    field = "path" if "path" in item else "name"
                    matches = [e for e in entries if e.get(field) == item[field]]
                    if not matches:
                        entries.append(item)
                        suffix.append(f"[[skills.config]]\n{field} = {literal(item[field])}\nenabled = false")
                    elif any(e.get("enabled", True) for e in matches):
                        report("Local skill enabled: " + item[field])
            elif key not in old:
                old[key] = value
                additions.append(literal(key) + " = " + literal(value))
            elif old[key] != value:
                report("Local override: " + label)
        if additions:
            if not path:
                prefix.extend(additions)
            else:
                title = "[" + ".".join(map(literal, path)) + "]"
                suffix.append(title + "\n" + "\n".join(additions))

    visit(expected, wanted)
    text = original
    if prefix:
        text = "\n".join(prefix) + "\n" + text
    for block in suffix:
        header, fields = block.split("\n", 1)
        if not header.startswith("[["):
            # Recognize a pre-existing ordinary table and insert beneath it.
            keys = re.findall(r'"([^"]+)"', header)
            parts = [r"""(?:["']?""" + re.escape(k) + r"""["']?)""" for k in keys]
            pattern = r"(?m)^[ \t]*\[\s*" + r"\s*\.\s*".join(parts) + r"\s*\][ \t]*(?:#.*)?$"
            found = re.search(pattern, text)
            if found:
                text = text[:found.end()] + "\n" + fields + text[found.end():]
                continue
        text = text.rstrip() + "\n\n" + block + "\n"
    if tomllib.loads(text) != expected:
        raise ValueError("Cannot safely extend this TOML layout. Original retained.")
    return text
