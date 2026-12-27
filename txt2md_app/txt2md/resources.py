"""Locating bundled files (fonts, icons) both when running from source and inside a PyInstaller build."""

import sys  # detects the frozen state and exposes PyInstaller's extraction folder
from pathlib import Path  # file paths


def app_root() -> Path:
    """Folder that contains the `txt2md` package: the source folder, or PyInstaller's bundle folder."""
    bundled = getattr(sys, '_MEIPASS', None)  # set only inside a PyInstaller build (onefile temp dir or onedir _internal)
    if bundled:  # running as a packaged app
        return Path(bundled)  # data files were copied below this folder by the .spec file
    return Path(__file__).resolve().parent.parent  # running from source: one level above this file's package


def resource_path(*parts: str) -> Path:
    """Absolute path of a file inside txt2md/assets, e.g. resource_path('fonts', 'IBMPlexSans-Regular.ttf')."""
    return app_root().joinpath('txt2md', 'assets', *parts)  # same relative layout in source and in the bundle
