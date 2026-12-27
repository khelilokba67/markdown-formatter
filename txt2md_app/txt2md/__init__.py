"""txt2md - convert plain-text files into structured Markdown.

Public API (everything else is internal):
    convert_text(raw, source_name, options) -> str   convert a string
    convert_file(src, dst, options) -> str            convert one file on disk
    Options                                           conversion switches

Package layout:
    txt2md.core   conversion engine (no window, no third-party package)
    txt2md.cli    command-line interface
    txt2md.gui    window (needs customtkinter), loaded only when the window is opened
    txt2md.assets fonts and icons bundled with the app
"""

__version__ = '3.1.0'  # defined before the imports below so submodules can read it; shown in the title bar and by the CLI

from .core.convert import convert_file, convert_text  # re-exported so callers can write: from txt2md import convert_text
from .core.models import Options  # re-exported switches container

__all__ = ['convert_file', 'convert_text', 'Options', '__version__']  # names exported by "from txt2md import *"
