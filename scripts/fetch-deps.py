"""Cache the exact release archives for offline restoration. Does not execute installers."""
from pathlib import Path
import argparse
import hashlib
import os
import shutil
import tempfile
import urllib.request

PACKAGES = {
    "Avick3110/houseCARL/releases/download/v2.1.2/houseCARL-2.1.2.zip":
        "4e69494cc4cadd1e040a0762318d6e0ad0ac7082f68c413ffa96e8fbd879be96",
    "LaurieWired/GhidraMCP/releases/download/2.0/GhidraMCP-release-2-0.zip":
        "ebf904fd6782e429e95a60a24fe0724b20c0acb2dedb304135a5281f6b5f2e72",
    "alandtse/devbench/releases/download/v1.41.0/devbench-v1.41.0.7z":
        "a8f762f61a4a7fb9874dd1ad587ceff09ec1f4b28525d47a6053736dbad89d2e",
    "servaltullius/SPS-DevBench-Controls/releases/download/v1.1.0/SPSControls-1.1.0-candidate.zip":
        "57957f1c42ec0539fe6d3646cd09c0df270a6e08f1a5db4e05c4fae4ffa7312d",
}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(folder, check):
    for release, expected in PACKAGES.items():
        dest = folder / Path(release).name
        if not check and not os.path.lexists(dest):
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                tmpfile = Path(tmp) / "download"
                with urllib.request.urlopen("https://github.com/" + release, timeout=90) as stream:
                    with tmpfile.open("xb") as f:
                        shutil.copyfileobj(stream, f)
                if digest(tmpfile) != expected:
                    raise ValueError("Unexpected release digest: " + dest.name)
                with dest.open("xb") as f, tmpfile.open("rb") as src:
                    shutil.copyfileobj(src, f)
        if not dest.is_file() or dest.is_symlink() or digest(dest) != expected:
            raise ValueError("Missing or modified archive: " + dest.name)
        print("OK", dest.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--check", action="store_true", help="verify offline")
    options = parser.parse_args()
    folder = (options.bundle / "packages").resolve()
    if folder.is_relative_to(Path(__file__).resolve().parents[1]):
        parser.error("Specify a folder outside the repository.")
    fetch(folder, options.check)
