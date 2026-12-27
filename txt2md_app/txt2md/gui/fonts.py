"""Fonts: loads the bundled IBM Plex files and builds the CTkFont set every widget uses (self-hosted, no layout shift)."""

import sys  # platform check
import tkinter.font as tkfont  # lists the font families Tk can see

import customtkinter as ctk  # CTkFont and FontManager

from ..resources import resource_path  # bundled font files
from .tokens import TYPE  # type scale in px

BUNDLED = ['IBMPlexSans-Regular.ttf', 'IBMPlexSans-Medium.ttf', 'IBMPlexSans-Bold.ttf',  # files in assets/fonts
           'IBMPlexMono-Regular.ttf', 'IBMPlexMono-Medium.ttf']  # sans for the interface, mono for the editor panes
UI_FALLBACKS = ['IBM Plex Sans', 'Segoe UI', 'SF Pro Text', 'Helvetica Neue', 'DejaVu Sans', 'Arial']  # first installed family wins
MONO_FALLBACKS = ['IBM Plex Mono', 'Cascadia Mono', 'Consolas', 'Menlo', 'DejaVu Sans Mono', 'Courier New']  # zero must be distinguishable


def load_bundled_fonts() -> int:
    """Register the bundled TTF files for this process (Windows); returns how many were registered."""
    loaded = 0  # counter of successful registrations
    if not sys.platform.startswith('win'):  # other systems: use installed fonts (loading would copy files into ~/.fonts)
        return loaded  # fallbacks below pick a good installed family
    for name in BUNDLED:  # each font file
        path = resource_path('fonts', name)  # absolute path inside the source tree or the PyInstaller bundle
        try:  # a missing file or a rejected font must never stop the app
            if path.exists() and ctk.FontManager.load_font(str(path)):  # AddFontResourceEx under the hood, private to this process
                loaded += 1  # count it
        except Exception:  # corrupt font or API difference
            continue  # try the next file
    return loaded  # reported by Fonts for diagnostics


def pick_family(candidates: list, installed: set) -> str:
    """First candidate that Tk can actually render; the last candidate when none is found."""
    for family in candidates:  # in order of preference
        if family in installed:  # Tk sees it
            return family  # use it
    return candidates[-1]  # Arial / Courier New always resolve to something


class Fonts:
    """All fonts of the window, created once after the Tk root exists (CTkFont needs a root)."""

    def __init__(self, root) -> None:
        load_bundled_fonts()  # register the files before asking Tk which families exist
        installed = set(tkfont.families(root))  # every family visible to Tk right now
        self.ui_family = pick_family(UI_FALLBACKS, installed)  # interface font family
        self.mono_family = pick_family(MONO_FALLBACKS, installed)  # editor font family
        self.medium_family = self.ui_family  # fall back to the regular weight when no Medium file is registered
        for suffix in ('Medium', 'Medm'):  # Windows lists the Medium file as its own family; IBM abbreviates it as "Medm" in the name table
            if f'{self.ui_family} {suffix}' in installed:  # Tk can see this spelling
                self.medium_family = f'{self.ui_family} {suffix}'  # use it for buttons and headings
                break  # first match wins
        self.body = ctk.CTkFont(family=self.ui_family, size=TYPE['body'])  # normal text
        self.body_medium = ctk.CTkFont(family=self.medium_family, size=TYPE['body'])  # buttons and emphasised text
        self.caption = ctk.CTkFont(family=self.ui_family, size=TYPE['caption'])  # helper lines and paths
        self.caption_medium = ctk.CTkFont(family=self.medium_family, size=TYPE['caption'])  # small emphasised text
        self.lead = ctk.CTkFont(family=self.medium_family, size=TYPE['lead'])  # section headings
        self.heading = ctk.CTkFont(family=self.medium_family, size=TYPE['heading'])  # empty-state heading
        self.title = ctk.CTkFont(family=self.ui_family, size=TYPE['title'], weight='bold')  # app name
        self.mono = ctk.CTkFont(family=self.mono_family, size=TYPE['mono'])  # editor panes and numbers
        self.mono_stats = ctk.CTkFont(family=self.mono_family, size=TYPE['body'])  # statistics digits
        self.prose = ctk.CTkFont(family=self.ui_family, size=TYPE['lead'])  # reading text of the formatted Markdown view

    def set_editor_size(self, size: int) -> None:
        """Change the editor text size everywhere at once: every widget that uses these CTkFont objects follows by itself."""
        self.mono.configure(size=size)  # source panes
        self.prose.configure(size=size + 3)  # the formatted view reads a little larger
