"""Prepare the verified houseCARL distribution for Codex without running vendor setup."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from textwrap import indent
from types import SimpleNamespace
import zipfile

from extras import HOUSE, fingerprint, linked, plan_upgrade, skill_data, upgrade
from restore import Restore
from profiles import TEMPLATES, house_server

ARCHIVE_SHA256 = "9ccf4c68843c0c025ff930911247438ea849eef5e33e34bda9dc2b7f2c0ad9a6"


def adapt_skills(skills):
    # 2.2.3 ships eight specialist skills, without the old Codex entry point.
    local = TEMPLATES / "housecarl"
    descriptions = json.loads((local / "descriptions.json").read_text(encoding="utf-8"))
    shutil.copytree(local / "housecarl", skills / "housecarl")
    kid = skills / "kid-authoring"
    entry = kid / "SKILL.md"
    entry.rename(kid / "guide.md")
    shutil.copyfile(local / "kid-authoring/SKILL.md", entry)
    # Codex's validator accepts compatibility notes under metadata. In this
    # pinned archive the final YAML field may be a scalar or a folded block.
    for path in skills.glob("*/SKILL.md"):
        text = path.read_text(encoding="utf-8")
        header, end, body = text.partition("\n---\n")
        prefix, key, value = header.partition("\ncompatibility:")
        name = path.parent.name
        if name in descriptions:
            # Only the pinned release's folded description may be replaced.
            start, field, old = prefix.partition("\ndescription: >-\n")
            if (not end or not key or not field or start != f"---\nname: {name}"
                    or not all(line.startswith("  ") for line in old.splitlines())):
                raise ValueError(f"Unexpected description layout: {name}")
            prefix = start + field + "  " + descriptions[name]
        if key:
            notes = indent("compatibility:" + value, "  ")
            path.write_text(prefix + "\nmetadata:\n" + notes + end + body,
                            encoding="utf-8", newline="\n")


def install(archive, home):
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != ARCHIVE_SHA256:
            raise ValueError("Unexpected houseCARL release digest")
    known = json.loads((TEMPLATES / "components.json").read_text(encoding="utf-8"))["windows"]
    home = home.resolve()
    home.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=home) as tmp:
        with zipfile.ZipFile(archive) as package:
            for name in package.namelist():
                if name.startswith(("houseCARL/housecarl/server/", "houseCARL/housecarl/skills/")):
                    package.extract(name, tmp)
        root = Path(tmp) / "houseCARL/housecarl"
        server = root / "server"
        if not (server / "housecarl-mcp.exe").is_file():
            raise ValueError("Missing houseCARL server")
        skills = root / "skills"
        adapt_skills(skills)
        pairs = [(server, house_server(home))]
        for name in HOUSE:
            if "base_sha256" in known[name]:
                original = skill_data(skills / name)
                for rel, data in upgrade(name, original, known[name], "windows").items():
                    if original[rel] != data:
                        (skills / name / rel).write_bytes(data)
            if fingerprint(skills / name, side="windows") != known[name]["sha256"]:
                raise ValueError(f"Unexpected skill contents: {name}")
            pairs.append((skills / name, home / ".agents/skills" / name))

        # Preflight all destinations to avoid mixing an older server with new skills.
        updates = Restore(SimpleNamespace(home=home, windows_home=home, agents_only=False))
        pending = []
        for source, target in pairs:
            if not target.parent.resolve().is_relative_to(home):
                raise ValueError(f"Outside destination home: {target}")
            if not os.path.lexists(target):
                pending.append((source, target))
                continue
            if linked(target) or not target.is_dir():
                raise ValueError(f"Protected destination: {target}")
            if source == server:
                for f in server.rglob("*"):
                    if f.is_file():
                        existing = target / f.relative_to(server)
                        if not existing.is_file() or existing.read_bytes() != f.read_bytes():
                            raise ValueError(f"Existing server differs: {existing}")
            elif "base_sha256" in known[source.name]:
                plan_upgrade(updates, source.name, target, source, known[source.name], "windows")
            elif fingerprint(target, side="windows") != known[source.name]["sha256"]:
                raise ValueError(f"Existing skill differs: {target}")
        if updates.errors or updates.gaps:
            raise ValueError("; ".join(updates.errors + updates.gaps))
        updates.apply()
        for source, target in pending:
            target.parent.mkdir(parents=True, exist_ok=True)
            source.rename(target)


if __name__ == "__main__":
    install(Path(sys.argv[1]), Path(sys.argv[2]))
