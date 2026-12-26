"""The Tk editor works on a private draft until the user chooses Save."""

import copy
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from data_manager import import_photo
from family import (FIELDS, PARENT_TYPES, STATUSES, InvalidFamily, add_person,
                    delete_person, describe, display_date, full_name, inferred, parse_date,
                    relationship, validate)

ERRORS = (OSError, ValueError, tk.TclError)
FOREST = "#214f43"
PAPER = "#e7eee6"


def open_in_finder(path, reveal=False):
    args = ["/usr/bin/open"]
    if reveal:
        args.append("-R")
    if subprocess.run([*args, str(path)], capture_output=True).returncode:
        raise OSError("Finder couldn’t open this file. Check your default application.")


def tree_list(frame, columns, height=8, headings=True):
    """An accessible, single-selection list with a scrollbar."""
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(0, weight=1)
    tree = ttk.Treeview(frame, columns=list(columns), selectmode="browse",
                        show="headings" if headings else "", height=height)
    scroll = ttk.Scrollbar(frame, command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    for label, width in columns.items():
        tree.heading(label, text=label, anchor="w")
        tree.column(label, width=width, minwidth=40, stretch=label in ("Name", "Backup", "Photo"))
    tree.grid(row=0, column=0, sticky="nsew")
    scroll.grid(row=0, column=1, sticky="ns")
    return tree


def choose(tree, key):
    if tree.selection() != (key,):
        tree.selection_set(key)
    tree.see(key)


def person_label(people, key):
    person = people[key]
    return full_name(person), display_date(person["birth_date"]) or "—", key[:6]


class LinkDialog(tk.Toplevel):
    def __init__(self, editor, index=None):
        super().__init__(editor.root)
        self.editor, self.index = editor, index
        self.title("Add relationship" if index is None else "Edit relationship")
        self.resizable(True, True)
        self.transient(editor.root)
        frame = ttk.Frame(self, padding=20)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(4, weight=1)
        role, detail = "Parent", "biological"
        selected = None
        if index is not None:
            selected, role, detail = describe(editor.draft["relationships"][index], editor.key)

        ttk.Label(frame, text="Choose a relative", style="Heading.TLabel").grid(sticky="w")
        self.sentence = ttk.Label(frame, wraplength=480)
        self.sentence.grid(row=1, sticky="w", pady=(5, 10))
        row = ttk.Frame(frame)
        row.grid(row=2, sticky="ew")
        self.role = ttk.Combobox(row, state="readonly", width=16,
                                 values=("Parent", "Child", "Marriage", "Partnership"))
        self.role.set(role)
        self.role.pack(side="left")
        self.detail = ttk.Combobox(row, state="readonly", width=17)
        self.detail.pack(side="left", padx=8)
        self.role.bind("<<ComboboxSelected>>", self.options)
        self.options()
        self.detail.set(detail.title())
        self.query = tk.StringVar()
        bar = ttk.Frame(frame)
        bar.grid(row=3, sticky="ew", pady=(18, 5))
        ttk.Label(bar, text="Search").pack(side="left", padx=(0, 8))
        search = ttk.Entry(bar, textvariable=self.query)
        search.pack(fill="x", expand=True)
        holder = ttk.Frame(frame)
        holder.grid(row=4, sticky="nsew")
        self.list = tree_list(holder, {"Name": 260, "Born": 100, "ID": 78})
        self.query.trace_add("write", self.refresh)
        self.refresh()
        if selected:
            choose(self.list, selected)
        buttons = ttk.Frame(frame)
        buttons.grid(row=5, sticky="e", pady=(16, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left")
        self.action = ttk.Button(buttons, text="Add" if index is None else "Apply", command=self.apply)
        self.action.pack(side="left", padx=(6, 0))
        self.list.bind("<Double-1>", self.apply)
        self.bind("<Escape>", lambda event: self.destroy())
        self.bind("<Return>", self.apply)
        self.grab_set()
        search.focus_set()

    def options(self, *_):
        role = self.role.get()
        name = self.editor.name()
        descriptions = {
            "Parent": f"Choose a parent of {name}.",
            "Child": f"Choose a child of {name}.",
            "Marriage": f"Choose a spouse or former spouse of {name}.",
            "Partnership": f"Choose a partner or former partner of {name}.",
        }
        self.sentence.config(text=descriptions[role])
        choices = PARENT_TYPES if role in ("Parent", "Child") else STATUSES
        if role == "Partnership":
            choices = STATUSES[:2]
        self.detail.config(values=[s.title() for s in choices])
        self.detail.current(0)

    def refresh(self, *_):
        self.list.delete(*self.list.get_children())
        people = self.editor.draft["people"]
        for key in sorted(people, key=lambda x: full_name(people[x]).casefold()):
            values = person_label(people, key)
            if key != self.editor.key and self.query.get().strip().casefold() in " ".join(
                    (*values, people[key]["middle_name"], people[key]["maiden_name"])).casefold():
                self.list.insert("", "end", iid=key, values=values)

    def apply(self, *_):
        if not self.list.selection():
            messagebox.showinfo("Choose a relative", "Select a person in the list.", parent=self)
            return
        try:
            self.editor.set_link(self.list.selection()[0], self.role.get(),
                                 self.detail.get().lower(), self.index)
        except InvalidFamily as exc:
            messagebox.showerror("Check relationship", str(exc), parent=self)
            return
        self.destroy()


class Editor:
    def __init__(self, root, store):
        self.root, self.store = root, store
        self.dirty = self.loading = False
        self.key = None
        self.entries, self.texts = {}, {}
        self.query = tk.StringVar()
        self.pending = {}
        root.title("Family Tree")
        root.minsize(940, 660)
        root.geometry(f"{min(1080, root.winfo_screenwidth()-60)}x{min(740, root.winfo_screenheight()-90)}")
        style = ttk.Style(root)
        style.configure("Heading.TLabel", font=("Helvetica Neue", 18, "bold"))
        style.configure("Sub.TLabel", font=("Helvetica Neue", 12))
        style.configure("Treeview", rowheight=29)
        self.toolbar()
        ttk.Separator(root).pack(fill="x")
        main = ttk.Frame(root)
        main.pack(fill="both", expand=True)
        main.columnconfigure(2, weight=1)
        main.rowconfigure(0, weight=1)
        self.sidebar(ttk.Frame(main, padding=(14, 17, 12, 14)))
        ttk.Separator(main, orient="vertical").grid(row=0, column=1, sticky="ns")
        self.editor = ttk.Frame(main, padding=(20, 15, 20, 14))
        self.editor.grid(row=0, column=2, sticky="nsew")
        self.editor.rowconfigure(1, weight=1)
        self.editor.columnconfigure(0, weight=1)
        self.header()
        self.tabs = ttk.Notebook(self.editor)
        self.tabs.grid(row=1, column=0, sticky="nsew", pady=(12, 10))
        self.details_tab()
        self.photos_tab()
        self.links_tab()
        self.footer()
        self.welcome = ttk.Frame(main, padding=22)
        panel = ttk.Frame(self.welcome)
        panel.place(relx=.5, rely=.46, anchor="center")
        self.mark(panel, 86).pack(pady=12)
        ttk.Label(panel, text="Start your family tree", style="Heading.TLabel").pack()
        ttk.Label(panel, text="Start with yourself or any relative. A name is enough.",
                  wraplength=420, justify="center").pack(pady=(8, 20))
        ttk.Button(panel, text="Add first person", command=self.add).pack(ipadx=15)
        ttk.Button(panel, text="Explore the example tree", command=self.example).pack(pady=6)
        ttk.Label(panel, text="The example is a separate, read-only family.",
                  style="Sub.TLabel").pack(pady=4)
        self.query.trace_add("write", self.refresh_list)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        if root.tk.call("tk", "windowingsystem") == "aqua":
            root.createcommand("tk::mac::Quit", self.quit)
        for key, command in (("s", self.save), ("f", self.search.focus_set), ("n", self.add)):
            root.bind(f"<Command-{key}>", lambda event, fn=command: fn())
        self.show(next(iter(store.family["people"]), None))
        self.show_warning()

    def mark(self, parent, size):
        art = tk.Canvas(parent, width=size, height=size, bg=FOREST, highlightthickness=0)
        def branch(*coords):
            art.create_line(*(v * size / 100 for v in coords), fill=PAPER, width=max(2, size/23),
                            capstyle="round", joinstyle="round")
        branch(50, 79, 50, 27)
        branch(24, 45, 50, 64, 76, 45)
        branch(35, 79, 65, 79)
        for x, y in ((24, 40), (50, 23), (76, 40)):
            art.create_oval((x-9)*size/100, (y-9)*size/100, (x+9)*size/100, (y+9)*size/100,
                            fill="#e5c494" if x == 50 else PAPER, outline="")
        return art

    def toolbar(self):
        bar = ttk.Frame(self.root, padding=(18, 12))
        bar.pack(fill="x")
        self.mark(bar, 42).pack(side="left")
        ttk.Label(bar, text="Family Tree", font=("Georgia", 23)).pack(side="left", padx=(10, 22))
        menu_button = ttk.Menubutton(bar, text="Backups")
        menu = tk.Menu(menu_button, tearoff=False)
        menu.add_command(label="Create backup", command=self.backup)
        menu.add_command(label="Restore backup…", command=self.restore)
        menu.add_separator()
        menu.add_command(label="Show backups in Finder", command=lambda: self.open(self.store.backups))
        menu_button["menu"] = menu
        menu_button.pack(side="right")
        for text, command in (("Export HTML…", self.export), ("View tree", self.view),
                              ("Example tree", self.example)):
            ttk.Button(bar, text=text, command=command).pack(side="right", padx=(0, 7))

    def sidebar(self, pane):
        pane.grid(row=0, column=0, sticky="ns")
        pane.rowconfigure(2, weight=1)
        pane.columnconfigure(0, weight=1)
        top = ttk.Frame(pane)
        top.grid(row=0, sticky="ew")
        self.count = ttk.Label(top, style="Heading.TLabel")
        self.count.pack(side="left")
        ttk.Button(top, text="+ Add person", command=self.add).pack(side="right")
        row = ttk.Frame(pane)
        row.grid(row=1, sticky="ew", pady=(14, 10))
        ttk.Label(row, text="Search").pack(side="left", padx=(0, 5))
        self.search = ttk.Entry(row, textvariable=self.query, width=18)
        self.search.pack(side="left", fill="x", expand=True)
        self.search.bind("<Escape>", lambda e: self.query.set(""))
        self.search.bind("<Return>", self.select_first)
        holder = ttk.Frame(pane)
        holder.grid(row=2, sticky="nsew")
        self.list = tree_list(holder, {"Name": 164, "Born": 100})
        self.list.bind("<<TreeviewSelect>>", self.select_person)
        self.matches = ttk.Label(pane, style="Sub.TLabel")
        self.matches.grid(row=3, sticky="w", pady=(10, 0))

    def header(self):
        top = ttk.Frame(self.editor)
        top.grid(row=0, sticky="ew")
        top.columnconfigure(1, weight=1)
        self.avatar_box = tk.Frame(top, width=72, height=72, bg=PAPER)
        self.avatar_box.grid(row=0, column=0, rowspan=2, padx=(0, 14))
        self.avatar = tk.Label(self.avatar_box, bg=PAPER, fg=FOREST, borderwidth=0,
                               font=("Georgia", 25))
        self.avatar.place(relwidth=1, relheight=1)
        self.title = ttk.Label(top, style="Heading.TLabel", width=1)
        self.title.grid(row=0, column=1, sticky="sew")
        self.subtitle = ttk.Label(top, style="Sub.TLabel")
        self.subtitle.grid(row=1, column=1, sticky="nw", pady=4)
        self.change = ttk.Button(top, text="Choose profile photo…", command=lambda: self.add_photos(True))
        self.change.grid(row=0, column=2, rowspan=2, sticky="e", padx=(10, 0))

    def tab(self, label):
        page = ttk.Frame(self.tabs, padding=(16, 12))
        self.tabs.add(page, text=label)
        return page

    def details_tab(self):
        page = self.tab("Details")
        for col in range(4):
            page.columnconfigure(col, weight=1, uniform="entry")
        page.rowconfigure(7, weight=1)
        for field in FIELDS:
            if field in ("biography", "notes"):
                continue
            row, col, span = {
                "first_name": (0, 0, 1), "middle_name": (0, 1, 1),
                "last_name": (0, 2, 1), "maiden_name": (0, 3, 1),
                "birth_date": (2, 0, 1), "birth_place": (2, 1, 3),
                "death_date": (4, 0, 1), "death_place": (4, 1, 3),
            }[field]
            label = field.replace("_", " ").capitalize()
            ttk.Label(page, text=label).grid(row=row, column=col, columnspan=span,
                                             sticky="w", pady=(6, 3), padx=4)
            var = tk.StringVar()
            var.trace_add("write", self.changed)
            self.entries[field] = var
            entry = ttk.Entry(page, width=11, textvariable=var)
            entry.grid(row=row+1, column=col, columnspan=span, sticky="ew", padx=4)
            if field == "first_name":
                self.first = entry
        ttk.Label(page, text="Use DD-MM-YYYY (26-08-1935), MM-YYYY (08-1935) or YYYY (1935).",
                  style="Sub.TLabel").grid(row=6, column=0, columnspan=4, sticky="w", padx=4, pady=9)
        bottom = ttk.Frame(page)
        bottom.grid(row=7, columnspan=4, sticky="nsew")
        bottom.rowconfigure(1, weight=1)
        for col, field in enumerate(("biography", "notes")):
            bottom.columnconfigure(col, weight=1, uniform="notes")
            ttk.Label(bottom, text="Biography" if not col else "Personal notes").grid(
                row=0, column=col, sticky="w", padx=4, pady=(0, 4))
            box = ttk.Frame(bottom)
            box.grid(row=1, column=col, sticky="nsew", padx=4)
            scroll = ttk.Scrollbar(box)
            area = tk.Text(box, width=12, height=4, wrap="word", font="TkTextFont",
                           padx=7, pady=6, undo=True, yscrollcommand=scroll.set)
            scroll.config(command=area.yview)
            scroll.pack(side="right", fill="y")
            area.pack(fill="both", expand=True)
            area.bind("<<Modified>>", self.text_changed)
            self.texts[field] = area

    def photos_tab(self):
        page = self.tab("Photos")
        page.rowconfigure(1, weight=1)
        page.columnconfigure(1, weight=1)
        ttk.Label(page, text="Choose a profile picture or keep additional photographs in the album.",
                  wraplength=490).grid(row=0, columnspan=2, sticky="w", pady=(0, 10))
        holder = ttk.Frame(page)
        holder.grid(row=1, column=0, sticky="nsew", padx=(0, 12))
        self.photos = tree_list(holder, {"Photo": 155})
        self.photos.bind("<<TreeviewSelect>>", self.preview)
        self.large = ttk.Label(page, anchor="center", text="No photographs yet")
        self.large.grid(row=1, column=1, sticky="nsew")
        buttons = ttk.Frame(page)
        buttons.grid(row=2, columnspan=2, sticky="w", pady=(12, 3))
        ttk.Button(buttons, text="Add photos…", command=self.add_photos).pack(side="left")
        self.promote = ttk.Button(buttons, text="Make profile", command=self.make_profile)
        self.promote.pack(side="left", padx=6)
        self.unphoto = ttk.Button(buttons, text="Remove photo", command=self.remove_photo)
        self.unphoto.pack(side="left")

    def links_tab(self):
        page = self.tab("Relationships")
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, weight=1)
        ttk.Label(page, text="Parents, children and partners", font="TkHeadingFont").grid(
            row=0, sticky="w", pady=(2, 8))
        holder = ttk.Frame(page)
        holder.grid(row=1, sticky="nsew")
        self.links = tree_list(holder, {"Relationship": 120, "Name": 164, "Details": 112, "Born": 100}, 5)
        self.links.bind("<Double-1>", lambda event: self.edit_link())
        self.links.bind("<<TreeviewSelect>>", self.link_buttons)
        row = ttk.Frame(page)
        row.grid(row=2, sticky="w", pady=10)
        ttk.Button(row, text="Add relationship…", command=self.add_link).pack(side="left")
        self.edit_button = ttk.Button(row, text="Edit…", command=self.edit_link)
        self.edit_button.pack(side="left", padx=5)
        self.remove_button = ttk.Button(row, text="Remove", command=self.remove_link)
        self.remove_button.pack(side="left")
        ttk.Label(page, text="Through other family members", font="TkHeadingFont").grid(
            row=3, sticky="w", pady=(6, 8))
        box = ttk.Frame(page)
        box.grid(row=4, sticky="nsew")
        self.related = tree_list(box, {"Relationship": 120, "Name": 180, "Born": 100}, 3)
        self.related.bind("<Double-1>", self.visit_related)

    def footer(self):
        row = ttk.Frame(self.editor)
        row.grid(row=2, column=0, sticky="ew")
        self.delete_button = ttk.Button(row, text="Delete person…", command=self.delete)
        self.delete_button.pack(side="left")
        self.status = ttk.Label(row, style="Sub.TLabel")
        self.status.pack(side="left", padx=12)
        self.save_button = ttk.Button(row, text="Save changes", command=self.save, default="active")
        self.save_button.pack(side="right")
        self.cancel_button = ttk.Button(row, text="Cancel", command=self.cancel)
        self.cancel_button.pack(side="right", padx=6)

    @property
    def person(self):
        return self.draft["people"][self.key]

    def name(self):
        return " ".join(self.entries[key].get().strip()
                        for key in ("first_name", "last_name")).strip() or "Unnamed person"

    def refresh_list(self, *_):
        self.list.delete(*self.list.get_children())
        people = self.store.family["people"]
        query = self.query.get().strip().casefold()
        for key in sorted(people, key=lambda x: full_name(people[x]).casefold()):
            person = people[key]
            label = person_label(people, key)
            if query not in " ".join((*label, person["middle_name"], person["maiden_name"],
                                      person["birth_date"])).casefold():
                continue
            self.list.insert("", "end", iid=key, values=label[:2])
        if self.key and self.list.exists(self.key):
            choose(self.list, self.key)
        total = len(people)
        self.count.config(text=f"People ({total})")
        shown = len(self.list.get_children())
        self.matches.config(text=f"{shown} matches" if query else "")

    def select_first(self, *_):
        if self.list.get_children():
            choose(self.list, self.list.get_children()[0])

    def select_person(self, *_):
        selection = self.list.selection()
        if self.loading or not selection or selection[0] == self.key:
            return
        target = selection[0]
        if self.leave():
            self.show(target)
        else:
            self.refresh_list()

    def leave(self):
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel("Unsaved changes", f"Save changes to {self.name()}?",
                                           detail="Choose No to discard the changes or Cancel to keep editing.",
                                           parent=self.root)
        if answer is None:
            return False
        if answer:
            return self.save()
        self.discard()
        return True

    def quit(self):
        if self.leave():
            self.root.destroy()

    def show(self, key, *, creating=False):
        self.loading = True
        self.key = key
        self.pending = {}
        if not creating:
            self.draft = copy.deepcopy(self.store.family)
        self.refresh_list()
        if key is None:
            self.editor.grid_remove()
            self.welcome.grid(row=0, column=2, sticky="nsew")
        else:
            self.welcome.grid_remove()
            self.editor.grid()
            self.delete_button.config(state="disabled" if creating else "normal")
            for field, var in self.entries.items():
                value = self.person[field]
                var.set(display_date(value) if field in ("birth_date", "death_date") else value)
            for field, area in self.texts.items():
                area.delete("1.0", "end")
                area.insert("1.0", self.person[field])
                area.edit_reset()
                area.edit_modified(False)
            self.refresh_photos()
            self.refresh_links()
            self.tabs.select(0)
        self.loading = False
        self.set_dirty(creating)

    def set_dirty(self, value):
        self.dirty = value
        self.status.config(text="Unsaved changes" if value else "Saved on this Mac")
        self.save_button.config(state="normal" if value else "disabled")
        self.cancel_button.config(state="normal" if value else "disabled")

    def changed(self, *_):
        if not self.loading and self.key:
            self.set_dirty(True)
            self.update_heading()

    def text_changed(self, event):
        if event.widget.edit_modified():
            event.widget.edit_modified(False)
            self.changed()

    def update_heading(self):
        self.title.config(text=self.name())
        born, died = self.entries["birth_date"].get(), self.entries["death_date"].get()
        span = " – ".join([born or "?", died]) if died else (f"Born {born}" if born else "")
        self.subtitle.config(text=f"{span}    ·    ID {self.key[:6]}" if span else f"ID {self.key[:6]}")
        if not self.person["profile_photo"]:
            initials = "".join(self.entries[f].get().strip()[:1] for f in ("first_name", "last_name"))
            self.avatar.config(image="", text=initials.upper() or "?")

    def add(self):
        if self.leave():
            self.query.set("")
            self.draft = copy.deepcopy(self.store.family)
            self.show(add_person(self.draft), creating=True)
            self.first.focus_set()

    def error(self, exc):
        messagebox.showerror("Family Tree", str(exc), parent=self.root)

    def show_warning(self):
        if self.store.warning:
            messagebox.showwarning("Family Tree", self.store.warning.strip(), parent=self.root)

    def save(self):
        if not self.dirty:
            return True
        try:
            values = {field: var.get().strip() for field, var in self.entries.items()}
            values["birth_date"] = parse_date(values["birth_date"], "birth")
            values["death_date"] = parse_date(values["death_date"], "death")
            self.person.update(values)
            for field, area in self.texts.items():
                self.person[field] = area.get("1.0", "end-1c")
            self.store.save(self.draft, self.pending)
        except ERRORS as exc:
            self.error(exc)
            return False
        tab = self.tabs.index("current")
        self.query.set("")
        self.show(self.key)
        self.tabs.select(tab)
        self.show_warning()
        return True

    def discard(self):
        key = self.key if self.key in self.store.family["people"] else next(iter(self.store.family["people"]), None)
        self.show(key)

    def cancel(self):
        if messagebox.askyesno("Discard edits?", "Discard the unsaved changes for this person?",
                               default="no", parent=self.root):
            self.discard()

    def delete(self):
        name = full_name(self.store.family["people"][self.key])
        if not messagebox.askyesno("Delete person?", f"Delete {name}?",
                                  detail="This also removes their photos, relationships and unsaved edits. "
                                         "Their relatives keep their own records. A backup will be made first.",
                                  default="no", parent=self.root):
            return
        family = copy.deepcopy(self.store.family)
        delete_person(family, self.key)
        try:
            self.store.save(family)
        except ERRORS as exc:
            return self.error(exc)
        self.query.set("")
        self.show(next(iter(family["people"]), None))
        self.show_warning()

    def picture(self, name, size):
        data = self.pending.get(name)
        if data is None:
            data = (self.store.data / name).read_bytes()
        img = tk.PhotoImage(master=self.root, data=data, format="png")
        factor = (max(img.width(), img.height()) + size - 1) // size
        return img.subsample(factor) if factor > 1 else img

    def preview(self, *_):
        if self.key is None:
            return
        selected = self.photos.selection()
        self.promote.config(state="normal" if selected and selected[0] in self.person["photos"] else "disabled")
        self.unphoto.config(state="normal" if selected else "disabled")
        if not selected:
            self.large.config(image="", text="No photographs selected")
            self.large.image = None
            return
        try:
            self.large.image = self.picture(selected[0], min(295, max(140, self.large.winfo_height()-10)))
            self.large.config(image=self.large.image, text="")
        except ERRORS:
            self.large.config(image="", text="Preview unavailable")

    def refresh_photos(self, selected=None):
        self.photos.delete(*self.photos.get_children())
        profile = self.person["profile_photo"]
        self.change.config(text="Change profile photo…" if profile else "Choose profile photo…")
        self.update_heading()
        if profile:
            self.photos.insert("", "end", iid=profile, values=("Profile photo",))
            try:
                self.avatar.image = self.picture(profile, 72)
                self.avatar.config(image=self.avatar.image, text="")
            except ERRORS:
                self.avatar.config(image="", text="?")
        else:
            self.avatar.image = None
        for num, name in enumerate(self.person["photos"], 1):
            self.photos.insert("", "end", iid=name, values=(f"Album photo {num}",))
        if self.photos.get_children():
            choose(self.photos, selected or self.photos.get_children()[0])
        self.preview()

    def add_photos(self, profile=False):
        types = [("Photographs", ("*.jpeg", "*.jpg", "*.png", "*.heic", "*.heif", "*.tif", "*.tiff", "*.gif")),
                 ("All files", "*")]
        if profile:
            source = filedialog.askopenfilename(parent=self.root, title="Choose a profile photo", filetypes=types)
            sources = [source] if source else []
        else:
            sources = filedialog.askopenfilenames(parent=self.root, title="Add photographs", filetypes=types)
        if not sources:
            return
        try:
            images = dict(import_photo(path) for path in sources)
        except ERRORS as exc:
            return self.error(exc)
        self.pending.update(images)
        paths = list(images)
        if profile or not self.person["profile_photo"]:
            if self.person["profile_photo"]:
                self.person["photos"].insert(0, self.person["profile_photo"])
            self.person["profile_photo"] = paths.pop(0)
        self.person["photos"].extend(paths)
        self.changed()
        self.refresh_photos(next(iter(images)))

    def make_profile(self):
        if not self.photos.selection():
            return
        new = self.photos.selection()[0]
        if new in self.person["photos"]:
            self.person["photos"].remove(new)
            old = self.person["profile_photo"]
            if old:
                self.person["photos"].insert(0, old)
            self.person["profile_photo"] = new
            self.changed()
            self.refresh_photos()

    def remove_photo(self):
        if not self.photos.selection() or not messagebox.askyesno(
                "Remove photograph?", "Remove the selected photograph from this person?",
                detail="The original file stays in its original location.",
                default="no", parent=self.root):
            return
        name = self.photos.selection()[0]
        if name == self.person["profile_photo"]:
            self.person["profile_photo"] = None
        else:
            self.person["photos"].remove(name)
        self.pending.pop(name, None)
        self.changed()
        self.refresh_photos()

    def link_buttons(self, *_):
        state = "normal" if self.links.selection() else "disabled"
        self.edit_button.config(state=state)
        self.remove_button.config(state=state)

    def refresh_links(self):
        self.links.delete(*self.links.get_children())
        self.related.delete(*self.related.get_children())
        people = self.draft["people"]
        for index, edge in enumerate(self.draft["relationships"]):
            if self.key in (edge["from"], edge["to"]):
                other, role, detail = describe(edge, self.key)
                name, born, _ = person_label(people, other)
                row = (role, name, detail.title(), born)
                self.links.insert("", "end", iid=str(index), values=row)
        for label, relatives in inferred(self.draft, self.key).items():
            for other in sorted(relatives, key=lambda k: full_name(people[k]).casefold()):
                self.related.insert("", "end", iid=label+other,
                                    values=(label, *person_label(people, other)[:2]))
        self.link_buttons()

    def visit_related(self, *_):
        if self.related.selection():
            key = self.related.selection()[0][-32:]
            if self.leave() and key in self.store.family["people"]:
                self.query.set("")
                self.show(key)

    def add_link(self):
        if len(self.draft["people"]) < 2:
            messagebox.showinfo("Add another person", "Save this person, add a second person, "
                                "then choose Add relationship.", parent=self.root)
            return
        LinkDialog(self)

    def edit_link(self):
        if self.links.selection():
            LinkDialog(self, int(self.links.selection()[0]))

    def set_link(self, other, role, detail, index=None):
        edges = self.draft["relationships"].copy()
        edge = relationship(self.key, role, other, detail)
        if index is None:
            edges.append(edge)
        else:
            edges[index] = edge
        validate({**self.draft, "relationships": edges})
        self.draft["relationships"] = edges
        self.changed()
        self.refresh_links()

    def remove_link(self):
        if not self.links.selection():
            return
        index = int(self.links.selection()[0])
        other, role, _ = describe(self.draft["relationships"][index], self.key)
        name = full_name(self.draft["people"][other])
        if messagebox.askyesno("Remove relationship?", f"Remove the {role.lower()} relationship with {name}?",
                               detail="Both people will stay in your family.", default="no", parent=self.root):
            self.draft["relationships"].pop(index)
            self.changed()
            self.refresh_links()

    def open(self, path, reveal=False):
        try:
            open_in_finder(path, reveal)
        except OSError as exc:
            self.error(exc)

    def example(self):
        try:
            self.open(self.store.example())
        except ERRORS as exc:
            self.error(exc)

    def view(self):
        if self.leave():
            try:
                if self.store.warning or not self.store.output.exists():
                    self.store.export(self.store.output)
                self.open(self.store.output)
            except ERRORS as exc:
                self.error(exc)

    def export(self):
        if not self.leave():
            return
        if not messagebox.askokcancel("Export family tree", "Include the whole family in a read-only page?",
                                      detail="The file includes all photos, biographies, personal notes "
                                             "and relationships. Anyone with a copy can read them.",
                                      parent=self.root):
            return
        path = filedialog.asksaveasfilename(title="Export family tree", parent=self.root,
                                            initialfile="Family Tree.html", defaultextension=".html",
                                            filetypes=[("Web page", "*.html")])
        if path:
            try:
                self.open(self.store.export(path), reveal=True)
            except ERRORS as exc:
                self.error(exc)

    def backup(self):
        if self.leave():
            try:
                archive = self.store.backup()
                if messagebox.askyesno("Backup created", "Your family and photographs are backed up.",
                                       detail=f"{archive.name}\n\nShow the ZIP file in Finder?", parent=self.root):
                    self.open(archive, reveal=True)
            except ERRORS as exc:
                self.error(exc)

    def restore(self):
        if not self.leave():
            return
        path = choose_archive(self.root, self.store)
        if path and restore_confirmed(self.root, self.store, path):
            self.query.set("")
            self.show(next(iter(self.store.family["people"]), None))
            self.show_warning()



def choose_archive(root, store):
    return filedialog.askopenfilename(parent=root, title="Choose a Family Tree backup",
                                      initialdir=str(store.backups), filetypes=[("ZIP backup", "*.zip")])


def restore_confirmed(root, store, path, *, recovery=False):
    def confirm(people, photos):
        safety = ("A copy of your damaged data folder will be kept in backups." if recovery
                  else "Your current family and photographs will be backed up first.")
        return messagebox.askyesno("Restore family?", "Replace the current family with this backup?",
                                   detail=f"{Path(path).name}\n{people} people   ·   "
                                          f"{photos} photos\n\n{safety}", default="no", parent=root)

    try:
        return store.restore(path, recovery=recovery, confirm=confirm)
    except ERRORS as exc:
        messagebox.showerror("Couldn’t restore the backup", str(exc), parent=root)
        return False


def start(root, store):
    try:
        store.load()
    except ERRORS as exc:
        while store.family is None:
            if not messagebox.askyesno("Open a backup?", str(exc),
                                       detail="Choose Yes to recover from a ZIP backup or No to close Family Tree.",
                                       parent=root):
                root.destroy()
                return
            path = choose_archive(root, store)
            if path and restore_confirmed(root, store, path, recovery=True):
                break
    Editor(root, store)
    root.deiconify()
    root.lift()

