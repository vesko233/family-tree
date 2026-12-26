import base64
import copy
import json
import re
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest.mock import patch

from src import generator
from src.data_manager import FamilyStore, decode, encode, import_photo, read_backup
from src.family import InvalidFamily, add_person, delete_person, empty_family, relationship

PORTRAIT = "photos/" + "a"*32 + ".png"
ALBUM = "photos/" + "b"*32 + ".png"


def make_png(red):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes((0, red, 64, 128)))) + chunk(b"IEND", b""))


class StorageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = FamilyStore(self.root)
        self.store.load()
        self.fam = empty_family()
        self.a = add_person(self.fam, first_name="Мария", last_name="D’Angelo",
                            birth_date="1939-11", birth_place="Łódź", notes="先祖\n🚲")
        self.b = add_person(self.fam)
        self.fam["relationships"].append(relationship(self.a, "Child", self.b, "unspecified"))

    def add_photos(self):
        self.fam["people"][self.a].update(profile_photo=PORTRAIT, photos=[ALBUM])
        self.images = {PORTRAIT:make_png(0), ALBUM:make_png(255)}
        self.store.save(self.fam, self.images)

    def test_optional_middle_names_and_legacy_snapshots(self):
        self.store.save(self.fam)
        original = self.store.path.read_bytes()
        self.assertNotIn(b'"middle_name"', original)
        self.assertEqual(FamilyStore(self.root).load()["people"][self.a]["middle_name"], "")
        self.assertEqual(self.store.path.read_bytes(), original)
        legacy = self.store.backup()

        self.fam["people"][self.a]["middle_name"] = "Елена-Зоë"
        self.store.save(self.fam)
        current = self.store.backup()
        records = json.loads(self.store.path.read_bytes())["people"]
        self.assertEqual(records[self.a]["middle_name"], "Елена-Зоë")
        self.assertNotIn("middle_name", records[self.b])
        self.assertEqual(FamilyStore(self.root).load(), self.fam)
        self.assertIn("Елена-Зоë", self.store.output.read_text(encoding="utf-8"))

        self.store.restore(legacy)
        self.assertEqual(self.store.family["people"][self.a]["middle_name"], "")
        self.store.restore(current)
        self.assertEqual(self.store.family, self.fam)

    def test_automatic_snapshots_wait_seven_days_across_restarts(self):
        from datetime import datetime
        with patch("src.data_manager.datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 12, 28, 10)
            self.store.save(self.fam)
            self.store.save(self.fam)
            self.assertEqual(list(self.store.backups.glob("*.zip")), [])
            start = copy.deepcopy(self.fam)
            self.fam["people"][self.a]["notes"] = "One"
            self.store.save(self.fam)
            reopened = FamilyStore(self.root)
            reopened.load()
            for value in ("Two", "Three", "Four"):
                self.fam["people"][self.a]["notes"] = value
                reopened.save(self.fam)
            archives = list(self.store.backups.glob("*_automatic.zip"))
            self.assertEqual(len(archives), 1)
            self.assertEqual(read_backup(archives[0])[0], start)
            self.assertEqual(FamilyStore(self.root).load(), self.fam)
            self.assertIn("Four", reopened.output.read_text(encoding="utf-8"))

            clock.now.return_value = datetime(2027, 1, 4, 9, 59, 59)
            self.fam["people"][self.a]["notes"] = "Just before seven days"
            reopened.save(self.fam)
            self.assertEqual(len(list(self.store.backups.glob("*.zip"))), 1)

            clock.now.return_value = datetime(2027, 1, 4, 10)
            reopened.save(self.fam)
            self.assertEqual(len(list(self.store.backups.glob("*.zip"))), 1)
            previous = copy.deepcopy(self.fam)
            self.fam["people"][self.a]["notes"] = "Seven days later"
            reopened.save(self.fam)
            archives = sorted(self.store.backups.glob("*_automatic.zip"))
            self.assertEqual(len(archives), 2)
            self.assertEqual(read_backup(archives[-1])[0], previous)

    def test_photo_removal_gets_an_extra_snapshot_even_after_a_recent_save(self):
        self.add_photos()
        self.fam["people"][self.a]["notes"] = "After the first snapshot"
        self.store.save(self.fam)
        previous = copy.deepcopy(self.fam)
        self.fam["people"][self.a]["photos"].remove(ALBUM)
        self.store.save(self.fam)
        archives = sorted(self.store.backups.glob("*_automatic.zip"))
        self.assertEqual(len(archives), 2)
        self.assertEqual(read_backup(archives[-1]), (previous, self.images))
        self.assertFalse((self.store.data / ALBUM).exists())

    def test_manual_snapshots_are_independent_of_the_seven_day_interval(self):
        self.store.save(self.fam)
        one = self.store.backup()
        self.fam["people"][self.a]["notes"] = "Latest edit"
        self.store.save(self.fam)
        two = self.store.backup()
        self.assertNotEqual(one, two)
        self.assertNotEqual(read_backup(one)[0], self.fam)
        self.assertEqual(read_backup(two)[0], self.fam)
        self.assertEqual(len(list(self.store.backups.glob("*_automatic.zip"))), 1)

    def test_roundtrip_edit_and_delete(self):
        self.store.save(self.fam)
        self.assertIn("Мария", self.store.path.read_text(encoding="utf-8"))
        self.assertEqual(self.fam, FamilyStore(self.root).load())
        self.fam["people"][self.a]["first_name"] = "Émilie"
        self.store.save(self.fam)
        self.assertIn("Émilie", self.store.output.read_text(encoding="utf-8"))
        delete_person(self.fam, self.a)
        self.store.save(self.fam)
        saved = FamilyStore(self.root).load()
        self.assertEqual(saved, self.fam)
        self.assertFalse(saved["relationships"])
        self.assertEqual(len(list(self.store.backups.glob("*.zip"))), 2)

    def test_old_window_cannot_overwrite_saved_work(self):
        other = FamilyStore(self.root)
        other.load()
        self.store.save(self.fam)
        with self.assertRaises(InvalidFamily):
            other.save(empty_family())
        self.assertEqual(self.fam, decode(self.store.path.read_bytes()))

    def test_no_change_if_invalid_or_backup_failed(self):
        self.store.save(self.fam)
        before = self.store.path.read_bytes()
        modified = copy.deepcopy(self.fam)
        modified["people"][self.b]["birth_date"] = "2021-02-29"
        with self.assertRaises(InvalidFamily):
            self.store.save(modified)
        with patch.object(self.store,"_backup",side_effect=OSError("Out of space")):
            with self.assertRaises(OSError):
                self.store.save(empty_family())
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_rename_error_rolls_back_pending_photos(self):
        import os
        original = os.replace
        def fail_json(source, dest):
            if dest == self.store.path:
                raise OSError("disk full")
            return original(source, dest)
        with patch("src.data_manager.os.replace", side_effect=fail_json):
            with self.assertRaises(OSError):
                self.add_photos()
        self.assertEqual(decode(self.store.path.read_bytes()), empty_family())
        self.assertFalse(any((self.store.data / "photos").iterdir()))

    def test_backup_delete_restore_and_reverse_restore(self):
        self.add_photos()
        manual = self.store.backup()
        self.assertEqual(read_backup(manual), (self.fam, self.images))
        self.store.save(empty_family())
        self.assertFalse((self.store.data / PORTRAIT).exists())
        last = sorted(self.store.backups.glob("*automatic.zip"))[-1]
        self.assertEqual(read_backup(last), (self.fam, self.images))
        self.assertFalse(self.store.restore(manual, confirm=lambda p,n: False))
        self.assertEqual(self.store.family, empty_family())
        self.store.restore(manual)
        for name, image in self.images.items():
            self.assertEqual((self.store.data / name).read_bytes(), image)
        self.assertEqual(FamilyStore(self.root).load(), self.fam)
        safety = next(self.store.backups.glob("*before_restore.zip"))
        self.store.restore(safety)
        self.assertEqual(self.store.family, empty_family())

    def test_invalid_archive_cannot_change_existing_family(self):
        self.add_photos()
        before = self.store.path.read_bytes()
        bad = self.root / "damaged.zip"
        for entries in ({"family.json":encode(self.fam)}, {"family.json":b"{}"},
                        {"family.json":encode(self.fam), **self.images, "../other":b"extra"},
                        {"family.json":encode(self.fam), **self.images, PORTRAIT:b"broken"}):
            with zipfile.ZipFile(bad, "w") as archive:
                for path, data in entries.items():
                    archive.writestr(path, data)
            with self.assertRaises(InvalidFamily):
                self.store.restore(bad)
            self.assertEqual(self.store.path.read_bytes(), before)
            self.assertEqual((self.store.data / PORTRAIT).read_bytes(), self.images[PORTRAIT])

    def test_startup_recovery_and_damaged_photo(self):
        self.add_photos()
        archive = self.store.backup()
        (self.store.data / PORTRAIT).write_bytes(b"damaged")
        fresh = FamilyStore(self.root)
        with self.assertRaises(InvalidFamily):
            fresh.load()
        fresh.restore(archive, recovery=True)
        self.assertEqual(FamilyStore(self.root).load(), self.fam)
        copied = next(self.store.backups.glob("*recovery"))
        self.assertEqual((copied / PORTRAIT).read_bytes(), b"damaged")

    def test_damaged_json_never_silently_reset(self):
        self.store.save(self.fam)
        archive = self.store.backup()
        for bad in (b"{", b'{"a":1,"a":2}', b'{"schema_version":2,"people":{},"relationships":[]}'):
            self.store.path.write_bytes(bad)
            with self.assertRaises(InvalidFamily):
                FamilyStore(self.root).load()
            self.assertEqual(self.store.path.read_bytes(), bad)
        self.store.path.unlink()
        fresh = FamilyStore(self.root)
        with self.assertRaises(InvalidFamily):
            fresh.load()
        fresh.restore(archive, recovery=True)
        self.assertEqual(fresh.family, self.fam)

    def test_export_is_independent_and_escapes_all_script_data(self):
        text = "</script><script>alert('hi')</script> & <img> \u2028 <!-- FAMILY_DATA -->"
        self.fam["people"][self.b]["biography"] = text
        self.fam["people"][self.a]["middle_name"] = "Ана <Мария> & Élise"
        self.add_photos()
        raw = self.store.path.read_bytes()
        html = self.store.export(self.root / "Пример.html").read_text(encoding="utf-8")
        self.assertEqual(self.store.path.read_bytes(), raw)
        self.assertNotIn(text, html)
        self.assertNotIn("<script>alert", html)
        self.assertNotIn(str(self.root), html)
        self.assertNotRegex(html, r'<(?:link|script|img)\b[^>]*\s(?:href|src)=')
        self.assertNotIn("innerHTML", html)
        self.assertIn("<svg", html)
        content = re.search(r'<script type="application/json" id="family">(.*?)</script>', html, re.S)
        data = json.loads(content.group(1))
        self.assertEqual(data.pop("images"), {
            name:"data:image/png;base64,"+base64.b64encode(image).decode()
            for name,image in self.images.items()
        })
        self.assertEqual(data, self.fam)

    def test_export_failure_after_save_can_be_retried(self):
        with patch.object(generator, "render", side_effect=OSError("Cannot write page")):
            self.store.save(self.fam)
        self.assertIn("Cannot write page", self.store.warning)
        self.assertEqual(self.store.family, self.fam)
        self.assertEqual(FamilyStore(self.root).load(), self.fam)
        self.assertIn("Мария", self.store.output.read_text(encoding="utf-8"))

    def test_export_protects_program_and_editable_records(self):
        self.store.save(self.fam)
        destinations = [self.store.path, self.store.backups / "test.html", self.store.data / "tree.html",
                        self.store.home / "templates" / "tree.html",
                        self.store.home / "src" / "templates" / "tree.html"]
        for path in destinations:
            with self.subTest(path=path), self.assertRaises(InvalidFamily):
                self.store.export(path)
        self.assertEqual(self.fam, decode(self.store.path.read_bytes()))

    @unittest.skipUnless(sys.platform == "darwin", "Requires macOS sips")
    def test_import_makes_an_independent_copy(self):
        path = self.root / "Отпуск.png"
        original = make_png(129)
        path.write_bytes(original)
        name, image = import_photo(path)
        self.assertEqual(path.read_bytes(), original)
        self.fam["people"][self.b]["profile_photo"] = name
        self.store.save(self.fam, {name:image})
        path.unlink()
        self.assertEqual((self.store.data / name).read_bytes(), image)
