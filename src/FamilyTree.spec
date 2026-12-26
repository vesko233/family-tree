# Build a Finder application from a read-only list of source assets.
from pathlib import Path

source = Path(SPECPATH)
icon = str(source / 'FamilyTree.icns')
analysis = Analysis(
    [str(source / 'main.py')],
    pathex=[str(source.parent)],
    datas=[(str(source / 'templates' / asset), 'src/templates')
           for asset in ('tree.html', 'tree.css', 'tree.js')],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz, analysis.scripts, [],
    name='Family Tree',
    exclude_binaries=True,
    console=False,
    upx=False,
    icon=icon,
    argv_emulation=False,
)
directory = COLLECT(exe, analysis.binaries, analysis.datas, name='Family Tree', upx=False)
app = BUNDLE(
    directory,
    name='Family Tree.app',
    icon=icon,
    version='1.1.0',
    bundle_identifier='local.familytree.editor',
    info_plist={
        'CFBundleVersion': '3',
        'LSApplicationCategoryType': 'public.app-category.lifestyle',
    },
)
