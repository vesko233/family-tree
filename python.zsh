# Shared interpreter lookup for Finder and Terminal. Run from the project folder.
setopt null_glob
candidates=(
  .build-env/bin/python3
  .venv/bin/python3
  "${commands[python3]:-}"
  /Library/Frameworks/Python.framework/Versions/Current/bin/python3
  /opt/homebrew/bin/python3
  /usr/local/bin/python3
  /Library/Frameworks/Python.framework/Versions/3.*/bin/python3(NOn)
  /opt/homebrew/bin/python3.<->(NOn)
  /usr/local/bin/python3.<->(NOn)
  /opt/homebrew/opt/python@3.*/bin/python3.<->(NOn)
  /usr/local/opt/python@3.*/bin/python3.<->(NOn)
)
for interpreter in "$candidates[@]"; do
  [[ -x "$interpreter" && -f "$interpreter" && "$interpreter" != /usr/bin/python3 ]] || continue
  if "$interpreter" -I -B -c 'import sys, tkinter; sys.exit(sys.version_info < (3, 11) or tkinter.TkVersion < 8.6)' 2>/dev/null; then
    return 0
  fi
done
print -u2 "Family Tree requires Python 3.11+ with Tk. Install the macOS Python package from python.org."
/usr/bin/osascript -e 'display alert "Family Tree needs Python" message "Install Python 3.11 or newer from the macOS installer at python.org and try again." as warning'
return 1
