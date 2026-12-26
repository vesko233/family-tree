# Family Tree for Mac

Build a family tree with photos, biographies and relationships. Family Tree works offline and saves your family in `~/FamilyTree`. Keep this folder when updating the app.

## Get started

Unzip `dist/Family Tree.zip`, drag **Family Tree.app** to Applications and open it.

1. Click **Add first person**, enter a name and click **Save changes**.
2. Use **+ Add person** to save another relative.
3. Open **Relationships → Add relationship…**. For example, to add someone’s mother, choose **Parent** and select her name. Click **Add**, then **Save changes**.
4. Click **View tree** to open the tree in your browser. Refresh the page after edits.

## Share or back up

- **Export HTML…** creates a read-only page. Anyone with the file can see **all records, personal notes and photos**.
- **Backups → Create backup** saves your records and photos as a ZIP in `~/FamilyTree/backups/`.
- **Backups → Restore backup…** replaces the current family with the contents of a backup ZIP. To move your tree to another Mac, copy the ZIP to that Mac and restore it there.

## Run from source

Install [Python 3.11+ for macOS](https://www.python.org/downloads/macos/) with Tk 8.6+ and double-click `Launch.command`.

- Run tests with `python3 -B -m unittest discover -s tests -v`.
- With Xcode Command Line Tools installed, run `./Build.command` to install the app in `~/Applications` and create `dist/Family Tree.zip`.
