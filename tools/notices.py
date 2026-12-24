"""Collect distribution license files beside the DLLs in the portable bundle."""
from pathlib import Path
import shutil, sys
from importlib.metadata import distribution

root=Path(__file__).resolve().parents[1]
dest=root/'dist'/'PocketDock'/'licenses'
shutil.copy(Path(sys.base_prefix)/'LICENSE.txt',dest/'CPython.txt')
packages=[line.split('==')[0] for line in (root/'requirements.txt').read_text().splitlines() if line.strip()]
for name in packages+['pyinstaller']:
    dist=distribution(name)
    if name.lower() in ('shiboken6','pyside6_essentials'):continue
    for path in dist.files:
        if '.dist-info' not in str(path) or not path.name.lower().startswith(('license','copying')):continue
        dst=dest/name/Path(*path.parts[1:])
        dst.parent.mkdir(exist_ok=True,parents=True)
        shutil.copy(dist.locate_file(path),dst)
