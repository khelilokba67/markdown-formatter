"""The application window: owns shared state, the worker mailbox, and ties the pages together."""

import queue  # thread-safe mailbox between worker threads and the window
import re  # validates a saved window geometry
import sys  # platform check for the window icon
from pathlib import Path  # output folder
from tkinter import filedialog  # native folder dialog

import customtkinter as ctk  # window and variables

from .. import __version__  # shown in the title bar
from ..core.models import Options  # conversion switches
from ..diagnostics import install_excepthook, log_exception  # crash reports for a window without a console
from ..resources import resource_path  # bundled icon files
from .batch_view import BatchView  # second page
from .dialogs import ConfirmDialog  # Confirm and Cancel popup
from .editor_view import EditorView  # first page
from .feedback import ToastHost  # stacked messages
from .fonts import Fonts  # bundled fonts
from .motion import set_forced_reduced  # Settings > Reduce motion
from .settings import Settings  # stored user settings
from .settings_panel import SettingsPanel  # the drawer
from .sidebar import Sidebar  # left column
from .theme import apply_palette, pair, remap_colors, space  # tokens and live accent switching
from .widgets import TabBar, use_fonts  # tabs and the font registry

POLL_MS = 50  # how often the window checks the worker mailbox


class App(ctk.CTk):
    """Main window. Pages call back into it for fonts, options, toasts, tab switching and the mailbox."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(fg_color=pair('surface'))  # page surface (about 60 percent of the window)
        self.settings = settings  # stored user settings (also drives the live changes below)
        self.title(f'txt2md {__version__}')  # specific title, not a generic one
        self.minsize(1200, 720)  # below this the Markdown pane header (title, view switch, Edit) no longer fits
        self._restore_geometry()  # last size and position, or a comfortable first size
        self.fonts = Fonts(self)  # bundled fonts (needs the Tk root, so it is created after super().__init__)
        self.fonts.set_editor_size(settings.get('editor_font_size'))  # stored editor text size
        use_fonts(self.fonts)  # widgets read their fonts from here
        self.events = queue.Queue()  # worker threads put messages here, the window polls it
        self._dialog = None  # the open Confirm popup, if any
        out = settings.get('out_dir')  # stored output folder
        self.out_dir = Path(out) if out and Path(out).is_dir() else None  # only folders that still exist
        self.opt_toc = ctk.BooleanVar(value=settings.get('opt_toc'))  # table of contents switch (remembered)
        self.opt_front = ctk.BooleanVar(value=settings.get('opt_front'))  # YAML front matter switch (remembered)
        self.opt_raw = ctk.BooleanVar(value=settings.get('opt_raw'))  # keep inline Markdown switch (remembered)
        self.opt_force = ctk.BooleanVar(value=False)  # overwrite switch (never remembered: it is the risky one)
        self.columnconfigure(1, weight=1)  # the main column takes the width
        self.rowconfigure(0, weight=1)  # and the height
        self.toasts = ToastHost(self, self.fonts)  # floating messages
        self.sidebar = Sidebar(self, self)  # left column
        self.sidebar.grid(row=0, column=0, sticky='nsw')  # fixed width, full height
        main = ctk.CTkFrame(self, fg_color='transparent')  # right column
        main.grid(row=0, column=1, sticky='nsew', padx=space('6'))  # 32 px from the window edges
        main.columnconfigure(0, weight=1)  # content width
        main.rowconfigure(2, weight=1)  # pages take the height
        self.tabs = TabBar(main, ['Editor', 'Batch'], self._raise_page)  # page switcher
        self.tabs.grid(row=0, column=0, sticky='w', pady=(space('4'), 0))  # top left
        ctk.CTkFrame(main, height=1, fg_color=pair('border')).grid(row=1, column=0, sticky='ew')  # divider under the tabs
        self.editor = EditorView(main, self)  # page one
        self.batch = BatchView(main, self)  # page two
        self.pages = {'Editor': self.editor, 'Batch': self.batch}  # name -> page
        for page in self.pages.values():  # both pages share one grid cell
            page.grid(row=2, column=0, sticky='nsew')  # stacked on top of each other
        self.editor.tkraise()  # the editor is visible first
        self.settings_panel = SettingsPanel(self)  # the drawer (hidden until the gear is pressed)
        self.sidebar.set_folder(self.out_dir, animate=False)  # show the remembered folder without the decode effect
        self._bind_shortcuts()  # keyboard shortcuts
        settings.subscribe(self._on_setting)  # live changes from the drawer
        self.protocol('WM_DELETE_WINDOW', self._on_close)  # remember the window geometry when closing
        self.after(POLL_MS, self._poll)  # start listening to the workers
        self.after(250, self._set_icon)  # after customtkinter has set its own icon (it does so at 200 ms)

    # ------------------------------------------------------------------ shared services
    def snapshot_options(self) -> Options:
        """Copy the switch values into an Options object (worker threads must not touch Tk variables)."""
        encodings = {'UTF-8': 'utf-8', 'Windows-1252': 'cp1252'}  # names Python understands ('Auto' means: detect)
        return Options(toc=self.opt_toc.get(), front_matter=self.opt_front.get(), raw_inline=self.opt_raw.get(), force=self.opt_force.get(),
                       encoding=encodings.get(self.settings.get('input_encoding')),  # forced input encoding or None
                       newline='\r\n' if self.settings.get('line_endings') == 'CRLF' else '\n')  # current values

    def options_changed(self) -> None:
        """A conversion switch was toggled: remember the choice and refresh the live preview."""
        self.settings.set('opt_toc', self.opt_toc.get())  # remembered between runs
        self.settings.set('opt_front', self.opt_front.get())  # remembered between runs
        self.settings.set('opt_raw', self.opt_raw.get())  # remembered between runs
        self.editor.schedule_preview()  # new settings, new output

    def toast(self, message: str, kind: str = 'info', seconds: float = 4.5) -> None:
        """Show a message card (kinds: success, error, warning, info); Settings > Messages can hide the friendly ones."""
        if self.settings.get('messages') == 'Problems only' and kind not in ('error', 'warning'):  # the person asked for fewer messages
            return  # stay silent
        self.toasts.show(message, kind, seconds)  # stacked top-right

    def confirm(self, title: str, message: str, on_confirm, confirm_text: str = 'Confirm', always: bool = False) -> None:
        """Ask before a destructive action: a popup with Cancel and Confirm. Skipped (the action just runs) when the setting is off."""
        if not always and not self.settings.get('confirm_destructive'):  # the person turned the question off
            on_confirm()  # do it right away
            return  # done
        if self._dialog is not None:  # one popup at a time
            return  # ignore the second request
        self._dialog = ConfirmDialog(self, self.fonts, title, message, on_confirm, confirm_text=confirm_text,
                                     on_close=lambda: setattr(self, '_dialog', None))  # forget it when it closes

    def has_dialog(self) -> bool:
        """True while a Confirm popup is open."""
        return self._dialog is not None  # used by the drawer so an outside click does not close both

    def open_settings(self) -> None:
        """Open the settings drawer (the gear button)."""
        self.settings_panel.open()  # slides in from the left

    def show_tab(self, name: str) -> None:
        """Switch page from code (the tab bar notifies _raise_page)."""
        self.tabs.select(name)  # restyles the tabs and raises the page

    def _raise_page(self, name: str) -> None:
        """Bring the selected page to the front."""
        self.pages[name].tkraise()  # topmost widget of the shared grid cell is the one that shows

    def choose_output_folder(self) -> None:
        """Ask for an output folder for batch results."""
        folder = filedialog.askdirectory(title='Choose the output folder')  # native dialog
        if folder:  # not cancelled
            self.out_dir = Path(folder)  # remember it
            self.settings.set('out_dir', str(self.out_dir))  # and across runs
            self.sidebar.set_folder(self.out_dir)  # show it

    def reset_output_folder(self) -> None:
        """Go back to writing next to each source file."""
        self.out_dir = None  # default behaviour
        self.settings.set('out_dir', '')  # and across runs
        self.sidebar.set_folder(None)  # default wording

    def set_appearance(self, mode: str) -> None:
        """Dark, Light or System; raw canvases and text colours are refreshed after customtkinter has switched."""
        ctk.set_appearance_mode(mode)  # customtkinter re-colours every tuple colour by itself
        self.after(120, self.recolor)  # then the parts that use raw Tk colours follow

    def apply_accent(self, name: str) -> None:
        """Switch the accent preset while the window is open: swap the colour pairs of every widget, then refresh raw colours."""
        pair_map = apply_palette(name)  # new colours become the active ones
        remap_colors(self, pair_map)  # every widget that held an old colour pair gets the new one
        self.recolor()  # text tags, canvases and icons
        self.sidebar.refresh_icon()  # the gear follows the text colour of the new palette

    def recolor(self) -> None:
        """Refresh everything that cannot take (light, dark) pairs."""
        self.editor.recolor()  # selection colours, syntax tags, statistics
        self.batch.recolor()  # status icons
        self.toasts.recolor()  # toast icons
        self.sidebar.refresh_icon()  # gear image for the current appearance

    def _on_setting(self, key: str, value) -> None:
        """A setting changed (from the drawer or a reset): apply it right away where it has a visible effect."""
        if key == 'theme':  # Dark, Light, System
            self.set_appearance(value)  # customtkinter switches by itself
        elif key == 'accent':  # preset name
            self.apply_accent(value)  # live recolouring
        elif key == 'editor_font_size':  # px
            self.fonts.set_editor_size(value)  # every pane follows
            self.editor.refresh_view()  # the formatted view uses font sizes inside its tags
        elif key == 'reduce_motion':  # on or off
            set_forced_reduced(value)  # animation engine
        elif key == 'wrap_lines':  # on or off
            self.editor.set_wrap(value)  # both panes
        elif key == 'syntax_colors':  # on or off
            self.editor.refresh_view()  # redraw with or without colours
        elif key in ('opt_toc', 'opt_front', 'opt_raw'):  # conversion switches (changed by a reset)
            {'opt_toc': self.opt_toc, 'opt_front': self.opt_front, 'opt_raw': self.opt_raw}[key].set(value)  # sidebar switches follow
            self.editor.schedule_preview()  # new output
        elif key == 'out_dir':  # output folder (changed by a reset)
            self.out_dir = Path(value) if value and Path(value).is_dir() else None  # only folders that exist
            self.sidebar.set_folder(self.out_dir)  # sidebar text follows

    def _restore_geometry(self) -> None:
        """Apply the saved window size and position if they are valid and still on screen; otherwise a default size."""
        saved = self.settings.get('window_geometry') if self.settings.get('remember_window') else ''  # only when remembering is on
        match = re.fullmatch(r'(\d+)x(\d+)([+-]\d+)([+-]\d+)', saved)  # WIDTHxHEIGHT+X+Y
        if match:  # a well-formed value
            width, height, x, y = int(match[1]), int(match[2]), int(match[3]), int(match[4])  # numbers
            if width >= 1200 and height >= 720 and -width + 100 < x < self.winfo_screenwidth() - 100 and 0 <= y < self.winfo_screenheight() - 100:  # visible
                self.geometry(saved)  # restore
                return  # done
        self.geometry('1280x820')  # comfortable first size

    def _on_close(self) -> None:
        """Remember the geometry (when the setting allows) and close."""
        if self.settings.get('remember_window'):  # the person wants it
            self.settings.set('window_geometry', self.geometry())  # e.g. 1280x820+100+60
        self.destroy()  # end the program

    # ------------------------------------------------------------------ keyboard
    def _bind_shortcuts(self) -> None:
        """Ctrl+O open, Ctrl+S save, Ctrl+Shift+C copy Markdown, Ctrl+E edit the Markdown, Ctrl+Shift+M source or formatted, Ctrl+1 and Ctrl+2 switch pages."""
        actions = {'<Control-o>': self._shortcut_open, '<Control-s>': self._shortcut_save, '<Control-C>': self._shortcut_copy,
                   '<Control-e>': self._shortcut_edit, '<Control-M>': self._shortcut_view, '<Control-comma>': self.open_settings,
                   '<Control-Key-1>': lambda: self.show_tab('Editor'), '<Control-Key-2>': lambda: self.show_tab('Batch')}  # key -> action
        targets = [self, self.editor.input_box._textbox, self.editor.output_box._textbox]  # Tk's Text class binds Ctrl+O to "open line"
        for sequence, action in actions.items():  # every shortcut
            for widget in targets:  # on the window and on both text widgets
                widget.bind(sequence, lambda _e, a=action: (a(), 'break')[1])  # run it and stop Tk's own handling

    def _shortcut_open(self) -> None:
        """Ctrl+O: open a file on the Editor page, add files on the Batch page."""
        (self.editor.open_dialog if self.tabs.active == 'Editor' else self.batch.pick_files)()  # page dependent

    def _shortcut_save(self) -> None:
        """Ctrl+S: save the Markdown (Editor page) or run the batch (Batch page)."""
        (self.editor.save_markdown if self.tabs.active == 'Editor' else self.batch.convert_all)()  # page dependent

    def _shortcut_edit(self) -> None:
        """Ctrl+E: turn free editing of the Markdown on or off (Editor page only)."""
        if self.tabs.active == 'Editor':  # the shortcut means nothing on the Batch page
            self.editor.toggle_edit()  # same as the Edit button

    def _shortcut_view(self) -> None:
        """Ctrl+Shift+M: switch the Markdown pane between Source and Formatted (Editor page only)."""
        if self.tabs.active == 'Editor':  # the shortcut means nothing on the Batch page
            self.editor.toggle_view()  # same as the Source / Formatted buttons

    def _shortcut_copy(self) -> None:
        """Ctrl+Shift+C: copy the whole Markdown output."""
        self.editor.copy_markdown()  # same as the button

    # ------------------------------------------------------------------ worker mailbox
    def _poll(self) -> None:
        """Deliver worker messages to the pages (runs on the main thread, every POLL_MS)."""
        try:  # the queue raises Empty when there is nothing left
            while True:  # drain everything that arrived
                self._dispatch(self.events.get_nowait())  # route one message
        except queue.Empty:  # mailbox empty
            pass  # nothing more to do now
        self.after(POLL_MS, self._poll)  # check again shortly

    def _dispatch(self, event: tuple) -> None:
        """Route one worker message by its first element."""
        kind = event[0]  # message type
        if kind == 'preview':  # finished live conversion
            self.editor.on_preview(*event[1:])  # (generation, markdown, seconds)
        elif kind == 'preview_error':  # converter crashed
            self.editor.on_preview_error(*event[1:])  # (generation, message)
        elif kind == 'row':  # one file changed status
            self.batch.on_row(*event[1:])  # (path, status, detail)
        elif kind == 'progress':  # overall progress
            self.batch.on_progress(*event[1:])  # (value, index, total)
        elif kind == 'done':  # batch finished
            self.batch.on_done(*event[1:])  # (counts,)

    # ------------------------------------------------------------------ window details
    def _set_icon(self) -> None:
        """Window and taskbar icon (a .ico on Windows, a PNG elsewhere); failure is harmless."""
        try:  # a missing icon must never stop the app
            if sys.platform.startswith('win'):  # Windows uses an .ico file
                self.iconbitmap(str(resource_path('icon.ico')))  # title bar and taskbar
            else:  # Linux and macOS use an image
                import tkinter  # standard library
                self.iconphoto(True, tkinter.PhotoImage(file=str(resource_path('icon.png'))))  # window icon
        except Exception:  # unsupported format or file missing
            pass  # keep the default icon

    def report_callback_exception(self, exc_type, exc, tb) -> None:
        """Called by Tk when a callback raises: log it and tell the person without closing the window."""
        path = log_exception(exc_type, exc, tb)  # write crash.log
        try:  # the toast system itself may be what failed
            self.toast(f'Something went wrong. Details: {path}', 'error', 10)  # visible error with the log path
        except Exception:  # nothing else can be done
            pass  # the log file still has the details


def run() -> None:
    """Open the window and block until it is closed (called by every launcher)."""
    install_excepthook()  # errors before the window exists go to the log and a dialog
    settings = Settings.load()  # stored settings (defaults on the first start)
    apply_palette(settings.get('accent'))  # the accent must be active before the first widget is created
    set_forced_reduced(settings.get('reduce_motion'))  # animation switch
    ctk.set_appearance_mode(settings.get('theme'))  # Dark, Light or System
    App(settings).mainloop()  # create the window and run the Tk event loop
