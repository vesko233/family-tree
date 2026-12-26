#!/bin/zsh -f
# Finder and Terminal use the same project-local build environment.
set -eu
cd -- "${0:A:h}"
if (( $# > 1 )) || [[ -n "${1:-}" && "$1" != --check ]]; then
  print -u2 "Usage: ./Build.command [--check]"
  exit 2
fi
source ./src/python.zsh

if ! /usr/bin/xcrun --find lipo >/dev/null 2>&1; then
  print -u2 "Install the Apple Command Line Tools with xcode-select --install, then retry."
  exit 1
fi

if [[ ! -x .build-env/bin/python3 ]]; then
  "$interpreter" -I -B -m venv .build-env
fi
python=.build-env/bin/python3
if ! "$python" -I -B -c 'import PyInstaller; assert PyInstaller.__version__.startswith("6.")' 2>/dev/null; then
  "$python" -I -B -m pip --disable-pip-version-check install 'pyinstaller>=6.16,<7'
fi
"$python" -I -B -c 'import tkinter, PyInstaller; print("Tk", tkinter.TkVersion, "· PyInstaller", PyInstaller.__version__)'

if [[ "${1:-}" == --check ]]; then
  print "Build tools are ready."
  exit 0
fi

"$python" -I -B -m PyInstaller --clean --noconfirm src/FamilyTree.spec
app="dist/Family Tree.app"
/usr/bin/codesign --verify --deep --strict "$app"
/usr/bin/ditto -c -k --norsrc --noextattr --keepParent "$app" "dist/Family Tree.zip"
"$python" -I -B src/install_app.py
print "Installed: $HOME/Applications/Family Tree.app"
print "ZIP:       $PWD/dist/Family Tree.zip"
if [[ -t 1 ]]; then
  /usr/bin/open -R "$HOME/Applications/Family Tree.app"
fi
