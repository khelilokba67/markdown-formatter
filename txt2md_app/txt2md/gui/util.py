"""Small helpers shared by the views: text shortening, plural words, error wording, opening folders."""

import os  # startfile on Windows
import subprocess  # open / xdg-open on macOS and Linux
import sys  # platform check


def shorten_middle(text: str, limit: int = 56) -> str:
    """Shorten long paths from the middle ('C:/Users/.../notes.txt') so a line never needs a horizontal scroll bar."""
    if len(text) <= limit:  # short enough already
        return text  # unchanged
    keep = limit - 3  # characters kept besides the three dots
    head = keep // 3  # a little of the start (the drive or root)
    tail = keep - head  # most of the end (the file name matters most)
    return f'{text[:head]}...{text[-tail:]}'  # head, dots, tail


def plural(count: int, word: str) -> str:
    """'1 file', '3 files' (regular English plurals are enough for this app)."""
    return f'{count} {word}' if count == 1 else f'{count} {word}s'  # add an s unless exactly one


def noun(count: int, word: str) -> str:
    """Just the word with the right number ('line' for 1, 'lines' otherwise), for labels that sit beside a counter."""
    return word if count == 1 else word + 's'  # add an s unless exactly one


def friendly_error(exc: Exception) -> str:
    """Plain-language reason for a file error (the raw operating-system text is hard to read)."""
    if isinstance(exc, FileNotFoundError):  # the file or its folder vanished
        return 'The file no longer exists.'  # clear and short
    if isinstance(exc, PermissionError):  # access denied
        return 'No permission to read this file or write the result.'  # both directions are possible
    if isinstance(exc, UnicodeError):  # the bytes are not valid text in the detected encoding
        return 'The text encoding could not be read.'  # tell what kind of problem it is
    return str(exc)  # anything else: the system message is the best detail available


def open_folder(path) -> None:
    """Show a folder in the system file manager (Explorer, Finder, or the desktop's default); failures are ignored."""
    try:  # launching a helper program can fail on unusual systems
        if sys.platform.startswith('win'):  # Windows
            os.startfile(str(path))  # opens Explorer on the folder
        elif sys.platform == 'darwin':  # macOS
            subprocess.Popen(['open', str(path)])  # Finder
        else:  # Linux and others
            subprocess.Popen(['xdg-open', str(path)])  # the desktop's file manager
    except Exception:  # no file manager available
        pass  # nothing else can be done
