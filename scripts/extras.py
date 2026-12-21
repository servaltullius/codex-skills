"""Private, allow-listed companion files. Never copy Codex state or user config."""
import hashlib
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import stat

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


def fingerprint(root, *, side=SIDE):
    sha = hashlib.sha256()
    entries = files(root)
    if side != SIDE:
        # Match the snapshot's path ordering in either cross-platform direction.
        order = PureWindowsPath if side == "windows" else PurePosixPath
        entries = sorted(entries, key=lambda f: order(f.relative_to(root).as_posix()))
    for f in entries:
        sha.update(f.relative_to(root).as_posix().encode() + b"\0")
        sha.update(hashlib.sha256(f.read_bytes()).digest())
    return sha.hexdigest()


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
        if manifest[key] != known[key]["sha256"]:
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
    sources = dict(verified_sources(task.home, bundle)) if bundle else {}
    destinations = targets(task.home)
    if task.args.current_profile:
        known = json.loads((TEMPLATES / "components.json").read_text(encoding="utf-8"))
        if WINDOWS:
            # The two installations share the same upstream refactor file, pinned once in WSL.
            destinations["refactor"] = task.home / ".agents/skills/refactor"
            if bundle:
                sources.update(verified_sources(task.home, bundle.parent / "wsl", side="wsl", keys=["refactor"]))
    for key, target in destinations.items():
        if target.exists():
            if task.args.current_profile and key in sources and sources[key].is_dir():
                resume_skill(task, key, sources[key], target)
            elif target.is_dir() and not (target / "SKILL.md").is_file():
                task.missing(f"Incomplete skill: {target}")
            elif task.args.current_profile and (key in HOUSE or key == "refactor"):
                side = "wsl" if key == "refactor" else "windows"
                if linked(target) or fingerprint(target, side=side) != known[side][key]["sha256"]:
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
        task.link(task.home / ".agents/skills/cua-driver", targets(task.home)["cua-driver"])
    else:
        for name in HOUSE:
            source = task.wh / ".agents/skills" / name
            if task.args.current_profile and (source / "SKILL.md").is_file():
                if fingerprint(source, side="windows") != known["windows"][name]["sha256"]:
                    task.missing(f"Shared Windows component differs: {name}")
            task.link(task.home / ".agents/skills" / name, source)
