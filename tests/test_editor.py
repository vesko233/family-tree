"""Exercise real Tk widgets on a Mac. Only modal prompts and Finder are simulated."""

import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from src import gui
from src.data_manager import FamilyStore
from test_storage import make_png


class EditorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = FamilyStore(temp.name)
        self.store.load()
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk needs a desktop session: {exc}")
        self.addCleanup(self.root.destroy)
        self.errors = []
        self.root.report_callback_exception = lambda cls, err, tb: self.errors.append(err)
        self.editor = gui.Editor(self.root, self.store)
        self.root.update()
        for target in ("src.gui.messagebox.showerror", "src.gui.messagebox.showwarning"):
            mock = patch(target, side_effect=lambda *a, **k: self.errors.append(a))
            mock.start()
            self.addCleanup(mock.stop)

    def tearDown(self):
        self.root.update()
        self.assertEqual(self.errors, [])

    def create(self, name):
        editor = self.editor
        editor.add()
        editor.entries["first_name"].set(name)
        editor.texts["biography"].insert("1.0", "Story of "+name)
        self.root.update()
        self.assertTrue(editor.dirty)
        self.assertTrue(editor.save())
        self.root.update()
        self.assertFalse(editor.dirty)
        return editor.key

    def test_optional_middle_name_edit_find_and_clear(self):
        app = self.editor
        key = self.create("Мила")
        self.assertEqual(app.entries["middle_name"].get(), "")
        app.entries["middle_name"].set("  Георгиева  ")
        app.entries["last_name"].set("Петрова")
        self.assertTrue(app.save())
        self.assertEqual(app.entries["middle_name"].get(), "Георгиева")
        other = self.create("Elena")
        self.assertEqual(app.entries["middle_name"].get(), "")
        app.query.set("георгиева")
        self.assertEqual(app.list.get_children(), (key,))
        dialog = gui.LinkDialog(app)
        dialog.query.set("георгиева")
        self.assertEqual(dialog.list.get_children(), (key,))
        dialog.destroy()
        app.show(key)
        app.entries["middle_name"].set("Маринова")
        self.assertTrue(app.save())
        reopened = FamilyStore(self.store.home).load()["people"]
        self.assertEqual(reopened[key]["middle_name"], "Маринова")
        self.assertEqual(reopened[other]["middle_name"], "")
        app.entries["middle_name"].set("")
        self.assertTrue(app.save())
        self.assertEqual(FamilyStore(self.store.home).load()["people"][key]["middle_name"], "")

    def test_day_first_dates_in_editor_search_relatives_and_restored_records(self):
        app = self.editor
        app.add()
        app.entries["first_name"].set("Lina")
        app.entries["birth_date"].set("29-02-1948")
        app.entries["death_date"].set("08-2024")
        self.assertTrue(app.save())
        key = app.key
        self.assertEqual(self.store.family["people"][key]["birth_date"], "1948-02-29")
        self.assertEqual(self.store.family["people"][key]["death_date"], "2024-08")
        archive = self.store.backup()
        app.query.set("29-02-1948")
        self.assertEqual(app.list.get_children(), (key,))
        self.assertEqual(app.list.set(key, "Born"), "29-02-1948")
        self.create("Eva")
        dialog = gui.LinkDialog(app)
        dialog.query.set("29-02-1948")
        self.assertEqual(dialog.list.get_children(), (key,))
        self.assertEqual(dialog.list.set(key, "Born"), "29-02-1948")
        gui.choose(dialog.list, key)
        dialog.apply()
        self.assertTrue(app.save())
        self.assertEqual(app.links.set("0", "Born"), "29-02-1948")
        self.store.restore(archive)
        app.show(key)
        self.assertEqual(app.entries["birth_date"].get(), "29-02-1948")
        self.assertEqual(app.entries["death_date"].get(), "08-2024")
        self.assertIn("29-02-1948", app.subtitle.cget("text"))

    def test_reversed_day_first_dates_leave_saved_person_intact(self):
        app = self.editor
        key = self.create("Eva")
        app.entries["birth_date"].set("01-02-1950")
        app.entries["death_date"].set("31-01-1950")
        with patch.object(app, "error") as error:
            self.assertFalse(app.save())
            self.assertIn("earlier", str(error.call_args.args[0]))
        self.assertEqual(FamilyStore(self.store.home).load()["people"][key]["birth_date"], "")
        app.entries["death_date"].set("03-02-1950")
        self.assertTrue(app.save())
        self.assertEqual(app.entries["death_date"].get(), "03-02-1950")

    def test_create_search_unsaved_changes_links_and_removal(self):
        app = self.editor
        first = self.create("Eva")
        second = self.create("Борис")
        app.tabs.select(2)
        dialog = gui.LinkDialog(app)
        self.root.update()
        dialog.query.set("eva")
        gui.choose(dialog.list, first)
        dialog.apply()
        self.root.update()
        self.assertEqual(len(app.links.get_children()), 1)
        self.assertTrue(app.save())
        app.query.set("Eva")
        app.select_first()
        self.root.update()
        self.assertEqual(app.key, first)
        self.assertEqual(app.links.item("0", "values")[0], "Child")
        app.entries["birth_date"].set("1958")
        app.query.set("")
        with patch("src.gui.messagebox.askyesnocancel", return_value=None):
            gui.choose(app.list,second)
            self.root.update()
        self.assertEqual(app.key, first)
        self.assertTrue(app.dirty)
        self.assertTrue(app.save())
        gui.choose(app.links, "0")
        with patch("src.gui.messagebox.askyesno", return_value=True):
            app.remove_link()
            self.assertTrue(app.save())
            self.assertFalse(self.store.family["relationships"])
            app.delete()
        self.root.update()
        self.assertEqual(app.key, second)
        self.assertEqual(len(self.store.family["people"]),1)

    def test_photo_preview_album_swap_restore_and_export(self):
        app = self.editor
        key = self.create("Мила")
        app.tabs.select(1)
        self.root.update()
        files = [self.store.home / f"picture {i}.png" for i in range(2)]
        for index,path in enumerate(files):
            path.write_bytes(make_png(index*100))
        with patch("src.gui.filedialog.askopenfilename",return_value=files[0]):
            app.add_photos(profile=True)
        with patch("src.gui.filedialog.askopenfilenames",return_value=files[1:]):
            app.add_photos()
        app.make_profile()
        self.root.update()
        self.assertIsNotNone(app.large.image)
        self.assertIsNotNone(app.avatar.image)
        self.assertTrue(app.save())
        original = app.person["profile_photo"]
        with patch("src.gui.messagebox.askyesno",return_value=False):
            app.backup()
        backup = next(self.store.backups.glob("*manual.zip"))
        with patch("src.gui.messagebox.askyesno",return_value=True):
            app.remove_photo()
            self.assertTrue(app.save())
            self.assertIsNone(app.person["profile_photo"])
            with patch("src.gui.choose_archive",return_value=backup):
                app.restore()
        self.assertEqual(self.store.family["people"][key]["profile_photo"], original)
        target = self.store.home / "Saved page.html"
        with (patch("src.gui.messagebox.askokcancel",return_value=True),
              patch("src.gui.filedialog.asksaveasfilename", return_value=str(target)),
              patch("src.gui.open_in_finder") as opened):
            app.export()
            app.view()
            self.assertEqual(opened.call_count, 2)
        self.assertIn(b"data:image/png;base64,", target.read_bytes())
