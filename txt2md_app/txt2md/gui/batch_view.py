"""Batch page: a list of files with per-file status, one progress bar, and a single primary action."""

import threading  # the batch runs off the main thread
from pathlib import Path  # file paths
from tkinter import filedialog  # native file and folder dialogs
from typing import Dict, List, Optional, Tuple  # type hints

import customtkinter as ctk  # widgets

from ..core.convert import collect_inputs, convert_file, target_path  # the conversion API
from .feedback import burst  # completion particles
from .indicators import StatusIcon  # per-file status glyph
from .motion import Tween, ease_in_out, ease_out, lerp, lerp_color  # animation helpers
from .theme import SIZE, pair, resolve, space  # tokens
from .util import friendly_error, open_folder, plural, shorten_middle  # text helpers and folder opening
from .widgets import Button, Switch  # interactive widgets

STATUS_WORD = {'queued': 'Waiting', 'busy': 'Converting', 'converted': 'Converted', 'skipped': 'Skipped', 'failed': 'Failed'}  # words beside icons
ICON_FOR = {'queued': 'queued', 'busy': 'busy', 'converted': 'success', 'skipped': 'skipped', 'failed': 'failed'}  # status to icon state
BANDS = ('surface', 'surface_2')  # alternating row backgrounds (the secondary share of the 60-30-10 split)


class Row:
    """The widgets of one file row; all cells are direct children of the row frame so background changes reach them."""

    def __init__(self, view: 'BatchView', src: Path, band: str) -> None:
        fonts = view.app.fonts  # shared fonts
        self.src = src  # the file this row stands for
        self.frame = ctk.CTkFrame(view.list, corner_radius=0, fg_color=pair(band), height=SIZE['row'])  # flat band, no card
        self.frame.pack(fill='x')  # full width, stacked
        self.frame.grid_propagate(False)  # keep the fixed height (also lets the collapse animation shrink it)
        self.frame.columnconfigure(1, weight=1)  # the name column takes the free width
        self.icon = StatusIcon(self.frame, size=20, bg_role=band)  # status glyph
        self.icon.grid(row=0, column=0, rowspan=2, padx=(space('4'), space('3')), pady=space('2'))  # left cell
        self.name = ctk.CTkLabel(self.frame, text=src.name, font=fonts.body_medium, text_color=pair('text'), anchor='w')  # file name
        self.name.grid(row=0, column=1, sticky='sw', pady=(space('2'), 0))  # upper line
        self.detail = ctk.CTkLabel(self.frame, text=shorten_middle(str(src.parent), 64), font=fonts.caption,  # folder, later the result
                                   text_color=pair('text_muted'), anchor='w')  # muted second line
        self.detail.grid(row=1, column=1, sticky='nw', pady=(0, space('2')))  # lower line
        self.status = ctk.CTkLabel(self.frame, text=STATUS_WORD['queued'], font=fonts.body, text_color=pair('text'), width=96, anchor='e')  # word
        self.status.grid(row=0, column=2, rowspan=2, padx=space('3'))  # status word cell
        self.preview = Button(self.frame, text='Preview', command=lambda: view.app.editor.load_file(src), width=88)  # open in the editor
        self.preview.grid(row=0, column=3, rowspan=2, padx=(0, space('2')))  # action cell
        self.remove = Button(self.frame, text='Remove', variant='ghost', command=lambda: view.remove(src), width=88)  # drop the row
        self.remove.grid(row=0, column=4, rowspan=2, padx=(0, space('3')))  # action cell

    def set_band(self, band: str) -> None:
        """Change the background band (rows are re-striped after a removal)."""
        self.frame.configure(fg_color=pair(band))  # customtkinter updates the labels and buttons that sit on it
        self.icon.bg_role = band  # the raw canvas needs its surface told explicitly
        self.icon.recolor()  # repaint with the new surface


class BatchView(ctk.CTkFrame):
    """Owns the file list, the conversion worker, and the empty state."""

    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color='transparent')  # same surface as the window
        self.app = app  # fonts, options, mailbox, toasts
        self.files: Dict[Path, Path] = {}  # source file -> root folder (for relative output paths)
        self.rows: Dict[Path, Row] = {}  # widgets of each row
        self.order: List[Path] = []  # display order (drives the alternating bands)
        self.busy = False  # True while a batch runs
        self._progress = 0.0  # progress bar value currently shown
        self._progress_tween = None  # running progress animation
        self._empty_tween = None  # running empty-state animation
        self._last_output = None  # folder of the most recent converted file (opened after a batch when the setting is on)
        self.recursive = ctk.BooleanVar(value=True)  # include sub-folders when adding a folder
        self.columnconfigure(0, weight=1)  # everything uses the full width
        self.rowconfigure(2, weight=1)  # the list takes the free height
        self._build_toolbar()  # row 0
        ctk.CTkFrame(self, height=1, fg_color=pair('border')).grid(row=1, column=0, sticky='ew')  # divider above the list
        self._build_list()  # row 2
        ctk.CTkFrame(self, height=1, fg_color=pair('border')).grid(row=3, column=0, sticky='ew')  # divider below the list
        self._build_footer()  # row 4
        self._show_empty(animate=False)  # nothing listed yet
        self._refresh_controls()  # button states and summary text

    # ------------------------------------------------------------------ layout
    def _build_toolbar(self) -> None:
        """Add and clear actions above the list."""
        bar = ctk.CTkFrame(self, fg_color='transparent')  # holds the controls
        bar.grid(row=0, column=0, sticky='ew', pady=(space('4'), space('3')))  # top of the page
        bar.columnconfigure(3, weight=1)  # spacer pushes Clear list to the right edge
        Button(bar, text='Add files', command=self.pick_files).grid(row=0, column=0, padx=(0, space('2')))  # file dialog
        Button(bar, text='Add folder', command=self.pick_folder).grid(row=0, column=1, padx=(0, space('4')))  # folder dialog
        Switch(bar, 'Include sub-folders', '', self.recursive).grid(row=0, column=2)  # folder option (applies to the next folder you add)
        self.clear_btn = Button(bar, text='Clear list', command=self.ask_clear_all)  # one press opens the Confirm and Cancel popup
        self.clear_btn.grid(row=0, column=4)  # right edge

    def _build_list(self) -> None:
        """Scrolling list plus the empty state that floats above it."""
        self.host = ctk.CTkFrame(self, fg_color=pair('surface'), corner_radius=0)  # container the empty state is placed in
        self.host.grid(row=2, column=0, sticky='nsew')  # fills the free height
        self.host.columnconfigure(0, weight=1)  # list uses the width
        self.host.rowconfigure(0, weight=1)  # and the height
        self.list = ctk.CTkScrollableFrame(self.host, fg_color=pair('surface'), corner_radius=0, label_text='',  # flat scrolling area
                                           scrollbar_button_color=pair('border_strong'), scrollbar_button_hover_color=pair('text_muted'))  # scroll bar
        self.list.grid(row=0, column=0, sticky='nsew')  # fills the host
        self.empty = ctk.CTkFrame(self.host, fg_color='transparent')  # the empty state block
        self.empty_title = ctk.CTkLabel(self.empty, text='No files yet', font=self.app.fonts.heading, text_color=pair('text'))  # heading
        self.empty_title.pack()  # centred
        self.empty_text = ctk.CTkLabel(self.empty, text='Add text files, or a whole folder, and convert them together.',  # explanation
                                       font=self.app.fonts.body, text_color=pair('text_muted'), wraplength=440, justify='center')  # wraps (one line at this width)
        self.empty_text.pack(pady=(space('2'), space('4')))  # under the heading
        buttons = ctk.CTkFrame(self.empty, fg_color='transparent')  # row of two actions
        buttons.pack()  # centred
        Button(buttons, text='Add files', command=self.pick_files).grid(row=0, column=0, padx=(0, space('2')))  # same action as the toolbar
        Button(buttons, text='Add folder', command=self.pick_folder).grid(row=0, column=1)  # same action as the toolbar

    def _build_footer(self) -> None:
        """Summary text, progress bar and the page's primary action."""
        foot = ctk.CTkFrame(self, fg_color='transparent')  # holds the three items
        foot.grid(row=4, column=0, sticky='ew', pady=(space('4'), space('4')))  # bottom of the page
        foot.columnconfigure(1, weight=1)  # the progress bar takes the free width
        self.summary = ctk.CTkLabel(foot, text='', font=self.app.fonts.body, text_color=pair('text'), anchor='w', width=170)  # state in words
        self.summary.grid(row=0, column=0, sticky='w')  # left
        self.bar = ctk.CTkProgressBar(foot, height=8, corner_radius=4, fg_color=pair('border'), progress_color=pair('brand'))  # overall progress
        self.bar.grid(row=0, column=1, sticky='ew', padx=space('4'))  # middle
        self.bar.set(0)  # starts empty
        self.convert_btn = Button(foot, text='Convert all', variant='primary', command=self.convert_all, width=150)  # primary action
        self.convert_btn.grid(row=0, column=2)  # right

    def recolor(self) -> None:
        """Repaint raw canvases after an appearance change."""
        for row in self.rows.values():  # every row
            row.icon.recolor()  # status icon

    # ------------------------------------------------------------------ list management
    def pick_files(self) -> None:
        """Add individual text files."""
        paths = filedialog.askopenfilenames(title='Add text files', filetypes=[('Text files', '*.txt *.text'), ('All files', '*.*')])  # dialog
        self.add_files([(Path(p), Path(p).parent) for p in paths])  # root = the file's own folder

    def pick_folder(self) -> None:
        """Add every text file of a folder (optionally recursively)."""
        folder = filedialog.askdirectory(title='Add a folder')  # native dialog
        if not folder:  # cancelled
            return  # nothing to add
        pairs = list(collect_inputs([folder], self.recursive.get()))  # (file, root) pairs
        if not pairs:  # nothing found
            self.app.toast('No .txt files found in that folder.', 'warning')  # explain
        self.add_files(pairs)  # add what was found

    def add_files(self, pairs: List[Tuple[Path, Path]]) -> None:
        """Register files and create their rows."""
        added = 0  # new rows
        for src, root in pairs:  # each (file, root)
            if src in self.files:  # already listed
                continue  # avoid duplicates
            self.files[src] = root  # remember the root for the output path
            self.order.append(src)  # display order
            self.rows[src] = Row(self, src, BANDS[(len(self.order) - 1) % 2])  # create the widgets
            added += 1  # count it
        if added:  # something new
            self._hide_empty()  # the list is no longer empty
            self.app.show_tab('Batch')  # make sure the list is visible
        self._refresh_controls()  # update buttons and summary

    def remove(self, src: Path) -> None:
        """Remove one file: its row folds shut, the rows below glide up, and the empty state rises when it was the last one."""
        row = self.rows.pop(src, None)  # take the row out of the registry first
        self.files.pop(src, None)  # forget the file
        if src in self.order:  # keep the order list in sync
            self.order.remove(src)  # drop it
        if row is None:  # nothing to animate
            return  # done
        ground = resolve('surface_2') if row.icon.bg_role == 'surface_2' else resolve('surface')  # colour the row fades into
        start_h = SIZE['row']  # height before the collapse

        def step(t: float) -> None:  # one frame of the collapse
            row.frame.configure(height=max(1, round(start_h * (1 - t))))  # fold the height
            for label, role in ((row.name, 'text'), (row.detail, 'text_muted'), (row.status, 'text')):  # fade the text out
                label.configure(text_color=lerp_color(resolve(role), ground, min(1.0, t * 1.6)))  # blend toward the band

        def done() -> None:  # after the fold
            row.icon._stop()  # stop a spinner that might still run
            row.frame.destroy()  # free the widgets
            self._restripe()  # rows below keep alternating bands
            if not self.files:  # that was the last row
                self._show_empty(animate=True)  # empty state rises into place
            self._refresh_controls()  # update buttons and summary

        Tween(self, 200, step, done, ease=ease_in_out).start()  # 200 ms collapse

    def ask_clear_all(self) -> None:
        """Clear list button: ask first, then remove every row."""
        if self.busy or not self.files:  # nothing to remove, or the worker is using the rows
            return  # ignore
        self.app.confirm(f'Remove {plural(len(self.files), "file")} from the list?', 'Only the list is emptied. The files stay on your disk.', self.clear_all)  # popup

    def clear_all(self) -> None:
        """Remove every row (ignored while a batch runs; runs after Confirm)."""
        if self.busy:  # rows are in use by the worker
            return  # refuse
        for src in list(self.order):  # copy: the list changes while we loop
            self.remove(src)  # each row folds away
        self._set_progress(0.0)  # reset the bar

    def _restripe(self) -> None:
        """Give the remaining rows alternating bands again."""
        for index, src in enumerate(self.order):  # position decides the band
            self.rows[src].set_band(BANDS[index % 2])  # update the row

    # ------------------------------------------------------------------ empty state
    def _hide_empty(self) -> None:
        """Remove the empty state immediately."""
        if self._empty_tween:  # an animation is running
            self._empty_tween.cancel()  # stop it
        self.empty.place_forget()  # unmap
        self.list.grid()  # the list (and its scroll bar) is visible again

    def _show_empty(self, animate: bool) -> None:
        """Show the empty state; with animation it rises 14 px into place while its text fades in (220 ms)."""
        if self._empty_tween:  # replace a running animation
            self._empty_tween.cancel()  # stop it
        ground = resolve('surface')  # colour the text fades in from
        self.list.grid_remove()  # no scroll bar over an empty state
        self.empty.place(relx=0.5, rely=0.45, anchor='center', y=14 if animate else 0)  # start slightly low

        def step(t: float) -> None:  # one frame
            self.empty.place(relx=0.5, rely=0.45, anchor='center', y=round(lerp(14, 0, t)))  # rise (place keeps DPI scaling)
            self.empty_title.configure(text_color=lerp_color(ground, resolve('text'), t))  # fade the heading in
            self.empty_text.configure(text_color=lerp_color(ground, resolve('text_muted'), t))  # fade the text in

        def done() -> None:  # settle on the theme-aware colours
            self.empty_title.configure(text_color=pair('text'))  # tuple follows later appearance changes
            self.empty_text.configure(text_color=pair('text_muted'))  # same

        if animate:  # animated entrance
            self._empty_tween = Tween(self, 220, step, done, ease=ease_out).start()  # rise and fade
        else:  # static
            done()  # normal colours

    # ------------------------------------------------------------------ progress and controls
    def _set_progress(self, value: float, animate: bool = True) -> None:
        """Move the progress bar to `value` (0..1), easing there in 220 ms."""
        if self._progress_tween:  # a move is running
            self._progress_tween.cancel()  # replace it
        start = self._progress  # where the bar is now
        self._progress = value  # where it is going

        def step(t: float) -> None:  # one frame
            self.bar.set(lerp(start, value, t))  # interpolate

        if animate:  # eased move
            self._progress_tween = Tween(self, 220, step, ease=ease_out).start()  # glide
        else:  # jump
            step(1.0)  # final value

    def _refresh_controls(self) -> None:
        """Enable or disable buttons and write the summary line."""
        count = len(self.files)  # listed files
        self.convert_btn.set_enabled(count > 0 and not self.busy)  # nothing to convert when empty or running
        self.clear_btn.configure(state='normal' if count > 0 and not self.busy else 'disabled')  # nothing to clear
        if not self.busy:  # idle text
            self.summary.configure(text=f'{plural(count, "file")} ready' if count else 'No files added')  # state in words

    # ------------------------------------------------------------------ conversion
    def convert_all(self) -> None:
        """Start the batch in a worker thread."""
        if self.busy or not self.files:  # nothing to do
            return  # ignore double clicks and empty lists
        self.busy = True  # lock the list
        self.convert_btn.configure(text='Converting')  # visible state
        self._refresh_controls()  # disable buttons
        self._set_progress(0.0, animate=False)  # restart the bar
        for row in self.rows.values():  # reset every row
            row.icon.set_state('queued', animate=False)  # waiting glyph
            row.status.configure(text=STATUS_WORD['queued'])  # waiting word
        jobs = [(src, root) for src, root in self.files.items()]  # snapshot of the work
        args = (jobs, self.app.snapshot_options(), self.app.out_dir)  # everything the worker needs
        threading.Thread(target=self._worker, args=args, daemon=True).start()  # run off the main thread

    def _worker(self, jobs: List[Tuple[Path, Path]], opts, out_dir: Optional[Path]) -> None:
        """(worker thread) Convert each file and report through the app's mailbox."""
        counts = {'converted': 0, 'skipped': 0, 'failed': 0}  # totals for the summary
        for index, (src, root) in enumerate(jobs, start=1):  # one file at a time
            dst = target_path(src, root, out_dir)  # where the .md goes
            self.app.events.put(('row', src, 'busy', ''))  # status: working
            try:  # one bad file must not stop the batch
                if dst.resolve() == src.resolve():  # the input is already a .md file
                    status = 'skipped'  # never overwrite the source
                else:  # normal case
                    status = convert_file(src, dst, opts)  # 'converted' or 'skipped' (exists)
                detail = str(dst)  # shown under the name
            except (OSError, UnicodeError) as exc:  # unreadable file or wrong encoding
                status, detail = 'failed', friendly_error(exc)  # report the reason in plain words
            counts[status] += 1  # statistics
            self.app.events.put(('row', src, status, detail))  # update the row
            self.app.events.put(('progress', index / len(jobs), index, len(jobs)))  # advance the bar
        self.app.events.put(('done', counts))  # tell the window we finished

    def on_row(self, src: Path, status: str, detail: str) -> None:
        """(main thread) Update one row from a worker message."""
        row = self.rows.get(src)  # the row may have been removed meanwhile
        if row is None:  # gone
            return  # nothing to update
        row.icon.set_state(ICON_FOR[status], animate=True)  # glyph (outcomes draw themselves)
        row.status.configure(text=STATUS_WORD[status])  # word
        if status == 'converted':  # success: say where the file went
            self._last_output = Path(detail).parent  # remembered for Settings > Open the folder after a batch
            row.detail.configure(text=f'Saved as {shorten_middle(detail, 60)}', text_color=pair('text_muted'))  # path
        elif status == 'skipped':  # nothing written
            same = Path(detail) == src  # the source itself is the target
            row.detail.configure(text='This file is already Markdown.' if same else 'A .md file already exists. Turn on Overwrite to replace it.',
                                 text_color=pair('text_muted'))  # reason
        elif status == 'failed':  # error: show the reason in the error colour (with the failed icon and the word, never colour alone)
            row.detail.configure(text=shorten_middle(detail, 70), text_color=pair('error'))  # reason

    def on_progress(self, value: float, index: int, total: int) -> None:
        """(main thread) Progress message."""
        self._set_progress(value)  # eased bar
        self.summary.configure(text=f'Converting {index} of {total}')  # words

    def on_done(self, counts: dict) -> None:
        """(main thread) The batch finished: unlock, summarise, celebrate lightly."""
        self.busy = False  # unlock
        self.convert_btn.configure(text='Convert all')  # normal label
        self._refresh_controls()  # buttons back
        parts = [f"{counts['converted']} converted"]  # always shown
        if counts['skipped']:  # only when relevant
            parts.append(f"{counts['skipped']} skipped")  # skipped files
        if counts['failed']:  # only when relevant
            parts.append(f"{counts['failed']} failed")  # failed files
        self.summary.configure(text=', '.join(parts))  # state in words
        kind = 'error' if counts['failed'] else 'warning' if counts['skipped'] and not counts['converted'] else 'success'  # toast kind
        self.app.toast('Finished: ' + ', '.join(parts) + '.', kind)  # summary toast
        if kind == 'success':  # something to celebrate
            burst(self.app, self.convert_btn)  # subtle particles around the primary button
        if self.app.settings.get('open_folder_after_batch') and counts['converted'] and self._last_output:  # convenience setting
            open_folder(self._last_output)  # show the results in the file manager
