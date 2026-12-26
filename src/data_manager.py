"""Local storage, portable photo imports, and complete snapshot backups."""

import fcntl
import json
import os
import shutil
import subprocess
import tempfile
import zipfile
import zlib
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

from . import generator
from .family import InvalidFamily, empty_family, photo_paths, validate

MAX_IMAGE = 24 * 1024 * 1024
MAX_JSON = 64 * 1024 * 1024
TIMESTAMP_FORMAT = "%Y-%m-%d_%H-%M-%S-%f"


def timestamp():
    return datetime.now().strftime(TIMESTAMP_FORMAT)


@contextmanager
def atomic_file(path):
    """Use a sibling temporary file so the final rename is on the same volume."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            yield out
            out.flush()
            os.fsync(out.fileno())
            out.close()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def write_bytes(path, data):
    with atomic_file(path) as out:
        out.write(data)


def unique_keys(items):
    result = {}
    for key, value in items:
        if key in result:
            raise InvalidFamily("There are duplicate entries in the family file.")
        result[key] = value
    return result


def decode(raw):
    if len(raw) > MAX_JSON:
        raise InvalidFamily("The family file exceeds the 64 MB text limit.")
    try:
        family = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys)
    except InvalidFamily:
        raise
    except (ValueError, RecursionError) as exc:
        raise InvalidFamily("The family file is damaged or incomplete.") from exc
    validate(family)
    # Older family files and ZIP snapshots predate this optional field.
    for person in family["people"].values():
        person.setdefault("middle_name", "")
    return family


def encode(family):
    validate(family)
    # Older readers require an exact key set. Omit blank middle names on disk.
    people = {}
    for key, person in family["people"].items():
        record = person.copy()
        if not record.get("middle_name"):
            record.pop("middle_name", None)
        people[key] = record
    raw = (json.dumps({**family, "people": people}, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(raw) > MAX_JSON:
        raise InvalidFamily("The text in this family exceeds the 64 MB file limit.")
    return raw


def check_photo(data):
    """Check normalized PNG structure and chunk checksums, including restored files."""
    error = InvalidFamily("A photograph is damaged. Choose another copy or backup.")
    if len(data) > MAX_IMAGE or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise error
    pos = 8
    has_pixels = False
    while pos + 12 <= len(data):
        size = int.from_bytes(data[pos:pos + 4])
        end = pos + 8 + size
        kind = data[pos + 4:pos + 8]
        if end + 4 > len(data) or zlib.crc32(data[pos + 4:end]) != int.from_bytes(data[end:end + 4]):
            raise error
        if pos == 8:
            if kind != b"IHDR" or size != 13:
                raise error
            for offset in (16, 20):
                if not 0 < int.from_bytes(data[offset:offset + 4]) <= 1800:
                    raise error
        if kind == b"IDAT" and size:
            has_pixels = True
        pos = end + 4
        if kind == b"IEND" and has_pixels and not size and pos == len(data):
            return
    raise error


def import_photo(source):
    """Use the macOS image converter for JPEG, HEIC and other common formats."""
    source = Path(source).absolute()
    if source.suffix.lower() not in (".jpg", ".jpeg", ".heic", ".heif", ".png", ".gif", ".tif", ".tiff"):
        raise InvalidFamily("Choose a JPEG, HEIC, PNG, GIF or TIFF photograph.")
    try:
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "copy.png"
            info = subprocess.run(
                ["/usr/bin/sips", "-g", "pixelWidth", "-g", "pixelHeight", source],
                capture_output=True, check=True, text=True, timeout=30
            ).stdout
            sizes = [int(line.split(":")[-1]) for line in info.splitlines()
                     if line.strip().startswith(("pixelWidth:", "pixelHeight:"))]
            flags = ["-Z", "1800"] if max(sizes) > 1800 else []
            subprocess.run(["/usr/bin/sips", "-s", "format", "png", *flags, source, "--out", target],
                           capture_output=True, check=True, timeout=60)
            data = target.read_bytes()
            check_photo(data)
    except (ValueError, subprocess.SubprocessError, OSError) as exc:
        raise InvalidFamily(f"Couldn’t read {source.name}. Try a local JPEG or PNG copy.") from exc
    return f"photos/{uuid4().hex}.png", data


def read_backup(path):
    """Only read known entries by name. Archive paths are never extracted."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)) or "family.json" not in names:
                raise InvalidFamily("Choose a complete Family Tree ZIP backup.")
            if archive.getinfo("family.json").file_size > MAX_JSON:
                raise InvalidFamily("The family file in this backup is too large.")
            family = decode(archive.read("family.json"))
            paths = photo_paths(family)
            if set(names) != {"family.json", *paths}:
                raise InvalidFamily("The backup contains missing or unexpected files.")
            images = {}
            for name in paths:
                if archive.getinfo(name).file_size > MAX_IMAGE:
                    raise InvalidFamily("A photograph in this backup is too large.")
                images[name] = archive.read(name)
                check_photo(images[name])
            return family, images
    except (zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        raise InvalidFamily("The backup is damaged or unreadable. Try another backup.") from exc


class FamilyStore:
    def __init__(self, directory):
        self.home = Path(directory).resolve()
        self.data = self.home / "data"
        self.path = self.data / "family.json"
        self.backups = self.home / "backups"
        self.output = self.home / "output" / "family_tree.html"
        self.family = None
        self.warning = ""
        self._snapshot = None
        for folder in (self.data, self.data / "photos", self.backups, self.output.parent):
            if folder.is_symlink():
                raise InvalidFamily(f"Choose a local folder for {folder.name}.")
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)

    @contextmanager
    def _locked(self):
        # Serialize just the write, and check for edits made by a second open editor.
        with (self.home / ".family.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.family is not None and self.path.read_bytes() != self._snapshot:
                raise InvalidFamily("This family changed in another window. Reopen Family Tree "
                                    "before making more changes.")
            yield

    def _read_photo(self, name):
        path = self.data / name
        if path.is_symlink() or not path.is_file():
            raise InvalidFamily(f"A photograph is missing ({path.name}). Restore a complete backup.")
        data = path.read_bytes()
        check_photo(data)
        return data

    def load(self):
        with self._locked():
            if self.path.is_symlink():
                raise InvalidFamily("The family file must be a regular local file.")
            if not self.path.exists():
                if any(self.backups.iterdir()) or any((self.data / "photos").iterdir()):
                    raise InvalidFamily("The family file is missing. Choose a backup to recover it.")
                write_bytes(self.path, encode(empty_family()))
            raw = self.path.read_bytes()
            family = decode(raw)
            for path in photo_paths(family):
                self._read_photo(path)
            self.family, self._snapshot = family, raw
            self._refresh()
        return family

    def _backup_due(self):
        # Check under the write lock so every editor sees the same recovery points.
        now = datetime.now()
        cutoff = now - timedelta(weeks=1)
        for archive in self.backups.glob("*_automatic.zip"):
            try:
                saved = datetime.strptime(archive.name.removesuffix("_automatic.zip"), TIMESTAMP_FORMAT)
            except ValueError:
                continue
            if cutoff < saved <= now and archive.is_file() and not archive.is_symlink():
                return False
        return True

    def _backup(self, reason):
        original = decode(self._snapshot)
        target = self.backups / f"{timestamp()}_{reason}.zip"
        with atomic_file(target) as out:
            with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("family.json", self._snapshot)
                for name in sorted(photo_paths(original)):
                    archive.writestr(name, self._read_photo(name), compress_type=zipfile.ZIP_STORED)
        return target

    def backup(self):
        with self._locked():
            return self._backup("manual")

    def save(self, family, imports=None):
        with self._locked():
            if self.family is None:
                raise InvalidFamily("Open the family or restore a backup first.")
            self._commit(family, imports or {}, "automatic")

    def restore(self, archive, *, recovery=False, confirm=None):
        family, images = read_backup(archive)
        if confirm and not confirm(len(family["people"]), len(images)):
            return False
        with self._locked():
            if self.family is None:
                if not recovery:
                    raise InvalidFamily("Open your current family before restoring.")
                # Startup recovery preserves even an unreadable database for later repair.
                shutil.copytree(self.data, self.backups / f"{timestamp()}_recovery", symlinks=True)
            self._commit(family, images, "before_restore")
        return True

    def _commit(self, family, imports, reason):
        raw = encode(family)
        paths = photo_paths(family)
        original = decode(self._snapshot) if self._snapshot is not None else None
        previous = photo_paths(original) if original is not None else set()
        additions = {}
        for name in paths:
            if name not in imports:
                self._read_photo(name)
                continue
            check_photo(imports[name])
            # Startup recovery already copied the complete damaged folder.
            # A damaged photo can have the same ID as the healthy archived copy.
            if self._snapshot is None or not (self.data / name).exists():
                additions[name] = imports[name]
            elif self._read_photo(name) != imports[name]:
                raise InvalidFamily("A photograph conflicts with an existing file.")
        if original is not None:
            if reason != "automatic":
                self._backup(reason)
            elif original["people"] and original != family:
                deleted = original["people"].keys() - family["people"].keys()
                if deleted or previous - paths or self._backup_due():
                    self._backup(reason)

        # Immutable photos go first. Both versions have all their files at the
        # instant the JSON changes. Only prune retired references after the rename.
        written = []
        try:
            for name, image in additions.items():
                write_bytes(self.data / name, image)
                if self._snapshot is not None:
                    written.append(name)
            write_bytes(self.path, raw)
        except OSError:
            for name in written:
                (self.data / name).unlink(missing_ok=True)
            raise
        self.family, self._snapshot = decode(raw), raw
        self._refresh()
        for name in previous - paths:
            try:
                (self.data / name).unlink(missing_ok=True)
            except OSError:
                self.warning += "\nSaved. A retired photograph could not be removed from disk."

    def _refresh(self):
        self.warning = ""
        try:
            self._write_tree(self.output)
        except (OSError, ValueError, MemoryError) as exc:
            self.warning = f"Your records are saved. The tree page could not be updated.\n{exc}"

    def export(self, destination):
        with self._locked():
            return self._write_tree(destination)

    def _write_tree(self, destination):
        destination = Path(destination).absolute()
        protected = (self.data, self.backups, self.home / "templates",
                     self.home / "src" / "templates", generator.TEMPLATES)
        if (destination.suffix.lower() != ".html" or destination.is_symlink()
                or any(folder.resolve() in destination.resolve().parents for folder in protected)):
            raise InvalidFamily("Choose an HTML file outside the data, backups and templates folders.")
        write_bytes(destination, generator.render(self.family, self._read_photo))
        return destination
