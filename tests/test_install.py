from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(module)
    return module


installer = load("codex_meter_install", "install.py")
uninstaller = load("codex_meter_uninstall", "uninstall.py")


class InstallLifecycleTests(unittest.TestCase):
    def test_release_version_is_consistent(self):
        yaml_version = next(
            line.split(":", 1)[1].strip()
            for line in (ROOT / "backend" / "plugin.yaml").read_text(encoding="utf-8").splitlines()
            if line.startswith("version:")
        )
        manifest_version = json.loads(
            (ROOT / "backend" / "dashboard" / "manifest.json").read_text(encoding="utf-8")
        )["version"]
        self.assertEqual(installer.VERSION, yaml_version)
        self.assertEqual(installer.VERSION, manifest_version)
        self.assertIn(f"v{installer.VERSION}", (ROOT / "plugin.js").read_text(encoding="utf-8"))
        release_version = json.loads((ROOT / "release-manifest.json").read_text(encoding="utf-8"))["version"]
        self.assertEqual(installer.VERSION, release_version)

    def test_exact_inventory_status(self):
        listing = (
            "enabled      user 0.2.1 codex-usage-meter-old\n"
            "not enabled  user 0.2.1 codex-usage-meter\n"
        )
        self.assertEqual(installer.plugin_status(listing), "not enabled")
        self.assertEqual(uninstaller.plugin_status(listing), "not enabled")

    def test_copy_install_is_idempotent_and_private_path_free(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "hermes"
            first = installer.install(home, copy_only=True)
            second = installer.install(home, copy_only=True)
            self.assertIsNone(first["backup"])
            self.assertIsNone(second["backup"])
            self.assertEqual(second["operation"], "noop")
            self.assertTrue((home / "desktop-plugins" / installer.PLUGIN_ID / "plugin.js").is_file())
            manifest_path = home / "plugins" / installer.PLUGIN_ID / "install-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            serialized = json.dumps(manifest)
            self.assertNotIn(str(home), serialized)
            self.assertNotIn("source_root", serialized.lower())
            self.assertTrue(manifest["files"])

    def test_reversible_uninstall(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "hermes"
            installer.install(home, copy_only=True)
            result = uninstaller.uninstall(home, copy_only=True)
            self.assertEqual(result["removed"], 2)
            self.assertIsNotNone(result["backup"])
            self.assertFalse((home / "desktop-plugins" / installer.PLUGIN_ID).exists())
            self.assertFalse((home / "plugins" / installer.PLUGIN_ID).exists())

    def test_failed_copy_restores_previous_install(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "hermes"
            installer.install(home, copy_only=True)
            desktop = home / "desktop-plugins" / installer.PLUGIN_ID
            marker = desktop / "previous.txt"
            marker.write_text("preserve", encoding="utf-8")
            real_copytree = installer.shutil.copytree
            failed = False

            def fail_backend_once(source, destination, *args, **kwargs):
                nonlocal failed
                if Path(source) == installer.ROOT / "backend" and not failed:
                    failed = True
                    raise OSError("simulated failure")
                return real_copytree(source, destination, *args, **kwargs)

            with patch.object(installer.shutil, "copytree", side_effect=fail_backend_once):
                with self.assertRaisesRegex(RuntimeError, "current install is unchanged"):
                    installer.install(home, copy_only=True)
            self.assertEqual(marker.read_text(encoding="utf-8"), "preserve")

    def test_downgrade_is_blocked_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "hermes"
            installer.install(home, copy_only=True)
            manifest_path = home / "plugins" / installer.PLUGIN_ID / "install-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["version"] = "9.0.0"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "newer version"):
                installer.install(home, copy_only=True)

    def test_root_home_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "filesystem root"):
            installer._validate_home(Path(Path.cwd().anchor))
        with self.assertRaisesRegex(RuntimeError, "filesystem root"):
            uninstaller._validate_home(Path(Path.cwd().anchor))

    def test_linked_plugin_directory_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "hermes"
            outside = root / "outside"
            outside.mkdir()
            target = home / "desktop-plugins" / installer.PLUGIN_ID
            target.parent.mkdir(parents=True)
            try:
                os.symlink(outside, target, target_is_directory=True)
            except OSError as exc:
                self.skipTest(f"symlink creation is unavailable: {exc}")
            with self.assertRaisesRegex(RuntimeError, "linked plugin directory"):
                installer.install(home, copy_only=True)
            with self.assertRaisesRegex(RuntimeError, "linked plugin directory"):
                uninstaller.uninstall(home, copy_only=True)

    @unittest.skipUnless(os.name == "nt", "Windows junction coverage")
    def test_junction_plugin_containers_are_rejected(self):
        for container in ("desktop-plugins", "plugins", "backups", ".codex-usage-meter-staging"):
            with self.subTest(container=container), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                home = root / "hermes"
                outside = root / "outside"
                home.mkdir()
                outside.mkdir()
                linked = home / container
                result = subprocess.run(
                    ["cmd", "/c", "mklink", "/J", str(linked), str(outside)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if result.returncode != 0:
                    self.skipTest(f"junction creation is unavailable: {result.stderr or result.stdout}")
                with self.assertRaisesRegex(RuntimeError, "linked"):
                    installer.install(home, copy_only=True)
                if container in {"desktop-plugins", "plugins", "backups"}:
                    with self.assertRaisesRegex(RuntimeError, "linked"):
                        uninstaller.uninstall(home, copy_only=True)

    def test_subprocess_environment_excludes_unrelated_secrets(self):
        with patch.dict(os.environ, {"PRIVATE_TEST_SECRET": "must-not-pass", "PATH": os.environ.get("PATH", "")}, clear=False):
            self.assertNotIn("PRIVATE_TEST_SECRET", installer._subprocess_env(Path("synthetic-home")))
            self.assertNotIn("PRIVATE_TEST_SECRET", uninstaller._subprocess_env(Path("synthetic-home")))

    def test_version_parser(self):
        self.assertEqual(installer._parse_version("codex-cli 0.130.2"), (0, 130, 2))
        self.assertIsNone(installer._parse_version("unknown"))

    def test_enablement_never_requests_tool_override_authority(self):
        completed = subprocess.CompletedProcess(["hermes"], 0, "enabled", "")
        with patch.object(installer, "_inventory_status", side_effect=["not enabled", "enabled"]), patch.object(
            installer, "_run", return_value=completed
        ) as run:
            installer._enable_backend("hermes", Path("synthetic-home"))
        command = run.call_args.args[0]
        self.assertIn("--no-allow-tool-override", command)
        self.assertNotIn("--allow-tool-override", command)

    def test_uninstall_blocks_when_backend_inventory_cannot_be_verified(self):
        responses = [
            subprocess.CompletedProcess(["hermes", "plugins", "disable"], 1, "", "failed"),
            subprocess.CompletedProcess(["hermes", "plugins", "list"], 0, "", ""),
        ]
        with patch.object(uninstaller.shutil, "which", return_value="hermes"), patch.object(
            uninstaller, "_run", side_effect=responses
        ):
            with self.assertRaisesRegex(RuntimeError, "left untouched"):
                uninstaller.disable(Path("synthetic-home"), backend_exists=True)


if __name__ == "__main__":
    unittest.main()
