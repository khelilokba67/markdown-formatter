"""Left column: settings button, brand, conversion switches, and the save location."""

import customtkinter as ctk  # widgets
from PIL import Image  # loads the logo (Pillow is installed together with customtkinter)

from ..resources import resource_path  # bundled icon
from .feedback import decode_text  # scramble-to-resolve effect for the folder path
from .icons import gear_image  # the settings gear
from .theme import SIZE, pair, space  # tokens
from .util import shorten_middle  # long paths are shortened from the middle
from .widgets import Button, Switch  # interactive widgets

NO_FOLDER_TEXT = 'Next to each source file'  # shown when no output folder is chosen


class Sidebar(ctk.CTkFrame):
    """Secondary band of the window (about 30 percent of the surface): everything that applies to both pages."""

    def __init__(self, master, app) -> None:
        super().__init__(master, width=SIZE['sidebar'], corner_radius=0, fg_color=pair('surface_2'))  # flat full-height band
        self.app = app  # state (option variables, output folder) and callbacks live in the application
        self.grid_propagate(False)  # keep the fixed width
        self.columnconfigure(0, weight=1)  # content fills the width
        self.rowconfigure(4, weight=1)  # free space sits below the save location
        pad = space('5')  # 24 px side padding
        fonts = app.fonts  # shared fonts
        self.settings_btn = Button(self, text='Settings', variant='ghost', command=app.open_settings, image=gear_image(20), compound='left', width=132)  # top-left corner
        self.settings_btn.grid(row=0, column=0, sticky='w', padx=space('3'), pady=(space('3'), 0))  # the most top-left control of the window
        brand = ctk.CTkFrame(self, fg_color='transparent')  # logo and name
        brand.grid(row=1, column=0, sticky='ew', padx=pad, pady=(space('4'), space('5')))  # below the settings button
        logo = Image.open(resource_path('icon.png'))  # bundled 256 px icon
        self.logo = ctk.CTkImage(light_image=logo, dark_image=logo, size=(44, 44))  # drawn at 44 px, sharp on high-DPI screens
        ctk.CTkLabel(brand, image=self.logo, text='').grid(row=0, column=0, rowspan=2, padx=(0, space('3')))  # app icon
        ctk.CTkLabel(brand, text='txt2md', font=fonts.title, text_color=pair('text'), anchor='w').grid(row=0, column=1, sticky='w')  # name
        ctk.CTkLabel(brand, text='Plain text to Markdown', font=fonts.caption, text_color=pair('text_muted'), anchor='w'
                     ).grid(row=1, column=1, sticky='w')  # what it does, in four words
        options = ctk.CTkFrame(self, fg_color='transparent')  # conversion switches
        options.grid(row=2, column=0, sticky='ew', padx=pad)  # below the brand
        ctk.CTkLabel(options, text='Conversion', font=fonts.lead, text_color=pair('text'), anchor='w').pack(anchor='w', pady=(0, space('2')))  # group title
        for text, helper, variable in [  # the four switches with a one-line explanation each
                ('Table of contents', 'Adds a linked list of the headings.', app.opt_toc),
                ('YAML front matter', 'Adds title, source file and date at the top.', app.opt_front),
                ('Keep inline Markdown', 'Use when the text already contains Markdown symbols.', app.opt_raw),
                ('Overwrite existing files', 'Batch only. Replaces .md files that exist.', app.opt_force)]:
            Switch(options, text, helper, variable, command=app.options_changed).pack(anchor='w', fill='x', pady=(0, space('1')))  # one row each
        place = ctk.CTkFrame(self, fg_color='transparent')  # save location
        place.grid(row=3, column=0, sticky='ew', padx=pad, pady=(space('5'), 0))  # below the switches
        ctk.CTkLabel(place, text='Save location', font=fonts.lead, text_color=pair('text'), anchor='w').pack(anchor='w')  # group title
        self.folder_label = ctk.CTkLabel(place, text=NO_FOLDER_TEXT, font=fonts.body, text_color=pair('text_muted'), anchor='w',
                                         justify='left', wraplength=SIZE['sidebar'] - 2 * pad)  # current choice, wraps instead of scrolling
        self.folder_label.pack(anchor='w', pady=(space('1'), space('3')))  # between title and buttons
        buttons = ctk.CTkFrame(place, fg_color='transparent')  # two buttons side by side
        buttons.pack(anchor='w')  # left aligned
        Button(buttons, text='Choose folder', command=app.choose_output_folder).grid(row=0, column=0, padx=(0, space('2')))  # folder dialog
        Button(buttons, text='Reset', variant='ghost', command=app.reset_output_folder, width=72).grid(row=0, column=1)  # back to default

    def set_folder(self, path, animate: bool = True) -> None:
        """Show the chosen output folder (None shows the default wording); the text resolves from scrambled characters."""
        text = NO_FOLDER_TEXT if path is None else shorten_middle(str(path), 44)  # wording
        if animate:  # normal case
            decode_text(self.folder_label, text)  # decode into the new text
        else:  # start-up: no animation
            self.folder_label.configure(text=text)  # plain text

    def refresh_icon(self) -> None:
        """Redraw the gear after the accent colour changed (the neutrals shift slightly with the hue)."""
        self.settings_btn.configure(image=gear_image(20))  # new image in the current text colours
