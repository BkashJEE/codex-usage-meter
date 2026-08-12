#!/usr/bin/env python
"""Create a deterministic release ZIP and SHA256SUMS file."""
from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
MANIFEST = ROOT / "release-manifest.json"
FIXED_TIME = (2026, 1, 1, 0, 0, 0)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    version = manifest["version"]
    archive = DIST / f"codex-usage-meter-v{version}.zip"
    DIST.mkdir(parents=True, exist_ok=True)
    prefix = f"codex-usage-meter-v{version}/"
    paths = [Path(row["path"]) for row in manifest["files"]] + [Path("release-manifest.json")]
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for relative in sorted(paths, key=lambda item: item.as_posix()):
            source = ROOT / relative
            info = zipfile.ZipInfo(prefix + relative.as_posix(), FIXED_TIME)
            info.create_system = 3
            info.compress_type = zipfile.ZIP_DEFLATED
            mode = 0o100755 if relative.as_posix() == "install.sh" else 0o100644
            info.external_attr = mode << 16
            bundle.writestr(info, source.read_bytes())
    checksums = DIST / "SHA256SUMS.txt"
    with checksums.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(f"{digest(archive)}  {archive.name}\n")
    print(archive)
    print(checksums)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
