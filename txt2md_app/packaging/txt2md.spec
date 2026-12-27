# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller recipe for txt2md. One file builds either program, chosen with environment variables:

    TXT2MD_TARGET = gui (default)  -> windowed app  dist/txt2md/txt2md(.exe)
                    cli            -> console tool  dist/txt2md-cli/txt2md-cli(.exe)
    TXT2MD_ONEFILE = 1             -> a single self-extracting file instead of a folder (slower start-up)

Run it through packaging/build_windows.bat (Windows) or packaging/build.sh (Linux and macOS).
SPECPATH, Analysis, PYZ, EXE and COLLECT are provided by PyInstaller when it executes this file.
"""

import os  # reads the environment variables above
import re  # extracts the version number
import sys  # platform check
from pathlib import Path  # paths

from PyInstaller.utils.hooks import collect_data_files  # finds the data files of customtkinter (themes and its icon font)

ROOT = Path(SPECPATH).resolve().parent  # project folder: this spec lives in <project>/packaging
TARGET = os.environ.get('TXT2MD_TARGET', 'gui').lower()  # which program to build
ONEFILE = os.environ.get('TXT2MD_ONEFILE') == '1'  # single file or folder
VERSION = re.search(r"__version__ = '([^']+)'", (ROOT / 'txt2md' / '__init__.py').read_text(encoding='utf-8')).group(1)  # single source of truth

if TARGET == 'cli':  # console tool: no window libraries, no assets
    ENTRY, NAME, CONSOLE = ROOT / 'packaging' / 'cli_entry.py', 'txt2md-cli', True  # script, output name, keep the console
    DATAS, HIDDEN, EXCLUDES = [], [], ['tkinter', 'customtkinter', 'PIL', 'darkdetect', '_tkinter']  # nothing to bundle; keep the exe small
else:  # windowed app
    ENTRY, NAME, CONSOLE = ROOT / 'packaging' / 'gui_entry.py', 'txt2md', False  # script, output name, no console window
    DATAS = [(str(ROOT / 'txt2md' / 'assets'), 'txt2md/assets')]  # fonts and icons: resources.py looks for them at txt2md/assets
    DATAS += collect_data_files('customtkinter')  # customtkinter's theme JSON files and its icon font
    HIDDEN = ['PIL._tkinter_finder']  # Pillow loads this module by name when it draws an image in a Tk window (static analysis cannot see it)
    EXCLUDES = ['numpy', 'matplotlib', 'scipy', 'pandas', 'yaml', 'IPython', 'pytest', 'setuptools', 'unittest']  # large packages the app never imports
    # (PyInstaller bundles whatever happens to be installed next to Pillow; excluding them keeps the build small)

ICON, VERSION_FILE = None, None  # Windows-only extras, filled in below
if sys.platform.startswith('win'):  # icon and version resource exist only in Windows executables
    ICON = str(ROOT / 'txt2md' / 'assets' / 'icon.ico')  # file icon, window and taskbar icon
    numbers = (VERSION.split('.') + ['0', '0', '0', '0'])[:4]  # 3.0.0 -> 3, 0, 0, 0
    VERSION_FILE = str(ROOT / 'build' / f'version_info_{NAME}.txt')  # generated on every build so it can never disagree with __version__
    (ROOT / 'build').mkdir(exist_ok=True)  # PyInstaller creates it too, but not yet at this point
    Path(VERSION_FILE).write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({', '.join(numbers)}), prodvers=({', '.join(numbers)}), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'txt2md'),
      StringStruct('FileDescription', 'txt2md - plain text to structured Markdown'),
      StringStruct('FileVersion', '{VERSION}'),
      StringStruct('InternalName', '{NAME}'),
      StringStruct('OriginalFilename', '{NAME}.exe'),
      StringStruct('ProductName', 'txt2md'),
      StringStruct('ProductVersion', '{VERSION}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""", encoding='utf-8')  # the text format PyInstaller reads for --version-file

a = Analysis(  # step 1: follow the imports starting from the entry script
    [str(ENTRY)],  # the script that starts the program
    pathex=[str(ROOT)],  # makes the `txt2md` package importable (it sits next to run_gui.py, not inside site-packages)
    binaries=[],  # no extra DLLs
    datas=DATAS,  # files copied next to the program
    hiddenimports=HIDDEN,  # only Pillow's dynamic Tk helper; every txt2md import is a normal static import (the point of the clean layout)
    hookspath=[],  # default hooks
    runtime_hooks=[],  # none
    excludes=EXCLUDES,  # packages that must not be bundled
    noarchive=False,  # keep python modules inside the compressed archive
)
pyz = PYZ(a.pure)  # step 2: pack the python modules

if ONEFILE:  # one self-extracting file: everything goes into the EXE
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name=NAME, debug=False, strip=False, upx=False,
              console=CONSOLE, icon=ICON, version=VERSION_FILE)  # upx off: compressed exes trigger more antivirus warnings
else:  # folder build (default): fast start-up, easier to sign and to wrap in an installer
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=NAME, debug=False, strip=False, upx=False,
              console=CONSOLE, icon=ICON, version=VERSION_FILE)  # the exe only; libraries are collected next to it
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=NAME)  # step 3: gather everything in dist/<name>/
