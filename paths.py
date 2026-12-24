"""Portable builds keep the launcher and its dependencies next to the app."""
from pathlib import Path
import os,sys

MIRROR=(Path(sys.executable).resolve().parent/'Mirror My Pixel' if getattr(sys,'frozen',False)
        else Path(os.environ['LOCALAPPDATA'])/'Programs'/'Mirror My Pixel')
SCRCPY=MIRROR/'scrcpy-win64-v5.1'
