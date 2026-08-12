from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "privacy_audit.py"
spec = importlib.util.spec_from_file_location("codex_meter_privacy_audit", MODULE_PATH)
audit_module = importlib.util.module_from_spec(spec)
assert spec.loader
spec.loader.exec_module(audit_module)


class PublicTreePrivacyTests(unittest.TestCase):
    def test_public_tree_has_no_private_artifacts_or_paths(self):
        self.assertEqual(audit_module.audit(), [])


if __name__ == "__main__":
    unittest.main()
