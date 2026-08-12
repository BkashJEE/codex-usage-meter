#!/usr/bin/env python
"""Cross-platform JavaScript syntax check used by CI."""
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
result = subprocess.run(
    ["node", "--input-type=module", "--check"],
    input=(ROOT / "plugin.js").read_text(encoding="utf-8"),
    text=True,
    check=False,
)
raise SystemExit(result.returncode)
