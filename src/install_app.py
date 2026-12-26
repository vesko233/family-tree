"""Install the verified macOS build in the current user's Applications folder."""

import ctypes
import os
import plistlib
import subprocess
import tempfile
from pathlib import Path

APP_NAME = "Family Tree.app"
BUNDLE_ID = "local.familytree.editor"


def check_bundle(app):
    if app.is_dir() and not app.is_symlink():
        with (app / "Contents" / "Info.plist").open("rb") as info:
            metadata = plistlib.load(info)
            if isinstance(metadata, dict) and metadata.get("CFBundleIdentifier") == BUNDLE_ID:
                return
    raise ValueError(f"Expected a Family Tree application at {app}.")


def wait_for_quit():
    # Let the user save in the editor before replacing its files.
    script = """
        ObjC.import("AppKit")
        function run(args) {
            const host = Application.currentApplication()
            host.includeStandardAdditions = true
            while ($.NSRunningApplication.runningApplicationsWithBundleIdentifier(args[0]).count > 0) {
                host.displayDialog(
                    "Save your edits and quit Family Tree, then click Continue to install the update.",
                    {buttons: ["Cancel", "Continue"], defaultButton: "Continue"}
                )
            }
        }
    """
    subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", script, BUNDLE_ID], check=True)


def swap_apps(staged, installed):
    # macOS swaps both directories in one operation. On failure both stay in place.
    rename_swap = 0x00000002  # RENAME_SWAP in sys/stdio.h
    rename = ctypes.CDLL(None, use_errno=True).renamex_np
    rename.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(os.fsencode(staged), os.fsencode(installed), rename_swap) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), installed)


def install(source, applications):
    applications.mkdir(parents=True, exist_ok=True)
    target = applications / APP_NAME
    with tempfile.TemporaryDirectory(dir=applications, prefix=".family-tree-") as folder:
        staged = Path(folder) / APP_NAME
        subprocess.run(["/usr/bin/ditto", source, staged], check=True)
        check_bundle(staged)
        subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", staged], check=True)
        if target.exists() or target.is_symlink():
            check_bundle(target)
            wait_for_quit()
            swap_apps(staged, target)
        else:
            staged.rename(target)


if __name__ == "__main__":
    try:
        install(Path(__file__).resolve().parents[1] / "dist" / APP_NAME, Path.home() / "Applications")
    except (OSError, ValueError, plistlib.InvalidFileException, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Couldn’t install Family Tree. {exc}") from exc
