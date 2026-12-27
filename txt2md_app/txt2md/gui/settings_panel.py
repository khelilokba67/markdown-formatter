"""Settings drawer: slides in from the top-left gear button and groups the settings the way popular web apps do."""

import customtkinter as ctk  # widgets

from .. import __version__  # shown in the About line
from ..diagnostics import data_dir  # folder that holds settings.json and crash.log
from .motion import Tween, ease_in_out, ease_out  # slide animation
from .theme import palette_names, pair, space, swatch, ui_scale  # tokens, accent presets, DPI factor
from .util import open_folder  # opens a folder in the file manager
from .widgets import Button, Segmented, Stepper, Switch  # interactive widgets

WIDTH = 440  # drawer width in px
SHORTCUTS = [('Open a file or add files', 'Ctrl+O'), ('Save the Markdown or convert all', 'Ctrl+S'), ('Copy the Markdown', 'Ctrl+Shift+C'),
             ('Edit the Markdown pane', 'Ctrl+E'), ('Source or Formatted', 'Ctrl+Shift+M'), ('Editor page, Batch page', 'Ctrl+1, Ctrl+2'),
             ('Open Settings', 'Ctrl+,'), ('Close this panel or a popup', 'Esc')]  # reference list (a staple of modern settings screens)


class SettingsPanel(ctk.CTkFrame):
    """Full-height drawer. While it is open it holds the input grab, so the page behind cannot be used; Esc or a click outside closes it."""

    def __init__(self, app) -> None:
        super().__init__(app, width=WIDTH, corner_radius=0, fg_color=pair('surface'), border_width=1, border_color=pair('border_strong'))  # flat panel
        self.app = app  # the window (settings, services)
        self.settings = app.settings  # the settings store
        self.is_open = False  # True while visible
        self._tween = None  # running slide animation
        self._refreshers = []  # callables that copy the stored values into the controls
        self._escape_id = None  # binding id of Esc
        self._click_id = None  # binding id of the outside click
        self.grid_propagate(False)  # fixed width
        self.columnconfigure(0, weight=1)  # content fills the width
        self.rowconfigure(2, weight=1)  # the scrolling area takes the height
        fonts = app.fonts  # shared fonts
        head = ctk.CTkFrame(self, fg_color='transparent')  # title row
        head.grid(row=0, column=0, sticky='ew', padx=space('5'), pady=(space('4'), space('3')))  # top
        head.columnconfigure(0, weight=1)  # title left, button right
        ctk.CTkLabel(head, text='Settings', font=fonts.heading, text_color=pair('text'), anchor='w').grid(row=0, column=0, sticky='w')  # title
        self.close_btn = Button(head, text='Close', command=self.close, width=88)  # closes the drawer
        self.close_btn.grid(row=0, column=1)  # right
        ctk.CTkFrame(self, height=1, fg_color=pair('border')).grid(row=1, column=0, sticky='ew', padx=1)  # divider (1 px in so the panel border stays visible)
        self.body = ctk.CTkScrollableFrame(self, fg_color='transparent', corner_radius=0, label_text='',
                                           scrollbar_button_color=pair('border_strong'), scrollbar_button_hover_color=pair('text_muted'))  # scrolling content
        self.body.grid(row=2, column=0, sticky='nsew', padx=1, pady=(0, 1))  # fills the rest, inside the 1 px border
        self._build_appearance()  # group 1
        self._build_editor()  # group 2
        self._build_output()  # group 3
        self._build_convenience()  # group 4
        self._build_shortcuts()  # group 5
        self._build_data()  # group 6
        app.bind('<Configure>', self._on_app_resize, add='+')  # follow window resizes

    def _fit_height(self) -> None:
        """Make the drawer as tall as the window (customtkinter frames take their size from configure, not from place)."""
        self.configure(height=max(100, round(self.app.winfo_height() / ui_scale(self.app))))  # logical px

    def _on_app_resize(self, _event=None) -> None:
        """Keep the open drawer full height when the window is resized."""
        if self.is_open:  # nothing to do while hidden
            self._fit_height()  # follow the window

    # ------------------------------------------------------------------ building blocks
    def _group(self, title: str) -> None:
        """Group heading (sentence case, no decoration)."""
        ctk.CTkLabel(self.body, text=title, font=self.app.fonts.heading, text_color=pair('text'), anchor='w'
                     ).pack(anchor='w', padx=space('5'), pady=(space('6'), space('2')))  # generous space above each group

    def _field(self, title: str, helper: str = '') -> ctk.CTkFrame:
        """Titled block with an optional helper line; the caller packs the control into the returned frame."""
        box = ctk.CTkFrame(self.body, fg_color='transparent')  # container of this setting
        box.pack(anchor='w', fill='x', padx=space('5'), pady=(space('2'), space('2')))  # stacked
        ctk.CTkLabel(box, text=title, font=self.app.fonts.body_medium, text_color=pair('text'), anchor='w').pack(anchor='w')  # name
        if helper:  # explanation
            ctk.CTkLabel(box, text=helper, font=self.app.fonts.caption, text_color=pair('text_muted'), anchor='w', justify='left',
                         wraplength=WIDTH - 2 * space('5') - 24).pack(anchor='w', pady=(0, space('1')))  # wraps inside the drawer
        return box  # for the control

    def _switch(self, key: str, text: str, helper: str) -> None:
        """On/off setting bound to a stored key."""
        var = ctk.BooleanVar(value=self.settings.get(key))  # state shown by the switch
        row = Switch(self.body, text, helper, var, command=lambda: self.settings.set(key, var.get()), wrap=WIDTH - 2 * space('5') - 80)  # control
        row.pack(anchor='w', fill='x', padx=space('5') - 2, pady=(0, space('1')))  # 2 px left of the text blocks: the focus ring needs room, so the knob lines up with them
        self._refreshers.append(lambda: var.set(self.settings.get(key)))  # follow resets

    def _segmented(self, key: str, title: str, helper: str, options: list, width: int = 92) -> None:
        """Choice setting bound to a stored key."""
        box = self._field(title, helper)  # name and explanation
        control = Segmented(box, options, self.settings.get(key), lambda value: self.settings.set(key, value), button_width=width)  # buttons
        control.pack(anchor='w', pady=(space('1'), 0))  # under the text
        self._refreshers.append(lambda: control.set_value(self.settings.get(key)))  # follow resets

    # ------------------------------------------------------------------ groups
    def _build_appearance(self) -> None:
        """Theme, accent colour, text size, motion."""
        self._group('Appearance')  # heading
        self._segmented('theme', 'Theme', 'Dark, light, or follow your system.', ['Dark', 'Light', 'System'], 112)  # appearance mode
        box = self._field('Accent color', 'Colors the tabs, switches, focus and the main button of each page.')  # swatches
        self.swatch_buttons = {}  # preset name -> (button, caption)
        row = ctk.CTkFrame(box, fg_color='transparent')  # holds the five swatches
        row.pack(anchor='w', pady=(space('1'), 0))  # under the text
        for i, name in enumerate(palette_names()):  # one swatch per preset
            cell = ctk.CTkFrame(row, fg_color='transparent')  # swatch plus its name
            cell.grid(row=0, column=i, padx=(0, space('3')))  # spaced row
            button = Button(cell, text=' ', variant='primary', width=44, command=lambda n=name: self.settings.set('accent', n))  # 44 px target
            button.configure(fg_color=swatch(name), hover_color=swatch(name), corner_radius=22)  # round, in the preset's own brand colour
            button.pack()  # circle
            caption = ctk.CTkLabel(cell, text=name, font=self.app.fonts.caption, text_color=pair('text_muted'))  # the name: colour is never the only cue
            caption.pack(pady=(2, 0))  # under the circle
            self.swatch_buttons[name] = (button, caption)  # remember for styling
        self._refreshers.append(self._style_swatches)  # follow changes
        size_box = self._field('Editor text size', 'Applies to both panes and the formatted view.')  # stepper
        self.size_stepper = Stepper(size_box, self.settings.get('editor_font_size'), 11, 22, lambda v: self.settings.set('editor_font_size', v), unit='px')  # control
        self.size_stepper.pack(anchor='w', pady=(space('1'), 0))  # under the text
        self._refreshers.append(lambda: self.size_stepper.set_value(self.settings.get('editor_font_size')))  # follow resets
        self._switch('reduce_motion', 'Reduce motion', 'Turns animations off. Your system setting is respected as well.')  # motion

    def _style_swatches(self) -> None:
        """Mark the chosen accent: a ring around its circle and a medium-weight name."""
        chosen = self.settings.get('accent')  # stored preset
        for name, (button, caption) in self.swatch_buttons.items():  # every swatch
            selected = name == chosen  # is this the one?
            button._rest_border = 4 if selected else 0  # ring width when not focused
            button._spec = dict(button._spec, border='focus' if selected else None)  # ring colour role (the focus code reads it)
            button.configure(border_width=4 if selected else 0, border_color=pair('focus'))  # draw the ring
            caption.configure(font=self.app.fonts.caption_medium if selected else self.app.fonts.caption,
                              text_color=pair('text') if selected else pair('text_muted'))  # selected name is stronger

    def _build_editor(self) -> None:
        """How the two panes behave."""
        self._group('Editor')  # heading
        self._switch('wrap_lines', 'Wrap long lines', 'Off shows a horizontal scroll bar instead.')  # wrapping
        self._switch('syntax_colors', 'Color the Markdown source', 'Headings, lists, tables, code and links get their own colors.')  # syntax
        self._segmented('start_view', 'Markdown pane on start', 'Source text or the formatted result. Applies the next time you open the app.',
                        ['Source', 'Formatted'], 112)  # start view

    def _build_output(self) -> None:
        """Formatting of files that are read and written."""
        self._group('Files and formatting')  # heading
        self._segmented('line_endings', 'Line endings when saving', 'LF is standard on Mac, Linux and the web. CRLF suits older Windows tools.', ['LF', 'CRLF'], 112)  # newline
        self._segmented('input_encoding', 'Reading text files', 'Auto detects the encoding. Choose one only if accents look wrong.',
                        ['Auto', 'UTF-8', 'Windows-1252'], 112)  # encoding
        ctk.CTkLabel(self.body, text='Table of contents, front matter and the other conversion switches are in the sidebar. They are remembered too.',
                     font=self.app.fonts.caption, text_color=pair('text_muted'), anchor='w', justify='left', wraplength=WIDTH - 2 * space('5') - 24
                     ).pack(anchor='w', padx=space('5'), pady=(space('2'), 0))  # pointer to the sidebar

    def _build_convenience(self) -> None:
        """Small helpers."""
        self._group('Convenience')  # heading
        self._switch('confirm_destructive', 'Ask before clearing or replacing', 'Shows a Confirm and Cancel popup first.')  # confirmations
        self._segmented('messages', 'Messages', 'Problems only hides confirmations such as "Copied".', ['All', 'Problems only'], 140)  # toast filter
        self._switch('open_folder_after_batch', 'Open the folder after a batch', 'Shows the converted files in your file manager.')  # folder
        self._switch('remember_window', 'Remember window size and position', 'Restores them the next time you open the app.')  # geometry

    def _build_shortcuts(self) -> None:
        """Static reference list of the keyboard shortcuts."""
        self._group('Keyboard shortcuts')  # heading
        table = ctk.CTkFrame(self.body, fg_color='transparent')  # two columns
        table.pack(anchor='w', fill='x', padx=space('5'))  # stacked
        table.columnconfigure(0, weight=1)  # action column takes the width
        for i, (action, keys) in enumerate(SHORTCUTS):  # one row per shortcut
            ctk.CTkLabel(table, text=action, font=self.app.fonts.body, text_color=pair('text'), anchor='w'
                         ).grid(row=i, column=0, sticky='w', pady=space('1'))  # what it does
            ctk.CTkLabel(table, text=keys, font=self.app.fonts.mono_stats, text_color=pair('text_muted'), anchor='e'
                         ).grid(row=i, column=1, sticky='e', pady=space('1'))  # the keys, monospace

    def _build_data(self) -> None:
        """Where files live, reset, and the version."""
        self._group('Data and reset')  # heading
        box = self._field('Settings and logs', 'Stored in your user folder. A crash report appears there if the app ever fails.')  # explanation
        buttons = ctk.CTkFrame(box, fg_color='transparent')  # two buttons
        buttons.pack(anchor='w', pady=(space('1'), 0))  # under the text
        Button(buttons, text='Open folder', command=lambda: open_folder(data_dir())).grid(row=0, column=0, padx=(0, space('2')))  # real destination
        Button(buttons, text='Reset all settings', command=self._ask_reset).grid(row=0, column=1)  # restore defaults
        ctk.CTkLabel(self.body, text=f'txt2md {__version__}. Fonts: IBM Plex, SIL Open Font License.', font=self.app.fonts.caption,
                     text_color=pair('text_muted'), anchor='w').pack(anchor='w', padx=space('5'), pady=(space('5'), space('6')))  # about line

    def _ask_reset(self) -> None:
        """Reset needs a Confirm even when the "ask before" setting is off, because it changes everything at once."""
        self.app.confirm('Reset all settings?', 'Theme, accent color, text size and every other setting here return to their defaults. Your files are not touched.',
                         self._do_reset, confirm_text='Confirm', always=True)  # popup above the drawer

    def _do_reset(self) -> None:
        """Restore the defaults and show them."""
        self.settings.reset()  # listeners apply every change
        self.refresh()  # controls show the defaults
        self.app.toast('Settings reset to their defaults.', 'success', 3)  # confirmation

    def refresh(self) -> None:
        """Copy the stored values into every control (called when the drawer opens and after a reset)."""
        for refresher in self._refreshers:  # each control
            refresher()  # update it

    # ------------------------------------------------------------------ open and close
    def open(self) -> None:
        """Slide in from the left edge in 220 ms and take the input grab."""
        if self.is_open:  # already visible
            return  # nothing to do
        self.is_open = True  # state
        self.refresh()  # show the current values
        self._fit_height()  # full window height
        self.place(x=-WIDTH, y=0)  # start just outside the window
        self.lift()  # above the sidebar and the pages
        self._escape_id = self.app.bind('<Escape>', lambda _e: self.close(), add='+')  # Esc closes
        self._click_id = self.app.bind('<Button-1>', self._outside_click, add='+')  # a click outside closes

        def step(t: float) -> None:  # one frame
            self.place(x=round(-WIDTH * (1 - t)), y=0)  # slide

        def arrived() -> None:  # after the slide
            self.update_idletasks()  # must be viewable to take a grab
            self.grab_set()  # modal
            self.close_btn._text_label.focus_set()  # keyboard focus moves into the drawer

        self._tween = Tween(self, 220, step, arrived, ease=ease_out).start()  # slow-out arrival

    def close(self) -> None:
        """Slide out in 160 ms, release the grab, and return the focus to the gear button."""
        if not self.is_open:  # already closed
            return  # nothing to do
        self.is_open = False  # state
        self.app.unbind('<Escape>', self._escape_id)  # stop listening
        self.app.unbind('<Button-1>', self._click_id)  # stop listening
        try:  # the grab may already be gone
            self.grab_release()  # input goes back to the window
        except Exception:  # not grabbed
            pass  # nothing to release

        def step(t: float) -> None:  # one frame
            self.place(x=round(-WIDTH * t), y=0)  # slide out

        def gone() -> None:  # after the slide
            self.place_forget()  # unmap
            self.app.sidebar.settings_btn._text_label.focus_set()  # focus returns to where the person came from

        self._tween = Tween(self, 160, step, gone, ease=ease_in_out).start()  # quick exit

    def _outside_click(self, event) -> None:
        """Close when the click landed outside the drawer (and no popup is open above it)."""
        if self.app.has_dialog():  # a confirm popup handles its own clicks
            return  # ignore
        x, y = event.x_root - self.winfo_rootx(), event.y_root - self.winfo_rooty()  # position relative to the drawer
        if not (0 <= x < self.winfo_width() and 0 <= y < self.winfo_height()):  # outside the rectangle
            self.close()  # dismiss
