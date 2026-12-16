#!/usr/bin/env python3
"""Restore a Windows checkout and its WSL companion, with a read-only plan by default."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import extras
from profiles import WINDOWS, TEMPLATES, build, merge, mounted, windows_home

ROOT = TEMPLATES.parent
OWN = ("design-direction", "evidence-debug", "interview-me", "nexus-api", "skyrim-devbench", "work")
WORK_FILES = ("references/checkpoint.md", "references/evaluation.md",
              "references/lifecycle.md", "references/operations.md",
              "references/performance.md", "references/refactoring.md",
              "references/verification.md", "scripts/checkpoint.py")


def isolated_launcher():
    # Resolve these in the installer. cmd.exe can lose very long PATH values.
    node = shutil.which("node.exe")
    shim = shutil.which("codex.cmd")
    candidates = [Path(os.environ["APPDATA"]) / "npm"]
    if shim:
        candidates.insert(0, Path(shim).parent)
    paths = [d / "node_modules/@openai/codex/bin/codex.js" for d in candidates]
    js = next((p for p in paths if p.is_file()), None)
    if not node or not js:
        raise ValueError("Install Windows Node.js and npm install -g @openai/codex first.")
    if any(c in node + str(js) for c in ('%', '"', '\n', '\r')):
        raise ValueError("Unsupported character in Node or Codex path.")
    def portable(filename):
        for variable in ("APPDATA", "LOCALAPPDATA", "ProgramFiles", "USERPROFILE"):
            folder = os.environ.get(variable)
            if folder and Path(filename).is_relative_to(folder):
                return f"%{variable}%\\" + str(Path(filename).relative_to(folder))
        return str(filename)
    text = content(TEMPLATES / "codex-cli.cmd").replace("@NODE@", portable(node)).replace("@CODEX_JS@", portable(js))
    return text.replace("\n", "\r\n").encode("utf-8")


def exists(path):
    return os.path.lexists(path)


def same(path, target):
    return path.exists() and target.exists() and path.samefile(target)


def create_link(path, target):
    if WINDOWS:
        env = dict(os.environ, SKILLS_SOURCE=str(target), SKILLS_DEST=str(path))
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                        "$ErrorActionPreference='Stop'; New-Item -ItemType Junction "
                        "-Path $env:SKILLS_DEST -Target $env:SKILLS_SOURCE | Out-Null"],
                       env=env, check=True)
    else:
        path.symlink_to(target, target_is_directory=target.is_dir())
    if not same(path, target):
        raise ValueError(f"Unexpected link target: {path}")


def content(path):
    return path.read_text(encoding="utf-8-sig") if path.exists() else ""


class Restore:
    def __init__(self, args):
        self.args = args
        self.home = args.home.resolve()
        self.wh = self.home if WINDOWS else (args.windows_home or windows_home()).resolve()
        self.writes = {}
        self.links = {}
        self.repairs = {}
        self.errors = []
        self.gaps = []
        self.saved = self.home / ".codex-skills/backups" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")

    def missing(self, issue):
        self.gaps.append(issue)

    def ready(self, path):
        return path.is_file() or path in self.writes

    def file(self, path, data, *, update=False, executable=False):
        if exists(path) and (extras.linked(path) or not path.is_file()):
            self.errors.append(f"Protected link or non-file: {path}")
            return
        old = path.read_bytes() if path.exists() else None
        if old == data:
            return
        if old is not None and not update:
            print(f"KEEP existing {path}")
            return
        if not path.parent.resolve().is_relative_to(self.home):
            self.errors.append(f"Outside destination home: {path}")
            return
        self.writes[path] = (old, data, executable)

    def link(self, path, target):
        required = [target] if target.name == "AGENTS.md" else [target / "SKILL.md"]
        if target == ROOT / "skills/work":
            required.extend(target / name for name in WORK_FILES)
        missing = [source for source in required if not self.ready(source)]
        if missing:
            for source in missing:
                self.missing(f"Missing link source: {source}")
            return
        if same(path, target):
            return
        if not path.parent.resolve().is_relative_to(self.home):
            self.errors.append(f"Outside destination home: {path}")
            return
        if exists(path):
            if not self.args.repair_links or not extras.linked(path) or path.exists():
                self.errors.append(f"Occupied link destination: {path}")
                return
            self.repairs[path] = os.readlink(path)
        self.links[path] = target

    def profile(self, name, home, mo2, build_root=None):
        cfg = home / "config.toml"
        original = content(cfg)
        target = build(name, self.args, self.wh, mo2, self.missing, self.ready)
        if name == "windows" and not original.strip() and not self.args.match_access:
            target.update(approval_policy="on-request", sandbox_mode="workspace-write")
        candidate = merge(original, target, self.missing)
        if candidate != original:
            self.file(cfg, candidate.encode("utf-8"), update=True)
        agents = home / "AGENTS.md"
        if name == "wsl":
            self.link(agents, self.wh / ".codex/AGENTS.md")
        else:
            src = TEMPLATES / ("AGENTS.isolated.md" if name == "isolated" else "AGENTS.md")
            text = content(src)
            if name == "windows" and mo2:
                text = text.replace("공유 환경에서 MO2·게임", chr(96) + str(mo2) + chr(96) + "에서 MO2·게임")
            if name == "windows" and build_root:
                text = text.replace("공용 빌드 폴더에 프로젝트별로", f"`{build_root}\\<프로젝트>`에")
            if content(agents).strip() != text.strip():
                self.file(agents, text.encode("utf-8"), update=self.args.replace_guidance)

    def windows_team(self):
        source = TEMPLATES / "windows-team"
        dest = self.home / ".codex"
        for rel in ("agents/sol_worker.toml", "agents/sol_deep.toml", "agents/astra_review.toml",
                    "skills/codex-team/SKILL.md", "skills/codex-team/agents/openai.yaml",
                    "skills/codex-team/scripts/consult.ps1"):
            self.file(dest / rel, (source / rel).read_bytes())
        if self.args.auto_consult:
            self.file(dest / "auto-consult.txt", b"opus neon\n")
        handoff = self.home / ".agents/skills/paseo-handoff"
        if (handoff / "SKILL.md").is_file():
            self.file(handoff / "agents/openai.yaml", (source / "handoff.yaml").read_bytes())

    def plan(self):
        if not self.saved.resolve().is_relative_to(self.home):
            raise ValueError("Backup path must stay inside the destination home.")
        if not WINDOWS and not self.wh.is_dir():
            raise ValueError("Check --windows-home and install the Windows side first.")
        prefs = self.wh / ".codex-skills/paths.json"
        paths = json.loads(content(prefs)) if prefs.is_file() else {}
        if self.args.mo2_root:
            root = mounted(self.args.mo2_root)
            if paths.get("mo2_root") and Path(paths["mo2_root"]) != root:
                raise ValueError("MO2 already configured. Review paths.json and MCP registrations together.")
            paths["mo2_root"] = str(root)
        if self.args.test_profile:
            paths["test_profile"] = self.args.test_profile
        if self.args.mo2_root or self.args.test_profile:
            if not WINDOWS or not paths.get("mo2_root"):
                raise ValueError("Specify --mo2-root and --test-profile on Windows.")
            self.file(prefs, (json.dumps(paths, ensure_ascii=False, indent=2) + "\n").encode(), update=True)
        mo2 = mounted(paths["mo2_root"]) if paths.get("mo2_root") else None
        skills = self.home / ".agents/skills"
        for name in OWN:
            self.link(skills / name, ROOT / "skills" / name)
        if self.args.full:
            extras.prepare(self)
        build_root = paths.get("skyrim_build_root") if WINDOWS else None
        if build_root:
            if not isinstance(build_root, str) or not Path(build_root).is_absolute() or any(
                c in build_root for c in "\n\r`"
            ):
                raise ValueError("Use an absolute Windows folder for skyrim_build_root.")
            build_root = Path(build_root)
        self.profile(extras.SIDE, self.home / ".codex", mo2, build_root)
        if WINDOWS:
            self.windows_team()
            self.profile("isolated", self.home / ".codex-cli", None)
            launcher = self.home / ".codex-cli-bin/codex-cli.cmd"
            if not launcher.is_file():
                self.file(launcher, isolated_launcher())
        else:
            self.file(self.home / ".local/bin/codex", (TEMPLATES / "codex-wsl").read_bytes(), executable=True)
        for folder in [skills, self.home / ".codex/skills", self.home / ".codex-cli/skills"]:
            if folder.is_dir():
                for p in folder.iterdir():
                    if extras.linked(p) and not p.exists() and p not in self.links:
                        self.errors.append(f"Broken link: {p}")
        for path, (old, _, _) in self.writes.items():
            print("UPDATE" if old is not None else "CREATE", path.relative_to(self.home))
        for path in self.links:
            print("REPAIR" if path in self.repairs else "LINK", path.relative_to(self.home))
        for issue in self.gaps:
            print("REVIEW", issue)
        for issue in self.errors:
            print("BLOCKED", issue)
        print(f"{extras.SIDE}: {len(self.writes)} files, {len(self.links)} links pending, "
              f"{len(self.gaps)} to review, {len(self.errors)} blocked")

    def apply(self):
        for path, (old, data, executable) in self.writes.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            if old is None:
                with path.open("xb") as stream:
                    stream.write(data)
                path.chmod(0o700 if executable else 0o600)
            else:
                if extras.linked(path) or old != path.read_bytes():
                    raise ValueError(f"File changed during restore: {path}")
                copy = self.saved / path.relative_to(self.home)
                copy.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                with copy.open("xb") as stream:
                    stream.write(old)
                copy.chmod(0o600)
                print("BACKUP", copy)
                with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                    f.write(data)
                tmp = Path(f.name)
                try:
                    if extras.linked(path) or path.read_bytes() != old:
                        raise ValueError(f"Concurrent edit: {path}")
                    os.replace(tmp, path)
                finally:
                    tmp.unlink(missing_ok=True)
        for path, target in self.links.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            if path not in self.repairs:
                create_link(path, target)
                continue
            if path.exists() or os.readlink(path) != self.repairs[path]:
                raise ValueError(f"Link changed during restore: {path}")
            prior = self.saved / path.relative_to(self.home)
            prior.parent.mkdir(parents=True, exist_ok=True)
            path.rename(prior)
            try:
                create_link(path, target)
            except Exception:
                if not exists(path):
                    prior.rename(path)
                raise
            print("PREVIOUS LINK", prior)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["plan", "check", "apply", "snapshot"], default="plan", nargs="?")
    parser.add_argument("--home", type=Path, default=Path.home(), help="destination OS home")
    parser.add_argument("--windows-home", type=Path, help="mounted Windows user folder in WSL")
    parser.add_argument("--full", action="store_true", help="include external skills, plugins and local MCPs")
    parser.add_argument("--bundle", type=Path, help="root folder for the private companion snapshot")
    parser.add_argument("--mo2-root", help="Windows MO2 directory")
    parser.add_argument("--test-profile", help="optional MO2 test profile hint")
    parser.add_argument("--model", help="model available on your account")
    parser.add_argument("--auto-consult", action="store_true",
                        help="Windows: preapprove task excerpts for Claude Opus and Gemini Neon consultation")
    parser.add_argument("--replace-guidance", action="store_true", help="back up and replace existing AGENTS.md")
    parser.add_argument("--repair-links", action="store_true", help="move aside only dangling managed links")
    parser.add_argument("--match-access", action="store_true",
                        help="Windows only: restore unrestricted access and no prompts on a fresh profile")
    args = parser.parse_args()
    if (args.match_access or args.auto_consult) and not WINDOWS:
        parser.error("--match-access and --auto-consult are Windows only.")
    if args.bundle:
        args.bundle = args.bundle.resolve() / extras.SIDE
        if args.bundle.is_relative_to(ROOT):
            parser.error("Keep private backups outside this checkout.")
        args.full = True
    if args.mode == "snapshot":
        if not args.bundle:
            parser.error("Provide --bundle outside the repository.")
        extras.snapshot(args.home.resolve(), args.bundle)
        return 0
    if args.home.resolve().is_relative_to(ROOT):
        parser.error("Use a home outside this checkout.")
    task = Restore(args)
    task.plan()
    if task.errors:
        return 1
    if args.mode == "apply":
        task.apply()
        task = Restore(args)
        task.plan()
    if args.mode != "plan" and (task.errors or task.gaps or task.writes or task.links):
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(f"Restore failed: {error}")
