"""Compare local Git inputs and explicitly named files without changing the index."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


def git(*args):
    return subprocess.check_output(["git", "--no-optional-locks", *args])


def fingerprint(path, recursive=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return {"link": os.readlink(path)}
    if stat.S_ISREG(info.st_mode):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()
    if stat.S_ISDIR(info.st_mode) and recursive:
        return {p.name: fingerprint(p, True) for p in sorted(path.iterdir())}
    raise ValueError(f"Unsupported path: {path}. Check nested repositories separately or watch a regular file.")


def snapshot(root, artifacts, watch, previous=None):
    index = git("ls-files", "--stage", "-z")
    if any(row.startswith(b"160000 ") for row in index.split(b"\0")):
        raise ValueError("Submodules require separate verification")
    status = git("status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all")
    changes = {}
    for row in status.split(b"\0"):
        if row:
            name = row[3:].decode("utf-8")
            changes[name] = [row[:2].decode(), fingerprint(root / name)]
    # Follow only explicitly selected roots. Never scan a replacement target during verification.
    targets = {}
    watched = {}
    for name in watch:
        path = Path(name)
        resolved = path.resolve()
        if resolved != path:
            targets[name] = str(resolved)
        if previous is not None and targets.get(name) != previous.get(name):
            watched[name] = None
        else:
            watched[name] = fingerprint(resolved, True)
    return {
        "version": 1, "root": str(root),
        "head": git("rev-parse", "--revs-only", "HEAD").decode().strip(),
        "index": hashlib.sha256(index).hexdigest(), "changes": changes,
        "artifacts": {p: fingerprint(Path(p)) for p in artifacts},
        "watch": watched, "watch_targets": targets,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    capture = sub.add_parser("capture")
    capture.add_argument("file")
    capture.add_argument("--artifact", action="append", default=[], type=Path)
    capture.add_argument("--watch", action="append", default=[], type=Path)
    sub.add_parser("verify").add_argument("file")
    args = parser.parse_args()
    root = Path(git("rev-parse", "--show-toplevel").decode("utf-8").rstrip("\n")).resolve()
    output = Path(args.file).absolute()
    if args.action == "capture":
        watch = [str(p.absolute()) for p in args.watch]
        artifacts = [str(p.absolute()) for p in args.artifact]
        if args.file != "-" and any(output.resolve().is_relative_to(p.resolve()) for p in [root, *args.watch]):
            raise ValueError("Save the checkpoint outside the repository and watched paths")
        os.chdir(root)
        state = snapshot(root, artifacts, watch)
        for name, value in state["artifacts"].items():
            if not isinstance(value, str):
                raise ValueError(f"Missing artifact or link: {name}")
        data = json.dumps(state, indent=2, sort_keys=True)
        if args.file == "-":
            print(data)
        else:
            with output.open("x", encoding="utf-8") as stream:
                stream.write(data + "\n")
        return 0
    before = json.loads(sys.stdin.read() if args.file == "-" else output.read_text(encoding="utf-8-sig"))
    if not isinstance(before, dict) or before.get("version") != 1 or before.get("root") != str(root):
        raise ValueError("Invalid checkpoint or different repository")
    for key in ("watch", "artifacts", "changes"):
        if not isinstance(before.get(key), dict):
            raise ValueError(f"Invalid {key}")
    for name in (*before["watch"], *before["artifacts"]):
        if not Path(name).is_absolute():
            raise ValueError("Expected absolute checkpoint paths")
    for digest in [before["index"], *before["artifacts"].values()]:
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("Invalid SHA-256 in checkpoint")
    before.setdefault("watch_targets", {})
    if not isinstance(before["watch_targets"], dict):
        raise ValueError("Invalid watch targets")
    os.chdir(root)
    after = snapshot(root, before["artifacts"], before["watch"], before["watch_targets"])
    diff = {}
    for key, value in after.items():
        if before[key] != value:
            if isinstance(value, dict):
                old = before[key]
                diff[key] = sorted((value.keys() ^ old.keys()) |
                                   {k for k in value.keys() & old.keys() if value[k] != old[k]})
            else:
                diff[key] = True
    print(json.dumps(diff))
    return int(bool(diff))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print(f"Checkpoint error: {exc}", file=sys.stderr)
        sys.exit(2)
