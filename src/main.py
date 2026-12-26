"""Family Tree for macOS. Editable files always live outside the code bundle."""

import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from src.data_manager import FamilyStore
from src.gui import start


def main():
    os.umask(0o077)
    root = tk.Tk(className="Family Tree")
    root.withdraw()
    try:
        if sys.version_info < (3, 11):
            raise ValueError("Install Python 3.11 or newer for macOS, then open Family Tree again.")
        start(root, FamilyStore(Path.home() / "FamilyTree"))
    except (OSError, ValueError, tk.TclError) as exc:
        messagebox.showerror("Couldn’t open Family Tree", str(exc), parent=root)
        root.destroy()
        return
    root.mainloop()


if __name__ == "__main__":
    main()
