# Family Tree for Mac

In Finder, press **Shift–Command–H**, open **Applications** and double-click **Family Tree**. You can drag the icon to the Dock for easy access. This standalone application includes its own Python and Tk and opens directly into the editor.

The app and the source launcher share your family in **Home → FamilyTree** (`~/FamilyTree`). The **data** folder holds editable records and imported photographs, **backups** holds recovery copies, and **output** holds the generated tree pages. When you update the app, keep the FamilyTree folder in place.

**First visit** — Choose **Add first person**, type a name and click **Save changes**.

## Installation on another Mac

1. This build of **Family Tree 1.1** targets Apple silicon (M-series Macs). The packaged app is signed locally for this Mac. macOS may ask for approval if a copy is transferred or downloaded.
2. Double-click the application ZIP to expand it, then drag **Family Tree.app** to Applications. Open **Family Tree**. The app creates its working folders automatically.
3. To transfer an existing family, use **Backups → Create backup** on the old Mac. On the new Mac, choose **Backups → Restore backup…** and select that ZIP. Your editable family travels in the separate backup.

The editor and the pages it creates use local files. The app makes no network requests and starts no server. For offline use, choose photos stored on the Mac and keep exports and backup copies on local drives.

## Working with people

**Middle names (1.1 and later).** Under **Details**, enter an optional **Middle name** between the first and last names. Click **Save changes**. In the tree, click a card to see the middle name in the details panel. Leaving it blank hides that row. You can search by middle name in the editor and tree.

If you still have version 1.0.1, use **Launch.command** or install the new build before saving a middle name. The older editor cannot open a family containing saved middle names. Existing families and earlier backups open with the new field blank.

- **Add person** opens a draft. All fields are optional. A person with no name appears as “Unnamed person.” The short ID below each name helps distinguish relatives with the same name.
- **Details** accepts names, a maiden name, dates and places, a biography and personal notes. Enter birth and death dates in **DD-MM-YYYY** format. For example, 03-08-1946 means 3 August 1946. Use **08-1946** if you know just the month and year, or **1946** if you know only the year. Leave unknown dates blank. Put approximate dates such as “around 1900” in the biography or notes.
- **Search** accepts part of a name, maiden name, birth date or short ID. Press Return for the first result and Escape to clear the search.
- **Photos** shows the profile picture and album. Use **Choose profile photo…** for a portrait, or **Add photos…** for several pictures. The first imported picture becomes the profile if none exists. Choose a picture and click **Make profile** to swap it with the current one. Replacing the portrait moves the previous one to the album. Removing a copy leaves the original in its original location.
- **Save changes** stores all three tabs for the selected person. **Cancel** discards your draft after confirmation. The editor asks about unsaved changes before you switch people or quit. Use **⌘N**, **⌘S** and **⌘F** to add, save and find.
- **Delete person…** removes the selected person, their links and their copies of photos after confirmation. Other people's records remain available. A backup captures the last saved state first.

### Connecting relatives

1. Save a record for each person. Select one of them and open **Relationships → Add relationship…**.
2. Choose who the **other person** is to the person you are editing. For example, while editing a daughter, choose **Parent** and select her father. Choose Biological, Adoptive or Unspecified. One known parent is enough.
3. For a couple, choose **Marriage** or **Partnership**. A former couple can be marked Former, or Divorced for a marriage. Additional partners each get their own link.
4. Search the list, select the person, click **Add** and then **Save changes**. Both records now show the connection. Use **Edit…** to change its details or **Remove** to disconnect two people.

Siblings, grandparents and grandchildren appear automatically through parent links. A sibling needs at least one recorded parent in common. Link direction, duplicate people in a relationship, duplicate relationships and ancestry loops are checked before saving.

## Browsing and sharing the tree

**View tree** opens a read-only page in your default browser. Saved changes regenerate the local page. Reload an already open tab to see new information. The page works directly from disk in a modern Safari, Chrome or Firefox with JavaScript enabled.

| To do this | Use this control |
| --- | --- |
| Move around | Drag the background or use the arrow keys. |
| Zoom | Use + and −, a scroll gesture or the zoom buttons. Click the percentage for actual size. |
| See a person | Click a card. Click a photograph to enlarge it, or a family member’s name to follow a link. |
| Search | Type a name, maiden name or date at the top. Select a match or press Return. |
| Focus on one family | Open a card and choose **Focus on family**. This shows ancestors, siblings, partners, descendants and co-parents. |
| Hide or reveal a branch | Use the small − or + below a parent’s card. Co-parents share their children. |
| See the entire tree again | Choose **Reset view** or press 0. |

Green lines connect parents and children. Solid brown lines connect current partners and dashed brown lines connect former partners. Details show the relationship type. Separate family groups sit side by side.

**Export HTML…** creates a single file you can open on another computer. Choose a name and a destination in the save dialog. The file contains all records, personal notes, biographies, relationships and embedded photographs. Anyone with a copy can read them. It is a snapshot and editing your live family later does not change it. Use a ZIP backup for an editable transfer.

## Backup and recovery

- **Save changes** writes every edit and updates the tree. Family Tree backs up the previous records and photographs before the first change to an existing family. After that, the first edit at least seven days after the latest automatic ZIP creates the next backup. If you skip a few weeks, one backup is made when you next edit the family.
- Deleting a saved person or removing the last reference to a photograph always creates a safety ZIP first. This starts a new seven-day interval. Manual backups and copies made before a restore run independently. A required backup failure stops the save. Existing ZIPs are kept until you remove them.
- Use **Backups → Create backup** to capture your latest saved work. Choose **Show backups in Finder** to see it. The filenames sort by date and time, with a suffix indicating a manual backup, automatic backup or before-restore copy. You can copy a ZIP to a separate local drive for recovery after a disk failure.
- Use **Backups → Restore backup…** and choose the ZIP. Review the counts and confirm. The editor checks the version, records, links and photographs first, then backs up your current family and restores the entire chosen snapshot. To undo the restore, choose the ZIP ending in _before_restore.zip. To undo a mistaken deletion, choose the automatic ZIP made immediately before it.
- If the family file or a referenced photo is damaged, startup offers to open a backup. Choose a complete ZIP. The app keeps the old data folder under **backups** with a recovery timestamp before making a repair. Keep that folder if you need help recovering more recent information.
- When you see a warning that the records were saved but the page could not be updated, correct the disk-space or folder-access issue and choose **View tree**. If another editor saved changes first, reopen Family Tree to see the latest records before editing again.

### Updating safely

Quit Family Tree after creating a manual backup. Keep the **FamilyTree** folder in your home folder. For source updates, replace only the Python files, Launch.command, Build.command, python.zsh, FamilyTree.spec, FamilyTree.icns, templates, tests and README.md. Preserve the existing data, backups and output folders. For a packaged update, replace the application in Applications. Both launch methods read the same editable family from your home folder.

## Project guide for maintainers

The application uses Python 3.11+ and its standard library, including Tkinter, ttk, JSON, ZIP, file locks and unittest. It calls the built-in macOS image converter sips for imports and open for local browser and Finder actions. The project requires no Python runtime packages beyond a Tk-enabled Python distribution.

- **main.py** starts Tk and selects the editable directory at ~/FamilyTree, including for a packaged build.
- **gui.py** handles search, editing drafts, relationship selection, photographs and dialogs.
- **family.py** defines the graph, inverse descriptions, inferred relatives, partial dates and validation. JSON and backups use year-first dates (YYYY-MM-DD, YYYY-MM or YYYY) for compatibility. The editor and tree pages display them day first.
- **data_manager.py** manages the filesystem, backups, restore, locking, staged photos, atomic writes and HTML refresh.
- **generator.py** combines templates/tree.html, tree.css and tree.js with escaped JSON and Base64 image data. The browser builds elements from text and uses native SVG lines. The layout ranks people by generation within connected components and places partner groups together where possible.
- **tests/** contains standard-library tests with temporary records.
- **data/family.json** stores UTF-8 JSON with schema_version 1, a people object keyed by permanent UUIDs and a separate relationships list. The optional middle_name field is omitted on disk when blank. Parents point to children. Couples have one unordered record. A link contains a kind, two endpoint IDs and a detail. New versions must explicitly migrate older formats before accepting them. Unknown versions fail validation.
- **data/photos/** stores normalized PNG copies. JSON paths are relative to data. **backups/** holds complete ZIP snapshots. Each includes family.json and referenced photos/ entries. **output/family_tree.html** is the regenerated view.

The editor validates a draft and checks the on-disk snapshot under a local lock. It creates any required backup, installs new immutable photo files and atomically renames a flushed temporary JSON file in the same directory. It only removes retired photos after the commit. The HTML page is a derived copy that can be regenerated independently.

### Verification

From the project directory, with a Tk-enabled Python and an active Mac desktop, run the following developer command.

    python3 -B -m unittest discover -s tests -v

The editor tests use temporary stores and simulated dialog answers. Tests requiring a window skip when Tk cannot connect to a desktop. The sips test runs on macOS. For a browser check, open **View tree**, search for a person and choose **Reset view**. Try expanding and collapsing a branch, then open a separately exported page.

### Launch or rebuild on macOS

Double-click **Launch.command** to run the source. It looks for a local environment or a standard installation of Python 3.11+ with Tk. For a new Mac, use the [macOS Python installer](https://www.python.org/downloads/macos/) and install the Xcode Command Line Tools.

Double-click **Build.command** in Finder, or run this command from the project directory.

    ./Build.command

The build script sets up a private **.build-env** on the first run, installs PyInstaller there if needed, builds the windowed app and checks its code signature. Only initial build-tool installation requires internet access. With a local wheel folder, set PIP_NO_INDEX=1 and PIP_FIND_LINKS to its location for offline setup. Run **./Build.command --check** to prepare or verify the tools without building the app.

After a successful build, **install_app.py** copies the app to a temporary folder in **~/Applications** and checks the copy’s signature. If Family Tree is open during an update, save your work, quit the editor and click **Continue**. The installer replaces **~/Applications/Family Tree.app** in one step. If copying, verification or replacement fails, the previous app stays in place. Finder reveals the installed app.

The build also keeps **dist/Family Tree.app** and the portable **dist/Family Tree.zip**. The editable family stays in **~/FamilyTree**. Build with the target Mac architecture. Sharing an app on another Mac may require signing and notarization.

Build references are [PyInstaller options](https://pyinstaller.org/en/stable/usage.html) and [Python’s Tkinter guide](https://docs.python.org/3/library/tkinter.html).

## Current limits

- One local family per Mac account. One couple record per pair represents their current or latest status. A person can have many different partners. Use notes for repeat marriages to the same person, relationship dates or uncertain histories.
- Photo imports use macOS to create portable PNG copies up to 1,800 pixels on the longest side and 24 MB per file. JPEG, PNG, HEIC/HEIF, TIFF and GIF support depends on the Mac’s image codecs. The tree uses still images. Keep original high-resolution files separately.
- JSON is limited to 64 MB. Each ZIP is self-contained and each page includes the complete photo album in memory. Large collections can take time and disk space. Each automatic ZIP is retained until you remove it. Use **Show backups in Finder** to review them.
- Very large families may start zoomed far out. Some connectors may cross in complex families with shared ancestors and multiple partnerships. Open a card to check exact relationships and use family focus to reduce crowding.
- Family files, ZIPs and HTML exports are readable by anyone who can open them. The application stores them locally and relies on your Mac’s file access controls. Photos and text use local resources throughout.
