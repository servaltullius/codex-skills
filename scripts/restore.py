#!/usr/bin/env python3
"""Restore a Windows checkout and its WSL companion, with a read-only plan by default."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib

import extras
import tuning
from profiles import WINDOWS, TEMPLATES, build, merge, mounted, windows_home

ROOT = TEMPLATES.parent
OWN = ("design-direction", "evidence-debug", "interview-me", "jungbung-voice",
       "nexus-api", "opus-final-review", "skyrim-devbench", "work")
DESIGN_FILES = ("references/interfaces.md", "references/publications.md", "references/scenes.md", "references/system.md",
                "scripts/palettes.py", "scripts/contrast.py", "scripts/audit.cjs", "scripts/check-copy.cjs",
                "scripts/check-order.py")
INTERVIEW_FILES = ("references/example.md", "references/handoff.md", "LICENSE-original.txt")
WORK_FILES = ("references/checkpoint.md", "references/evaluation.md",
              "references/lifecycle.md", "references/operations.md",
              "references/performance.md", "references/refactoring.md",
              "references/verification.md", "scripts/checkpoint.py")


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
        self.wh = self.home if WINDOWS or args.agents_only else (args.windows_home or windows_home()).resolve()
        self.writes = {}
        self.links = {}
        self.repairs = {}
        self.errors = []
        self.gaps = []
        self.saved = self.home / ".codex-skills/backups" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")

    def missing(self, issue):
        if issue not in self.gaps:
            self.gaps.append(issue)

    def ready(self, path):
        return path.is_file() or path in self.writes

    def file(self, path, data, *, update=False, executable=False, expected=...):
        if exists(path) and (extras.linked(path) or not path.is_file()):
            self.errors.append(f"Protected link or non-file: {path}")
            return
        old = path.read_bytes() if path.exists() else None
        if expected is not ... and old != expected:
            raise ValueError(f"File changed while planning: {path}")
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
        if target == ROOT / "skills/design-direction":
            required.extend(target / name for name in DESIGN_FILES)
        if target == ROOT / "skills/interview-me":
            required.extend(target / name for name in INTERVIEW_FILES)
        if target == ROOT / "skills/jungbung-voice":
            required.append(target / "references/usage.md")
        if target == ROOT / "skills/opus-final-review":
            required.append(target / "scripts/review.ps1")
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

    def profile(self, mo2):
        home = self.home / ".codex"
        cfg = home / "config.toml"
        original = content(cfg)
        target = build(extras.SIDE, self.args, self.wh, mo2, self.missing, self.ready)
        if WINDOWS and not original.strip() and not self.args.match_access and not self.args.current_profile:
            target.update(approval_policy="on-request", sandbox_mode="workspace-write")
        if self.args.current_profile:
            local = tomllib.loads(original)
            # Do not silently relax an existing profile that relies on implicit access defaults.
            for key in ("sandbox_mode", "approval_policy", "approvals_reviewer"):
                if local and key not in local:
                    self.missing(f"Existing profile has no explicit {key}")
            disabled = {e.get("name") or Path(e["path"]).parent.name for e in target["skills"]["config"]}
            active = (set(OWN) | set(extras.HOUSE) | {"refactor"}) - disabled
            managed = {root / n / "SKILL.md": n for n in active | disabled
                       for root in (self.home / ".agents/skills", self.home / ".codex/skills")}
            managed.update({ROOT / "skills" / n / "SKILL.md": n for n in OWN})
            for entry in local.get("skills", {}).get("config", []):
                skill = entry.get("name") or managed.get(Path(entry.get("path", "")))
                if skill in active and entry.get("enabled") is False:
                    self.missing(f"Active skill disabled: {skill}")
                elif skill in disabled and entry.get("enabled", True):
                    self.missing(f"Local skill enabled: {skill}")
        candidate = merge(original, target, self.missing)
        if candidate != original:
            self.file(cfg, candidate.encode("utf-8"), update=True)

    def guidance(self, paths):
        agents = self.home / ".codex/AGENTS.md"
        if not WINDOWS:
            self.link(agents, self.wh / ".codex/AGENTS.md")
            return
        text = (TEMPLATES / "AGENTS.md").read_text(encoding="utf-8-sig")
        build_root = paths.get("skyrim_build_root")
        if build_root:
            if not isinstance(build_root, str) or not Path(build_root).is_absolute() or any(
                c in build_root for c in "\n\r`"
            ):
                raise ValueError("Use an absolute Windows folder for skyrim_build_root.")
            text = text.replace(r"G:\skyrim-build\<프로젝트>", str(Path(build_root) / "<프로젝트>"), 1)
        if self.args.current_profile and agents.is_file() and not self.args.replace_guidance and content(agents) != text:
            self.missing("Existing global guidance differs. Review --replace-guidance.")
        self.file(agents, text.encode("utf-8"), update=self.args.replace_guidance)

    def agents(self):
        source = TEMPLATES / "windows-team/agents"
        dest = self.home / ".codex/agents"
        for name in ("sol_worker.toml", "sol_deep.toml", "astra_review.toml"):
            self.file(dest / name, (source / name).read_bytes(), update=self.args.replace_agents)

    def windows_team(self):
        source = TEMPLATES / "windows-team"
        dest = self.home / ".codex"
        team = ("skills/codex-team/SKILL.md", "skills/codex-team/agents/openai.yaml",
                "skills/codex-team/scripts/consult.ps1")
        if self.args.current_profile:
            # This profile keeps the skill off. Report an outdated copy without blocking the restore.
            # Checkouts can differ in line endings, so compare lines.
            for rel in team:
                copy = dest / rel
                current = (source / rel).read_bytes().splitlines()
                try:
                    if copy.is_file() and copy.read_bytes().splitlines() != current:
                        print(f"KEEP existing {copy}")
                except OSError as error:
                    print(f"KEEP existing {copy} (not compared: {error.strerror})")
            return
        for rel in team:
            self.file(dest / rel, (source / rel).read_bytes())
        if self.args.auto_consult:
            self.file(dest / "auto-consult.txt", b"opus neon\n")
        handoff = self.home / ".agents/skills/paseo-handoff"
        if (handoff / "SKILL.md").is_file():
            self.file(handoff / "agents/openai.yaml", (source / "handoff.yaml").read_bytes())

    def environment(self, prefs, paths):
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
        if self.args.current_profile:
            tuning.relay(self)
        self.profile(mo2)
        if WINDOWS or self.args.current_profile:
            self.agents()
        if WINDOWS:
            self.windows_team()
        else:
            self.file(self.home / ".local/bin/codex", (TEMPLATES / "codex-wsl").read_bytes(), executable=True)
        for folder in [skills, self.home / ".codex/skills"]:
            if folder.is_dir():
                for p in folder.iterdir():
                    if extras.linked(p) and not p.exists() and p not in self.links:
                        self.errors.append(f"Broken link: {p}")

    def plan_environment(self):
        if not WINDOWS and not self.wh.is_dir():
            raise ValueError("Check --windows-home and install the Windows side first.")
        prefs = self.wh / ".codex-skills/paths.json"
        paths = {}
        if (WINDOWS or not self.args.guidance_only) and prefs.is_file():
            paths = json.loads(content(prefs))
        if not self.args.guidance_only:
            self.environment(prefs, paths)
        self.guidance(paths)

    def check_backup(self):
        if not self.saved.resolve().is_relative_to(self.home):
            raise ValueError("Backup path must stay inside the destination home.")

    def plan(self):
        self.check_backup()
        if getattr(self.args, "runtime_only", False):
            tuning.plan(self)
        elif getattr(self.args, "skills_only", False):
            for name in ("design-direction", "interview-me"):
                self.link(self.home / ".agents/skills" / name, ROOT / "skills" / name)
            extras.prepare(self)
        elif self.args.agents_only:
            self.agents()
        else:
            self.plan_environment()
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
        self.check_backup()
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
    parser.add_argument("--current-profile", action="store_true",
                        help="full restore with unrestricted access, on-request auto review and current skill selection")
    parser.add_argument("--bundle", type=Path, help="root folder for the private companion snapshot")
    parser.add_argument("--mo2-root", help="Windows MO2 directory")
    parser.add_argument("--test-profile", help="optional MO2 test profile hint")
    parser.add_argument("--model", help="model available on your account")
    parser.add_argument("--auto-consult", action="store_true",
                        help="Windows: preapprove task excerpts for Claude Opus and Gemini Neon consultation")
    parser.add_argument("--guidance-only", action="store_true", help="restore only global AGENTS.md or its WSL link")
    parser.add_argument("--replace-guidance", action="store_true", help="Windows: back up and replace existing AGENTS.md")
    parser.add_argument("--skills-only", action="store_true",
                        help="restore just the nine revised skills, without changing profile or permissions")
    parser.add_argument("--agents-only", action="store_true", help="restore only the three personal agent roles")
    parser.add_argument("--runtime-only", action="store_true",
                        help="migrate recognized runtime settings and existing SE/AE17 registrations")
    parser.add_argument("--archive-legacy-app-ids", action="store_true",
                        help="Windows --runtime-only: comment out obsolete allow entries without granting access")
    parser.add_argument("--replace-relay", action="store_true",
                        help="Windows --runtime-only: install or back up and replace the shared Ghidra relay")
    parser.add_argument("--replace-agents", action="store_true", help="with --agents-only: back up and replace changed roles")
    parser.add_argument("--repair-links", action="store_true", help="move aside only dangling managed links")
    parser.add_argument("--match-access", action="store_true",
                        help="Windows only: restore unrestricted access and no prompts on a fresh profile")
    args = parser.parse_args()
    if args.archive_legacy_app_ids and not (WINDOWS and args.runtime_only):
        parser.error("--archive-legacy-app-ids requires Windows --runtime-only.")
    if args.replace_relay and not (WINDOWS and args.runtime_only):
        parser.error("--replace-relay requires Windows --runtime-only.")
    if args.runtime_only and (args.current_profile or args.skills_only or args.agents_only or args.guidance_only
            or args.full or args.replace_guidance or args.replace_agents or args.match_access or args.auto_consult
            or args.model or args.mo2_root or args.test_profile or args.bundle or args.repair_links
            or args.mode == "snapshot"):
        parser.error("--runtime-only cannot be combined with snapshot, profile or environment options.")
    if args.skills_only and (args.current_profile or args.agents_only or args.guidance_only or args.full
            or args.replace_guidance or args.match_access or args.auto_consult or args.model or args.mo2_root
            or args.test_profile or args.mode == "snapshot"):
        parser.error("--skills-only cannot be combined with snapshot, profile or environment options.")
    if args.current_profile:
        if args.match_access or args.auto_consult or args.mode == "snapshot":
            parser.error("--current-profile conflicts with --match-access, --auto-consult and snapshot.")
        args.full = True
    if args.replace_agents and not args.agents_only:
        parser.error("--replace-agents requires --agents-only.")
    if args.agents_only and (args.guidance_only or args.replace_guidance or args.repair_links):
        parser.error("--agents-only conflicts with --guidance-only, --replace-guidance and --repair-links.")
    if (args.guidance_only or args.agents_only) and (args.mode == "snapshot" or args.full or args.bundle
            or args.mo2_root or args.test_profile or args.model or args.auto_consult or args.match_access):
        parser.error("--guidance-only and --agents-only cannot be combined with snapshot or environment installation options.")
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
    if task.errors or ((args.current_profile or args.skills_only or args.runtime_only) and args.mode == "apply" and task.gaps):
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
