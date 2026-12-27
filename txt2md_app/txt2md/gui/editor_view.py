"""Editor page: plain text on the left; Markdown on the right as source, formatted, or free to edit; statistics underneath."""

import re  # counts heading lines
import threading  # conversions run off the main thread so typing never stalls
import time  # conversion timing and the odometer's "not while typing" rule
from pathlib import Path  # file paths
from tkinter import filedialog  # native open and save dialogs

import customtkinter as ctk  # widgets

from ..core.convert import convert_text  # the conversion engine
from ..core.textio import read_text  # encoding-aware file reading
from .highlight import apply_colours  # syntax colours for the source view
from .indicators import Odometer  # rolling statistics numbers
from .mdrender import MarkdownView  # formatted (rendered) view
from .samples import SAMPLE  # starter text
from .theme import RADIUS, SIZE, pair, resolve, space  # tokens
from .util import noun  # singular or plural unit words
from .widgets import Button, Segmented, SelectionToolbar, ToggleButton  # interactive widgets

DEBOUNCE_MS = 150  # wait after the last keystroke before converting (feedback stays well under 400 ms)
ODOMETER_QUIET_S = 1.2  # numbers only roll when the previous change is older than this (no rolling while typing)


class EditorView(ctk.CTkFrame):
    """Owns the two panes and the live-preview pipeline (debounce, worker thread, result handling).

    The Markdown pane has two independent choices: the view (Source or Formatted) and Edit (typing directly into the source).
    Once the person has edited the Markdown by hand, automatic conversion no longer overwrites it; Reconvert brings it back.
    """

    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color='transparent')  # same surface as the window
        self.app = app  # access to fonts, options, toasts and the worker mailbox
        self.current_name = 'pasted.txt'  # name used for front matter and the default save name
        self.last_markdown = ''  # the Markdown that Copy, Save and the statistics use (converted text, or the person's edits)
        self.generation = 0  # id of the newest preview request; older results are ignored
        self.view_mode = 'source'  # 'source' or 'formatted'
        self.editing = False  # True while the Markdown pane accepts typing
        self.md_edited = False  # True once the person changed the Markdown by hand (automatic conversion is then paused)
        self._warned_stale = False  # the "your edits are kept" message is shown once per editing session
        self._preview_job = None  # pending debounce timer of the conversion
        self._edit_job = None  # pending debounce timer after a hand edit
        self._last_stats_change = 0.0  # time of the last statistics update (for the odometer rule)
        self.columnconfigure((0, 1), weight=1, uniform='panes')  # two equal columns
        self.rowconfigure(2, weight=1)  # the panes take the free height
        self._build_toolbar()  # row 0
        self._build_headers()  # row 1
        self._build_panes()  # row 2
        self.view_header.lift(self.input_box)  # keyboard order: plain text pane first, then the Markdown pane's controls
        self._build_footer()  # row 3
        self.set_wrap(app.settings.get('wrap_lines'))  # stored wrapping choice
        if app.settings.get('start_view') == 'Formatted':  # the person prefers to start with the rendered result
            self.view_mode = 'formatted'  # first draw uses it
            self.view_switch.set_value('Formatted')  # the control agrees
        self.input_box.insert('1.0', SAMPLE)  # start with the sample text
        self._after_edit()  # hints and first conversion

    # ------------------------------------------------------------------ layout
    def _build_toolbar(self) -> None:
        """Actions above the panes: file actions on the left, output actions on the right."""
        bar = ctk.CTkFrame(self, fg_color='transparent')  # holds both groups
        bar.grid(row=0, column=0, columnspan=2, sticky='ew', pady=(space('4'), space('3')))  # full width
        bar.columnconfigure(2, weight=1)  # spacer pushes the right group to the edge
        Button(bar, text='Open file', command=self.open_dialog).grid(row=0, column=0, padx=(0, space('2')))  # choose a .txt
        self.clear_btn = Button(bar, text='Clear', command=self.ask_clear)  # one press opens the Confirm and Cancel popup
        self.clear_btn.grid(row=0, column=1)  # next to Open
        self.reconvert_btn = Button(bar, text='Reconvert', command=self.ask_reconvert)  # replaces hand-edited Markdown, so it asks first
        self.reconvert_btn.grid(row=0, column=3, padx=(0, space('2')))  # right group
        self.reconvert_btn.configure(state='disabled')  # nothing to replace until the Markdown has been edited
        self.copy_btn = Button(bar, text='Copy Markdown', command=self.copy_markdown)  # clipboard
        self.copy_btn.grid(row=0, column=4, padx=(0, space('2')))  # right group
        self.save_btn = Button(bar, text='Save as .md', command=self.save_markdown, variant='primary')  # the primary action of this page
        self.save_btn.grid(row=0, column=5)  # far right

    def _build_headers(self) -> None:
        """Titles above the panes; the Markdown title carries the view switch and the Edit toggle."""
        left = ctk.CTkFrame(self, fg_color='transparent', height=SIZE['hit'])  # header of the plain-text pane
        left.grid(row=1, column=0, sticky='ew', padx=(0, space('2')))  # above the left pane
        left.grid_propagate(False)  # keep the 44 px height so both headers line up
        left.rowconfigure(0, weight=1)  # label centred vertically
        ctk.CTkLabel(left, text='Plain text', font=self.app.fonts.lead, text_color=pair('text'), anchor='w').grid(row=0, column=0, sticky='w')  # title
        self.view_header = ctk.CTkFrame(self, fg_color='transparent', height=SIZE['hit'])  # header of the Markdown pane
        self.view_header.grid(row=1, column=1, sticky='ew', padx=(space('2'), 0))  # above the right pane
        self.view_header.grid_propagate(False)  # same fixed height
        self.view_header.columnconfigure(0, weight=1)  # the title takes the free width
        self.view_header.rowconfigure(0, weight=1)  # controls centred vertically
        self.md_title = ctk.CTkLabel(self.view_header, text='Markdown', font=self.app.fonts.lead, text_color=pair('text'), anchor='w')  # title
        self.md_title.grid(row=0, column=0, sticky='w')  # left
        self.view_switch = Segmented(self.view_header, ['Source', 'Formatted'], 'Source', self.set_view_option, button_width=92)  # view choice
        self.view_switch.grid(row=0, column=1, padx=(space('2'), space('2')))  # middle
        self.edit_btn = ToggleButton(self.view_header, text='Edit', on_toggle=self.set_editing, width=72)  # free editing of the Markdown
        self.edit_btn.grid(row=0, column=2)  # right

    def _make_pane(self, column: int, **options) -> ctk.CTkTextbox:
        """One text pane with token colours, outline and selection colours."""
        box = ctk.CTkTextbox(self, font=self.app.fonts.mono, wrap='word', fg_color=pair('raised'), text_color=pair('text'),  # raised field
                             border_width=1, border_color=pair('border_strong'), corner_radius=RADIUS['surface'],  # outline for the 3:1 boundary
                             border_spacing=space('3'), scrollbar_button_color=pair('border_strong'),  # inner padding and scroll bar
                             scrollbar_button_hover_color=pair('text_muted'), **options)  # scroll bar hover, extra Tk options
        box.grid(row=2, column=column, sticky='nsew', padx=(0, space('2')) if column == 0 else (space('2'), 0))  # 16 px gutter between panes
        return box  # ready to use

    def _build_panes(self) -> None:
        """Input and output panes with their empty-state hints and floating selection toolbars."""
        self.input_box = self._make_pane(0)  # left pane
        self.output_box = self._make_pane(1, undo=True)  # right pane; undo lets Ctrl+Z take back hand edits
        self.output_box.configure(state='disabled')  # read-only until Edit is switched on
        self.md = MarkdownView(self.output_box._textbox, self.app.fonts)  # renderer of the formatted view
        self.input_hint = ctk.CTkLabel(self.input_box, text='Paste text here, or use Open file.', font=self.app.fonts.body,
                                       text_color=pair('text_muted'), fg_color='transparent', anchor='w')  # invitation shown while empty
        self.output_hint = ctk.CTkLabel(self.output_box, text='The Markdown appears here as you type.', font=self.app.fonts.body,
                                        text_color=pair('text_muted'), fg_color='transparent', anchor='w')  # shown while there is no output
        self.input_hint.bind('<Button-1>', lambda _e: self.input_box.focus_set())  # clicking the hint still focuses the text
        self.output_hint.bind('<Button-1>', lambda _e: self.output_box.focus_set() if self.editing else None)  # same for the output pane while editing
        self.input_box._textbox.bind('<<Modified>>', self._on_modified, add='+')  # fires on every edit, paste, undo and programmatic change
        self.output_box._textbox.bind('<<Modified>>', self._on_output_modified, add='+')  # hand edits of the Markdown
        self.input_bar = SelectionToolbar(self.input_box, [('Copy', lambda: self._copy_selection(self.input_box, self.input_bar))])  # floating copy
        self.output_bar = SelectionToolbar(self.output_box, [('Copy', lambda: self._copy_selection(self.output_box, self.output_bar))])  # floating copy
        self.recolor()  # selection and insertion colours

    def _build_footer(self) -> None:
        """Statistics line: rolling numbers followed by their unit words."""
        foot = ctk.CTkFrame(self, fg_color='transparent')  # holds the four counters
        foot.grid(row=3, column=0, columnspan=2, sticky='w', pady=(space('3'), space('4')))  # under the panes
        self.counters = {}  # key -> (Odometer, unit label, unit word)
        for i, (key, unit) in enumerate([('lines', 'line'), ('headings', 'heading'), ('words', 'word'), ('ms', 'ms')]):  # four statistics
            meter = Odometer(foot, family=self.app.fonts.mono_family, size_px=14, color_role='text', bg_role='surface')  # number
            meter.grid(row=0, column=i * 2, padx=(0 if i == 0 else space('5'), space('1')))  # number cell
            label = ctk.CTkLabel(foot, text=unit, font=self.app.fonts.body, text_color=pair('text_muted'))  # unit word
            label.grid(row=0, column=i * 2 + 1)  # unit cell
            self.counters[key] = (meter, label, unit)  # remember all three

    def recolor(self) -> None:
        """Re-apply colours that raw Tk options need (selection, caret, syntax tags, formatted view, counters) after an appearance change."""
        for box in (self.input_box, self.output_box):  # both panes
            box._textbox.configure(selectbackground=resolve('brand_tint'), selectforeground=resolve('text'),  # selected text colours
                                   inactiveselectbackground=resolve('brand_tint'), insertbackground=resolve('text'))  # caret colour
        if self.view_mode == 'formatted':  # the rendered view bakes colours into its tags
            self._show_markdown()  # draw it again with the new colours
        else:  # source view: only the syntax tags need new colours
            apply_colours(self.output_box._textbox, self.last_markdown, self._syntax_on())  # syntax colours of the new appearance
        for meter, _label, _unit in getattr(self, 'counters', {}).values():  # statistics numbers
            meter.recolor()  # new text and surface colours

    def _syntax_on(self) -> bool:
        """Settings > Editor > Color the Markdown source."""
        return bool(self.app.settings.get('syntax_colors'))  # stored switch

    def set_wrap(self, flag: bool) -> None:
        """Wrap long lines in both panes (True) or scroll sideways (False)."""
        for box in (self.input_box, self.output_box):  # both panes
            box.configure(wrap='word' if flag else 'none')  # Tk wrap mode

    def refresh_view(self) -> None:
        """Redraw the Markdown pane after a setting that changes how it looks (text size, syntax colours)."""
        self._show_markdown()  # redraw in the current view

    # ------------------------------------------------------------------ files and output actions
    def open_dialog(self) -> None:
        """Ask for a text file and load it."""
        path = filedialog.askopenfilename(title='Open a text file', filetypes=[('Text files', '*.txt *.text'), ('All files', '*.*')])  # native dialog
        if path:  # not cancelled
            self.load_file(Path(path))  # read and show it

    def load_file(self, path: Path) -> None:
        """Read `path` (encoding auto-detected) into the input pane; also used by the Batch page's Preview button."""
        try:  # the file may be unreadable
            text = read_text(path, self.app.snapshot_options().encoding)  # bytes to str; the encoding comes from Settings (None = detect)
        except (OSError, UnicodeError) as exc:  # permission problem or an encoding that cannot be read
            self.app.toast(f'Cannot read {path.name}: {exc}', 'error')  # tell the person and keep the current text
            return  # nothing changed
        self.current_name = path.name  # used for front matter and the default save name
        self.input_box.delete('1.0', 'end')  # remove the previous text
        self.input_box.insert('1.0', text)  # show the file content
        self.app.show_tab('Editor')  # make sure this page is visible
        self._after_edit()  # convert it

    def ask_clear(self) -> None:
        """Clear button: ask first (unless Settings turned the question off); an empty pane just says so."""
        if not self.input_box.get('1.0', 'end-1c').strip():  # nothing to lose
            self.app.toast('There is no text to clear.', 'info', 2.5)  # say so instead of opening a pointless popup
            return  # done
        self.app.confirm('Clear the plain text?', 'This removes everything in the plain text pane. It cannot be undone.', self.clear_text)  # popup

    def clear_text(self) -> None:
        """Empty the input pane (runs after Confirm)."""
        self.input_box.delete('1.0', 'end')  # remove everything
        self.current_name = 'pasted.txt'  # forget the opened file name
        self._after_edit()  # output becomes empty too (unless the Markdown was edited by hand)
        self.app.toast('Text cleared.', 'info', 2.5)  # confirmation

    def copy_markdown(self) -> None:
        """Copy the whole Markdown (converted or hand-edited) to the clipboard."""
        self.app.clipboard_clear()  # drop the previous clipboard content
        self.app.clipboard_append(self.last_markdown)  # put the Markdown there
        self.app.toast('Markdown copied to the clipboard.', 'success')  # feedback with a drawn check mark

    def save_markdown(self) -> None:
        """Save the Markdown as a .md file chosen in a native dialog."""
        path = filedialog.asksaveasfilename(title='Save Markdown', defaultextension='.md',  # native dialog
                                            initialfile=Path(self.current_name).with_suffix('.md').name,  # default name from the source
                                            filetypes=[('Markdown', '*.md'), ('All files', '*.*')])  # file types
        if not path:  # cancelled
            return  # nothing to do
        try:  # the folder may be read-only
            with open(path, 'w', encoding='utf-8', newline=self.app.snapshot_options().newline) as fh:  # UTF-8 with the line endings chosen in Settings
                fh.write(self.last_markdown)  # write the Markdown
        except OSError as exc:  # disk full, permission denied, ...
            self.app.toast(f'Could not save {Path(path).name}: {exc}', 'error')  # explain
            return  # stop here
        self.app.toast(f'Saved {Path(path).name}.', 'success')  # feedback

    def _copy_selection(self, box: ctk.CTkTextbox, bar: SelectionToolbar) -> None:
        """Copy the selected text of a pane (button of the floating toolbar)."""
        try:  # no selection raises TclError
            text = box._textbox.get('sel.first', 'sel.last')  # selected text
        except Exception:  # selection vanished
            return  # nothing to copy
        self.app.clipboard_clear()  # drop the previous clipboard content
        self.app.clipboard_append(text)  # put the selection there
        bar.hide()  # the toolbar has done its job
        self.app.toast('Selection copied.', 'success', 2.5)  # feedback

    # ------------------------------------------------------------------ view and edit modes
    def set_view_option(self, option: str) -> None:
        """Segmented control callback: Source or Formatted. Formatted is read-only, so it ends editing."""
        self.view_mode = 'formatted' if option == 'Formatted' else 'source'  # new view
        if self.view_mode == 'formatted' and self.editing:  # a rendered view cannot be typed into
            self.editing = False  # leave editing
            self.edit_btn.set_active(False)  # button shows it is off (edits stay in the text)
        self._show_markdown()  # redraw the pane in the new view
        self._update_output_hint()  # the hint wording depends on the mode

    def toggle_view(self) -> None:
        """Keyboard shortcut: switch between Source and Formatted."""
        self.view_switch.select('Formatted' if self.view_mode == 'source' else 'Source')  # runs set_view_option through the control

    def set_editing(self, flag: bool) -> None:
        """Turn free editing of the Markdown on or off (the Edit button, Ctrl+E). Editing always happens in the Source view."""
        if flag and self.view_mode == 'formatted':  # typing needs the source text
            self.view_mode = 'source'  # switch view first
            self.view_switch.set_value('Source')  # the control follows
        self.editing = flag  # new mode
        self.edit_btn.set_active(flag)  # button look follows (also when called from the shortcut)
        self._show_markdown()  # redraw: sets the pane writable or read-only
        self._update_output_hint()  # "Type Markdown here." while editing an empty pane
        if flag:  # hand the keyboard to the pane
            self.output_box.focus_set()  # the caret is ready

    def toggle_edit(self) -> None:
        """Keyboard shortcut: Edit on or off."""
        self.set_editing(not self.editing)  # flip

    def _show_markdown(self) -> None:
        """Draw `last_markdown` in the output pane according to the view and editing state."""
        box = self.output_box  # the CTkTextbox
        text = box._textbox  # the underlying tk.Text
        box.configure(state='normal')  # unlock for writing
        if self.view_mode == 'formatted':  # rendered view
            box.configure(font=self.app.fonts.prose)  # reading font
            self.md.render(self.last_markdown)  # headings, lists, tables, links
        else:  # source view
            self.md.clear()  # remove the tags of the rendered view
            box.configure(font=self.app.fonts.mono)  # editor font
            text.delete('1.0', 'end')  # remove the old content
            text.insert('1.0', self.last_markdown)  # insert the Markdown source
            apply_colours(text, self.last_markdown, self._syntax_on())  # syntax colours (unless Settings turned them off)
        text.edit_reset()  # drawing is not part of the undo history
        text.edit_modified(False)  # and not an edit by the person
        box.configure(state='normal' if self.editing else 'disabled')  # writable only while editing

    def _on_output_modified(self, _event=None) -> None:
        """Tk reports a change of the Markdown pane; only typing while editing counts as a hand edit."""
        text = self.output_box._textbox  # the tk.Text
        if not text.edit_modified():  # the flag is set by every change
            return  # nothing changed
        text.edit_modified(False)  # reset it so the next change fires again
        if not self.editing:  # programmatic drawing, not typing
            return  # ignore it
        content = text.get('1.0', 'end-1c')  # what is in the pane now
        if content == self.last_markdown:  # no real difference (for example the event of an earlier redraw)
            return  # ignore it
        self.last_markdown = content  # Copy, Save and the statistics now use the edited text
        self.md_edited = True  # automatic conversion must not overwrite it any more
        if self._edit_job is not None:  # restart the debounce timer
            self.after_cancel(self._edit_job)  # cancel the old one
        self._edit_job = self.after(DEBOUNCE_MS, self._after_hand_edit)  # refresh colours and numbers after a short pause

    def _after_hand_edit(self) -> None:
        """Refresh colours, statistics and buttons after the person stopped typing in the Markdown pane."""
        self._edit_job = None  # the timer has fired
        apply_colours(self.output_box._textbox, self.last_markdown, self._syntax_on())  # syntax colours follow the edits
        self._after_output_change(None)  # statistics (the conversion time stays as it was), hints and buttons

    def ask_reconvert(self) -> None:
        """Reconvert button: ask first, because the hand edits cannot be brought back."""
        self.app.confirm('Replace your Markdown edits?', 'The Markdown pane will show the converted text again. Your hand edits are lost.', self.reconvert)  # popup

    def reconvert(self) -> None:
        """Throw away hand edits and convert the plain text again (runs after Confirm)."""
        self.md_edited = False  # automatic conversion is allowed again
        self._warned_stale = False  # the next edit session may warn again
        if self.editing:  # leave editing so the fresh result is not typed over
            self.set_editing(False)  # pane becomes read-only
        self._start_preview()  # convert right now, without waiting for the debounce
        self.app.toast('Markdown replaced with the converted text.', 'success', 3)  # confirmation

    def _note_stale(self) -> None:
        """Explain once that the plain text changed but the hand-edited Markdown was kept."""
        if not self._warned_stale:  # only once per editing session
            self._warned_stale = True  # remember
            self.app.toast('Your Markdown edits are kept. Use Reconvert to convert the plain text again.', 'info', 7)  # tells how to continue

    def _update_output_hint(self) -> None:
        """Show the invitation in an empty Markdown pane; its wording depends on whether the pane accepts typing."""
        if self.last_markdown.strip():  # there is content
            self.output_hint.place_forget()  # hide the invitation
            return  # done
        self.output_hint.configure(text='Type Markdown here.' if self.editing else 'The Markdown appears here as you type.')  # wording
        self.output_hint.place(x=space('4'), y=space('4'))  # same spot where text would start

    def _after_output_change(self, seconds) -> None:
        """Everything that follows a change of the Markdown: hints, buttons, title and statistics."""
        has_text = bool(self.last_markdown.strip())  # anything to copy or save?
        self.copy_btn.set_enabled(has_text)  # nothing to copy when empty
        self.save_btn.set_enabled(has_text)  # nothing to save when empty
        self.reconvert_btn.configure(state='normal' if self.md_edited else 'disabled')  # only useful after hand edits
        self.md_title.configure(text='Markdown (edited)' if self.md_edited else 'Markdown')  # state in words
        self._update_output_hint()  # invitation visibility
        self._update_stats(self.last_markdown, seconds)  # numbers under the panes

    # ------------------------------------------------------------------ live preview
    def _on_modified(self, _event=None) -> None:
        """Tk reports a change of the input text (typing, paste, programmatic edits)."""
        if self.input_box._textbox.edit_modified():  # the flag is set by every change
            self.input_box._textbox.edit_modified(False)  # reset it so the next change fires again
            self._after_edit()  # refresh hints and schedule a conversion

    def _after_edit(self) -> None:
        """Update the empty-state hint and restart the debounce timer."""
        empty = not self.input_box.get('1.0', 'end-1c').strip()  # is the input blank?
        if empty:  # show the invitation
            self.input_hint.place(x=space('4'), y=space('4'))  # same spot where text would start
        else:  # hide it
            self.input_hint.place_forget()  # unmap
        self.schedule_preview()  # convert after a short pause

    def schedule_preview(self) -> None:
        """Debounce: wait DEBOUNCE_MS after the last change before converting."""
        if self._preview_job is not None:  # a conversion is already scheduled
            self.after_cancel(self._preview_job)  # restart the countdown
        self._preview_job = self.after(DEBOUNCE_MS, self._start_preview)  # run when the person pauses

    def _start_preview(self) -> None:
        """Launch a worker thread converting the current input text."""
        if self._preview_job is not None:  # a timer is pending (Reconvert calls this directly)
            self.after_cancel(self._preview_job)  # the immediate run replaces it
        self._preview_job = None  # no timer is pending now
        self.generation += 1  # a newer request invalidates older ones
        text = self.input_box.get('1.0', 'end-1c')  # current input without Tk's trailing newline
        args = (self.generation, text, self.current_name, self.app.snapshot_options())  # everything the worker needs
        threading.Thread(target=self._worker, args=args, daemon=True).start()  # daemon: ends with the window

    def _worker(self, gen: int, text: str, name: str, opts) -> None:
        """(worker thread) Convert and mail the result to the window through the app's queue."""
        started = time.perf_counter()  # for the timing display
        try:  # a thread must never die silently
            markdown = convert_text(text, name, opts)  # the conversion
        except Exception as exc:  # report any unexpected problem
            self.app.events.put(('preview_error', gen, str(exc)))  # mailbox message
            return  # nothing more to do
        self.app.events.put(('preview', gen, markdown, time.perf_counter() - started))  # success message

    def on_preview(self, gen: int, markdown: str, seconds: float) -> None:
        """(main thread) Show a finished conversion, unless a newer request exists or the Markdown was edited by hand."""
        if gen != self.generation:  # outdated result
            return  # ignore it
        if self.md_edited:  # the person's own Markdown wins over the automatic result
            self._note_stale()  # say so once
            return  # keep the edits
        self.last_markdown = markdown  # needed by Copy, Save, the views and the statistics
        self._show_markdown()  # draw it in the current view
        self._after_output_change(seconds)  # hints, buttons, statistics

    def on_preview_error(self, gen: int, message: str) -> None:
        """(main thread) The converter crashed on this text."""
        if gen == self.generation:  # only the newest request matters
            self.app.toast(f'Conversion error: {message}', 'error')  # tell the person

    def _update_stats(self, markdown: str, seconds) -> None:
        """Set the counters; they roll only when the previous update is older than 1.2 s (never while typing).

        `seconds` is the conversion time; None (hand edits) leaves the milliseconds counter as it was.
        """
        headings = len(re.findall(r'^#{1,6} ', markdown, re.M))  # heading lines
        values = {'lines': markdown.count('\n'), 'headings': headings, 'words': len(markdown.split())}  # numbers from the text
        if seconds is not None:  # a real conversion happened
            values['ms'] = round(seconds * 1000)  # its duration
        now = time.monotonic()  # current time
        animate = self._last_stats_change > 0 and (now - self._last_stats_change) > ODOMETER_QUIET_S  # roll only after a pause
        self._last_stats_change = now  # remember for the next update
        for key, (meter, label, unit) in self.counters.items():  # each counter
            if key not in values:  # nothing new for this counter
                continue  # leave it
            meter.set(values[key], animate=animate)  # new number
            if unit != 'ms':  # 'ms' has no plural
                label.configure(text=noun(values[key], unit))  # 1 line, 2 lines
