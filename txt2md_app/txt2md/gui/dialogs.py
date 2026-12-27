"""Confirm popup: a centred card with a warning icon, a title, an explanation, and Cancel and Confirm buttons."""

import customtkinter as ctk  # card and label widgets

from .indicators import StatusIcon  # warning icon that draws itself
from .motion import Tween, ease_out  # entrance animation
from .theme import RADIUS, pair, space  # tokens
from .widgets import Button  # focusable buttons

WIDTH = 440  # card width in px
HEIGHT = 236  # card height in px (title, two or three lines of text, buttons)


class ConfirmDialog(ctk.CTkFrame):
    """Modal card placed over the window. Cancel is focused first, so pressing Enter by reflex never destroys anything.

    Closing: Cancel, Esc, or a click outside the card cancel; Confirm runs `on_confirm` once and closes.
    """

    def __init__(self, root, fonts, title: str, message: str, on_confirm, confirm_text: str = 'Confirm',
                 cancel_text: str = 'Cancel', destructive: bool = True, on_close=None) -> None:
        self.shadow = ctk.CTkFrame(root, width=WIDTH + 8, height=HEIGHT + 8, corner_radius=RADIUS['surface'] + 4,
                                   fg_color=pair('border'))  # offset slab behind the card: a flat, hue-tinted elevation
        super().__init__(root, width=WIDTH, height=HEIGHT, corner_radius=RADIUS['surface'], fg_color=pair('raised'),
                         border_width=1, border_color=pair('border_strong'))  # the card itself
        self.root = root  # the window that hosts the dialog
        self._on_confirm = on_confirm  # runs after Confirm
        self._on_close = on_close  # tells the application that the dialog is gone
        self._closed = False  # guards against double closing
        self._previous_grab = root.grab_current()  # a drawer may already hold the grab; it gets it back afterwards
        self.grid_propagate(False)  # keep the fixed card size
        self.columnconfigure(1, weight=1)  # the title takes the free width next to the icon
        pad = space('5')  # 24 px inner padding
        self.icon = StatusIcon(self, size=28, bg_role='raised')  # warning glyph
        self.icon.grid(row=0, column=0, padx=(pad, space('3')), pady=(pad, 0), sticky='w')  # top left
        self.title = ctk.CTkLabel(self, text=title, font=fonts.heading, text_color=pair('text'), anchor='w', justify='left',
                                  wraplength=WIDTH - 2 * pad - 28 - space('3'))  # question
        self.title.grid(row=0, column=1, padx=(0, pad), pady=(pad, 0), sticky='w')  # beside the icon
        self.message = ctk.CTkLabel(self, text=message, font=fonts.body, text_color=pair('text_muted'), anchor='nw', justify='left',
                                    wraplength=WIDTH - 2 * pad)  # consequence in plain words
        self.message.grid(row=1, column=0, columnspan=2, padx=pad, pady=(space('3'), 0), sticky='nw')  # under the title
        self.rowconfigure(1, weight=1)  # the message area absorbs spare height
        bar = ctk.CTkFrame(self, fg_color='transparent')  # holds the two buttons
        bar.grid(row=2, column=0, columnspan=2, padx=pad, pady=pad, sticky='e')  # bottom right
        self.cancel_btn = Button(bar, text=cancel_text, command=self.cancel, width=112)  # the safe choice
        self.cancel_btn.grid(row=0, column=0, padx=(0, space('2')))  # left of Confirm
        self.confirm_btn = Button(bar, text=confirm_text, command=self.confirm, variant='danger' if destructive else 'primary', width=112)  # the action
        self.confirm_btn.grid(row=0, column=1)  # right
        for button, other in ((self.cancel_btn, self.confirm_btn), (self.confirm_btn, self.cancel_btn)):  # keyboard focus stays inside the card
            for sequence in ('<Tab>', '<Shift-Tab>', '<ISO_Left_Tab>'):  # forward and backward traversal (the last one is X11's Shift+Tab)
                button.bind(sequence, lambda _e, o=other: (o._text_label.focus_set(), 'break')[1], add='+')  # jump to the other button
        self._escape_id = root.bind('<Escape>', lambda _e: self.cancel(), add='+')  # Esc cancels
        self._click_id = root.bind('<Button-1>', self._outside_click, add='+')  # a click outside the card cancels
        self._show()  # appear

    def _show(self) -> None:
        """Place the card, rise 16 px into position in 180 ms, grab input, and focus Cancel."""
        def step(t: float) -> None:  # one frame
            offset = round(16 * (1 - t))  # starts lower and settles
            self.shadow.place(relx=0.5, rely=0.5, anchor='center', y=offset + 6)  # slab sits a little lower than the card
            self.place(relx=0.5, rely=0.5, anchor='center', y=offset)  # card
            self.shadow.lift()  # slab above the page
            self.lift()  # card above the slab

        Tween(self, 180, step, ease=ease_out).start()  # slow-out arrival
        self.icon.set_state('warning', animate=True)  # the triangle draws itself
        self.update_idletasks()  # the card must be viewable before it can take a grab
        self.grab_set()  # all pointer input goes to the card: the page behind cannot be clicked
        self.cancel_btn._text_label.focus_set()  # safe default

    def _outside_click(self, event) -> None:
        """Cancel when the click landed outside the card."""
        x, y = event.x_root - self.winfo_rootx(), event.y_root - self.winfo_rooty()  # position relative to the card
        if not (0 <= x < self.winfo_width() and 0 <= y < self.winfo_height()):  # outside the rectangle
            self.cancel()  # treat as Cancel

    def cancel(self) -> None:
        """Close without doing anything."""
        self._close(False)  # not confirmed

    def confirm(self) -> None:
        """Close and run the confirmed action."""
        self._close(True)  # confirmed

    def _close(self, confirmed: bool) -> None:
        """Release the grab, remove the card, give the grab back to a drawer if one was open, then run the action."""
        if self._closed:  # a second event arrived while closing
            return  # ignore it
        self._closed = True  # no more closing
        self.root.unbind('<Escape>', self._escape_id)  # stop listening for Esc
        self.root.unbind('<Button-1>', self._click_id)  # stop listening for clicks
        self.grab_release()  # input goes back to the window
        self.icon._stop()  # stop any running animation
        previous = self._previous_grab  # a drawer that was open before
        self.shadow.destroy()  # remove the slab
        self.destroy()  # remove the card
        if previous is not None:  # restore the drawer's grab
            try:  # the drawer may have been closed meanwhile
                previous.grab_set()  # modal again
            except Exception:  # widget gone
                pass  # nothing to restore
        if self._on_close:  # tell the application
            self._on_close()  # it forgets the dialog
        if confirmed:  # the person agreed
            self._on_confirm()  # do the work (after the card is gone, so it can open another dialog or toast)
