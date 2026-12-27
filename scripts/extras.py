"""Private, allow-listed companion files. Never copy Codex state or user config."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import stat
import tomllib

from profiles import WINDOWS, TEMPLATES

HOUSE = ("housecarl", "kid-authoring", "mutagen-reference", "open-animation-replacer",
         "papyrus-reference", "skse-plugin-authoring", "skypatcher-authoring", "spid-authoring",
         "texture-reference")
LINUX = ("architecture-designer", "browser", "changelog-automation", "code-review-workflows",
         "codeagent", "electron", "harness", "refactor", "tailwind-design-system")
SIDE = "windows" if WINDOWS else "wsl"
TYPES = {".md", ".yaml", ".jsonl", ".cjs", ".mjs", ".js"}
NAMES = {"LICENSE", "LICENSE.txt", "package-lock.json", "package.json"}


def targets(home):
    result = {name: home / ".agents/skills" / name for name in (HOUSE if WINDOWS else LINUX)}
    if WINDOWS:
        result["cua-driver"] = home / ".cua-driver/skills/cua-driver"
        result["karpathy-guidelines"] = home / ".codex/skills/karpathy-guidelines"
        for f in ("stdio_bridge.py", "start-ghidra-se.cmd", "start-ghidra-ae17.cmd"):
            result[f] = home / "Tools/ghidra-se-server" / f
    else:
        wrapper = home / ".local/bin/codeagent-wrapper"
        fallback = home / ".claude/bin/codeagent-wrapper"
        result["codeagent-wrapper"] = fallback if not wrapper.exists() and fallback.exists() else wrapper
    return result


def linked(path):
    info = path.lstat()
    return path.is_symlink() or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def files(root, *, partial=False):
    if root.is_file():
        yield root
        return
    if not partial and not (root / "SKILL.md").is_file():
        raise ValueError(f"Skill missing at {root}")
    for f in sorted(root.rglob("*")):
        if linked(f):
            raise ValueError(f"Nested link in skill: {f}")
        if f.is_file() and not any(x.startswith(".") for x in f.relative_to(root).parts):
            if f.suffix in TYPES or f.name in NAMES:
                yield f


def digest(entries, side):
    # Match each snapshot's native path ordering, even on the other OS.
    order = PureWindowsPath if side == "windows" else PurePosixPath
    sha = hashlib.sha256()
    for rel in sorted(entries, key=lambda path: order(path.as_posix())):
        sha.update(rel.as_posix().encode() + b"\0")
        sha.update(entries[rel])
    return sha.hexdigest()


def fingerprint(root, *, side=SIDE):
    return digest({f.relative_to(root): hashlib.sha256(f.read_bytes()).digest()
                   for f in files(root)}, side)


def skill_data(folder, *, partial=False):
    if linked(folder) or not folder.is_dir():
        raise ValueError(f"Protected skill destination: {folder}")
    return {f.relative_to(folder): f.read_bytes() for f in files(folder, partial=partial)}


def upgrade(key, data, record, side):
    """Normalize a pinned release or an interrupted update. Never write the source."""
    result = data.copy()
    spec = TEMPLATES / "skill-updates" / (key + ".toml")
    for item in tomllib.loads(spec.read_text(encoding="utf-8"))["file"]:
        rel = Path(item["path"])
        original = data.get(rel)
        if original is None or hashlib.sha256(original).hexdigest() != item["original"]:
            continue  # Already updated or unrecognized. Check the complete result below.
        lines = original.splitlines(keepends=True)
        newline = b"\r\n" if b"\r\n" in original else b"\n"
        limit = len(lines)
        for edit in reversed(item["edit"]):
            start = edit["start"] - 1
            end = start + edit["remove"]
            if not 0 <= start <= end <= limit:
                raise ValueError(f"Invalid edit range: {key}/{rel}")
            lines[start:end] = [edit["text"].encode().replace(b"\n", newline)]
            limit = start
        result[rel] = b"".join(lines)
    if digest({rel: hashlib.sha256(b).digest() for rel, b in result.items()}, side) != record["sha256"]:
        raise ValueError(f"Existing component differs: {key}. Check local edits and update source.")
    return result


def plan_upgrade(task, key, target, source, record, side):
    # A verified bundle may fill missing files. Never replace unexpected local changes.
    current = skill_data(target, partial=True) if os.path.lexists(target) else {}
    if source is None and not current:
        task.missing(f"External component: {key}")
        return
    merged = skill_data(source) if source else {}
    merged.update(current)
    try:
        desired = upgrade(key, merged, record, side)
    except ValueError as error:
        task.missing(str(error))
        return
    for rel, data in desired.items():
        if current.get(rel) != data:
            task.file(target / rel, data, update=True, expected=current.get(rel))


def snapshot(home, dest):
    if dest.exists():
        raise ValueError("Use a new private backup directory.")
    sources = targets(home)
    for src in sources.values():
        if not src.exists() or linked(src):
            raise ValueError(f"Expected physical source: {src}")
        if dest.is_relative_to(src.resolve()):
            raise ValueError("Use a folder outside skill directories.")
    dest.mkdir(parents=True, mode=0o700)
    manifest = {}
    for key, src in sources.items():
        out = dest / key
        for f in files(src):
            dst = out / f.relative_to(src) if f != src else out
            dst.parent.mkdir(parents=True, exist_ok=True)
            if key.endswith(".cmd"):
                # Use the destination user's Windows home on the next machine.
                dst.write_bytes(f.read_bytes().replace(str(home).encode(), b"%USERPROFILE%"))
            else:
                shutil.copyfile(f, dst)
        manifest[key] = fingerprint(out)
    (dest / "sha256.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(sources)} components in {dest}")


def verified_sources(home, folder, *, side=SIDE, keys=None):
    manifest = json.loads((folder / "sha256.json").read_text(encoding="utf-8"))
    known = json.loads((TEMPLATES / "components.json").read_text(encoding="utf-8"))[side]
    for key in targets(home) if keys is None else keys:
        path = folder / key
        if linked(path) or fingerprint(path, side=side) != manifest[key]:
            raise ValueError(f"Backup integrity failure: {key}")
        if manifest[key] not in (known[key]["sha256"], known[key].get("base_sha256")):
            raise ValueError(f"Component changed since reference snapshot: {key}. Review and update components.json.")
        yield key, path


def resume_skill(task, key, src, target):
    """Fill missing files only when the installed files are an exact subset of a verified skill."""
    if linked(target) or not target.is_dir():
        task.missing(f"Protected skill destination: {target}")
        return
    pending = {f.relative_to(src): f for f in files(src)}
    for f in files(target, partial=True):
        original = pending.pop(f.relative_to(target), None)
        if original is None or f.read_bytes() != original.read_bytes():
            task.missing(f"Existing component differs: {key}")
            return
    for rel, f in pending.items():
        task.file(target / rel, f.read_bytes())


def prepare(task):
    bundle = task.args.bundle
    known = json.loads((TEMPLATES / "components.json").read_text(encoding="utf-8"))
    destinations = targets(task.home)
    only = getattr(task.args, "skills_only", False)
    shared = HOUSE
    if only:
        shared = [k for k in HOUSE if "base_sha256" in known["windows"][k]]
        destinations = {k: p for k, p in destinations.items() if k in shared or k == "refactor"}
    sources = dict(verified_sources(task.home, bundle, keys=destinations)) if bundle else {}
    if WINDOWS and (task.args.current_profile or only):
        # Both copies use the same component in the WSL snapshot.
        destinations["refactor"] = task.home / ".agents/skills/refactor"
        if bundle:
            sources.update(verified_sources(task.home, bundle.parent / "wsl", side="wsl", keys=["refactor"]))
    for key, target in destinations.items():
        side = "wsl" if key == "refactor" else SIDE
        record = known[side][key]
        if "base_sha256" in record:
            plan_upgrade(task, key, target, sources.get(key), record, side)
            continue
        if target.exists():
            if task.args.current_profile and key in sources and sources[key].is_dir():
                resume_skill(task, key, sources[key], target)
            elif target.is_dir() and not (target / "SKILL.md").is_file():
                task.missing(f"Incomplete skill: {target}")
            elif task.args.current_profile and key in HOUSE:
                if linked(target) or fingerprint(target, side=side) != record["sha256"]:
                    task.missing(f"Existing component differs: {key}")
            elif key in sources and not key.endswith(".cmd") and fingerprint(target) != fingerprint(sources[key]):
                task.missing(f"Existing component differs: {key}")
            continue
        if key not in sources:
            task.missing(f"External component: {key}")
            continue
        src = sources[key]
        if src.is_file():
            task.file(target, src.read_bytes(), executable=(key == "codeagent-wrapper"))
        else:
            for f in files(src):
                task.file(target / f.relative_to(src), f.read_bytes())
    if WINDOWS:
        if not only:
            task.link(task.home / ".agents/skills/cua-driver", targets(task.home)["cua-driver"])
    else:
        for name in shared:
            source = task.wh / ".agents/skills" / name
            record = known["windows"][name]
            if (task.args.current_profile or "base_sha256" in record) and (source / "SKILL.md").is_file():
                if linked(source) or fingerprint(source, side="windows") != record["sha256"]:
                    task.missing(f"Shared Windows component differs: {name}")
            task.link(task.home / ".agents/skills" / name, source)
