"""Make a single UTF-8 document with only inline assets. No browser dependencies."""

import base64
import json
from pathlib import Path

from family import photo_paths, validate

RESOURCES = Path(__file__).resolve().parent
TEMPLATES = RESOURCES / "templates"


def render(family, read_photo):
    validate(family)
    pictures = {}
    for path in sorted(photo_paths(family)):
        encoded = base64.b64encode(read_photo(path)).decode("ascii")
        pictures[path] = "data:image/png;base64," + encoded

    payload = json.dumps({**family, "images": pictures}, ensure_ascii=False, separators=(",", ":"))
    # The HTML parser treats a closing script tag specially even inside JSON.
    for char in "<>&\u2028\u2029":
        payload = payload.replace(char, f"\\u{ord(char):04x}")

    def resource(name):
        return (TEMPLATES / name).read_text(encoding="utf-8")

    html = resource("tree.html").replace("/* TREE_CSS */", resource("tree.css"))
    html = html.replace("/* TREE_JS */", resource("tree.js"))
    return html.replace("<!-- FAMILY_DATA -->", payload).encode("utf-8")
