"""User settings: defaults, validation, and a small JSON file in the per-user data folder."""

import json  # file format of the settings file
import os  # atomic replace of the file
from pathlib import Path  # file paths

from ..diagnostics import data_dir  # per-user folder (also holds crash.log)
from .tokens import PALETTES  # accent preset names are validated against the generated palettes

DEFAULTS = {  # every setting with its default value
    'theme': 'System',  # Dark, Light or System
    'accent': 'Indigo',  # name of an accent preset
    'editor_font_size': 13,  # px size of the editor panes (the formatted view reads 3 px larger)
    'reduce_motion': False,  # switch every animation off
    'wrap_lines': True,  # wrap long lines in both panes
    'syntax_colors': True,  # colour the Markdown source
    'start_view': 'Source',  # Markdown pane view when the app starts
    'line_endings': 'LF',  # LF or CRLF for saved .md files
    'input_encoding': 'Auto',  # how text files are read: Auto detects
    'confirm_destructive': True,  # ask before clearing or replacing things
    'messages': 'All',  # All messages, or Problems only (warnings and errors)
    'open_folder_after_batch': False,  # show the output folder when a batch finishes
    'remember_window': True,  # restore the window size and position at start
    'window_geometry': '',  # last window geometry (written on close)
    'opt_toc': False,  # conversion switch: table of contents
    'opt_front': False,  # conversion switch: YAML front matter
    'opt_raw': False,  # conversion switch: keep inline Markdown
    'out_dir': '',  # output folder of the Batch page ('' = next to each source file)
}
CHOICES = {  # allowed values of the enumerated settings
    'theme': ('Dark', 'Light', 'System'), 'accent': tuple(PALETTES), 'start_view': ('Source', 'Formatted'),
    'line_endings': ('LF', 'CRLF'), 'input_encoding': ('Auto', 'UTF-8', 'Windows-1252'), 'messages': ('All', 'Problems only')}
RANGES = {'editor_font_size': (11, 22)}  # allowed numeric ranges (inclusive)


def sanitize(key: str, value):
    """Return `value` if it is valid for `key`, otherwise the default (a damaged file must never break the app)."""
    default = DEFAULTS[key]  # the fallback
    if isinstance(default, bool):  # on/off setting
        return value if isinstance(value, bool) else default  # only real booleans
    if isinstance(default, int):  # numeric setting
        low, high = RANGES[key]  # allowed range
        return value if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high else default  # inside the range
    if key in CHOICES:  # one of a fixed list
        return value if value in CHOICES[key] else default  # must be listed
    return value if isinstance(value, str) else default  # free text (paths, geometry)


class Settings:
    """Holds the settings, tells listeners when one changes, and saves the file."""

    def __init__(self, path: Path = None) -> None:
        self.path = path or (data_dir() / 'settings.json')  # where the file lives
        self.values = dict(DEFAULTS)  # current values
        self._listeners = []  # callables (key, value) told about changes

    @classmethod
    def load(cls, path: Path = None) -> 'Settings':
        """Read the file if it exists; unknown keys and invalid values are ignored."""
        settings = cls(path)  # start from the defaults
        try:  # a missing or damaged file is normal on the first start
            raw = json.loads(settings.path.read_text(encoding='utf-8'))  # parse the JSON object
            for key in DEFAULTS:  # only known keys are taken over
                if isinstance(raw, dict) and key in raw:  # present in the file
                    settings.values[key] = sanitize(key, raw[key])  # validated value
        except (OSError, ValueError):  # unreadable or not JSON
            pass  # keep the defaults
        return settings  # ready to use

    def get(self, key: str):
        """Current value of a setting."""
        return self.values[key]  # KeyError for a typo is deliberate: it is a programming error

    def set(self, key: str, value, save: bool = True) -> None:
        """Change a setting, save the file, and tell the listeners (nothing happens when the value is unchanged)."""
        value = sanitize(key, value)  # never store an invalid value
        if self.values[key] == value:  # nothing to do
            return  # no event, no write
        self.values[key] = value  # remember it
        if save:  # write immediately so a crash cannot lose it
            self.save()  # persist
        for listener in list(self._listeners):  # copy: listeners may register or unregister
            listener(key, value)  # tell the application

    def subscribe(self, listener) -> None:
        """Register a callable(key, value) that runs after every change."""
        self._listeners.append(listener)  # remember it

    def reset(self) -> None:
        """Restore every default (the window geometry is kept) and tell the listeners for each changed key."""
        for key, default in DEFAULTS.items():  # every setting
            if key != 'window_geometry':  # the window keeps its place
                self.set(key, default, save=False)  # silent write, listeners still run
        self.save()  # one file write at the end

    def save(self) -> None:
        """Write the file atomically (temporary file, then replace) so a crash cannot leave half a file."""
        try:  # saving is best effort
            tmp = self.path.with_suffix('.tmp')  # temporary neighbour
            tmp.write_text(json.dumps(self.values, indent=2), encoding='utf-8')  # complete content first
            os.replace(tmp, self.path)  # atomic swap
        except OSError:  # read-only profile or full disk
            pass  # the app keeps working with in-memory settings
