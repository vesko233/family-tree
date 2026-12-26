import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import install_app


@unittest.skipUnless(sys.platform == "darwin", "Uses macOS app bundles and atomic swaps")
class InstallTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.source = root / "dist" / install_app.APP_NAME
        self.target = root / "Applications" / install_app.APP_NAME
        contents = self.source / "Contents"
        (contents / "MacOS").mkdir(parents=True)
        (contents / "Resources").mkdir()
        info = {"CFBundleIdentifier": install_app.BUNDLE_ID,
                "CFBundleExecutable": "Example", "CFBundlePackageType": "APPL"}
        (contents / "Info.plist").write_bytes(plistlib.dumps(info))
        shutil.copyfile("/bin/echo", contents / "MacOS" / "Example")
        (contents / "MacOS" / "Example").chmod(0o755)
        subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", self.source],
                       check=True, capture_output=True)
        self.old = self.target / "Contents" / "Resources" / "obsolete"

    def install(self):
        install_app.install(self.source, self.target.parent)

    @patch("src.install_app.wait_for_quit")
    def test_install_then_replace_entire_bundle(self, wait):
        self.install()
        wait.assert_not_called()
        self.old.touch()
        self.install()
        wait.assert_called_once()
        self.assertFalse(self.old.exists())
        self.assertTrue(self.source.is_dir())
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])
        subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", self.target], check=True)

    def test_invalid_signature_preserves_installed_app(self):
        self.install()
        self.old.touch()
        (self.source / "Contents" / "Resources" / "unexpected").touch()
        with self.assertRaises(subprocess.CalledProcessError):
            self.install()
        self.assertTrue(self.old.exists())

    def test_rejects_unrelated_app_and_symlink(self):
        self.target.mkdir(parents=True)
        info = self.target / "Contents" / "Info.plist"
        info.parent.mkdir()
        info.write_bytes(plistlib.dumps({"CFBundleIdentifier": "other.app"}))
        with self.assertRaises(ValueError):
            self.install()
        self.assertTrue(info.is_file())
        self.target.rename(self.target.parent / "Other.app")
        self.target.symlink_to(self.source)
        with self.assertRaises(ValueError):
            self.install()
        self.assertTrue(self.target.is_symlink())

    @patch("src.install_app.wait_for_quit")
    def test_failed_swap_preserves_previous_app(self, wait):
        self.install()
        self.old.touch()
        with patch("src.install_app.swap_apps", side_effect=OSError("Busy")):
            with self.assertRaises(OSError):
                self.install()
        self.assertTrue(self.old.exists())
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])
