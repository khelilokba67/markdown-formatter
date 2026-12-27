"""Feedback effects: stacked toasts, a completion burst, and the text decode used for changing labels."""

import math  # angles of the burst particles and the shake curve
import random  # scrambled characters of the decode effect and burst jitter
import time  # toast expiry
import tkinter as tk  # raw frames for particles

import customtkinter as ctk  # toast frame and label

from .indicators import StatusIcon  # animated status glyph inside a toast
from .motion import Tween, ease_in_out, ease_out, lerp, lerp_color, reduced_motion  # animation helpers
from .theme import RADIUS, SIZE, pair, resolve, space, ui_scale  # tokens
from .widgets import Button  # focusable close button

KIND_TO_ICON = {'success': 'success', 'error': 'failed', 'warning': 'skipped', 'info': 'info'}  # toast kind to icon state
MAX_TOASTS = 5  # older toasts are dropped beyond this
VISIBLE_IN_PILE = 3  # how many layers show while the pile is compressed


class Toast(ctk.CTkFrame):
    """One message card: status icon, text, and a close button."""

    def __init__(self, master, fonts, message: str, kind: str, on_close) -> None:
        super().__init__(master, width=SIZE['toast_w'], height=SIZE['toast_h'], corner_radius=RADIUS['control'],
                         fg_color=pair('raised'), border_width=1, border_color=pair('border_strong'))  # raised card with an outline
        self.kind = kind  # success, error, warning, info
        self.grid_propagate(False)  # keep the fixed card size
        self.columnconfigure(1, weight=1)  # the message takes the free width
        self.icon = StatusIcon(self, size=20, bg_role='raised')  # status glyph (words and icons, never colour alone)
        self.icon.grid(row=0, column=0, padx=(space('4'), space('3')))  # left cell
        self.label = ctk.CTkLabel(self, text=message, font=fonts.body, text_color=pair('text'), anchor='w', justify='left',
                                  wraplength=SIZE['toast_w'] - 2 * space('4') - 20 - space('3') - SIZE['hit'] - 8)  # wraps inside the card
        self.label.grid(row=0, column=1, sticky='w')  # message cell
        self.close = Button(self, text='Close', variant='ghost', command=on_close, width=SIZE['hit'] + 14, height=SIZE['hit'])  # 44 px target
        self.close.grid(row=0, column=2, padx=(0, 6))  # right cell
        self.expires = 0.0  # time when the toast dismisses itself
        self.rank_xyw = (0, 0, SIZE['toast_w'])  # last layout (x offset, y offset, width) in logical px


class ToastHost:
    """Shows toasts top-right (clear of the footer actions) as a compressed pile; hovering spreads it into a readable list."""

    def __init__(self, root, fonts) -> None:
        self.root = root  # the window the toasts float above
        self.fonts = fonts  # fonts for the cards
        self.toasts = []  # oldest first, newest last
        self.expanded = False  # True while the pile is spread out
        self._collapse_job = None  # pending collapse after the pointer left
        self._tween = None  # running layout animation
        self._ticker = None  # expiry loop

    def show(self, message: str, kind: str = 'info', seconds: float = 4.5) -> None:
        """Add a toast. Errors stay longer and shake once; success draws its check mark."""
        toast = Toast(self.root, self.fonts, message, kind, on_close=lambda: None)  # card (close handler set below)
        toast.close.configure(command=lambda t=toast: self.dismiss(t))  # now that the card exists
        toast.expires = time.monotonic() + (max(seconds, 8.0) if kind == 'error' else seconds)  # errors linger
        self.toasts.append(toast)  # newest last
        while len(self.toasts) > MAX_TOASTS:  # keep the pile small
            self.dismiss(self.toasts[0], animate=False)  # drop the oldest
        for widget in (toast, toast.label, toast.icon, toast.close):  # hover anywhere on the card keeps the pile open
            widget.bind('<Enter>', self._pointer_changed, add='+')  # pointer entered
            widget.bind('<Leave>', self._pointer_changed, add='+')  # pointer left
        self._layout(animate=False, only=toast, entering=True)  # place the newcomer
        self._layout(animate=True)  # older ones slide back
        toast.icon.set_state(KIND_TO_ICON[kind], animate=True)  # success draws itself
        if kind == 'error':  # exaggerated feedback for errors
            self._shake(toast)  # short horizontal shake
        if self._ticker is None:  # start the expiry loop once
            self._ticker = self.root.after(200, self._expire)  # check every 200 ms

    def _target(self, rank: int) -> tuple:
        """(x inset from the right edge, y offset from the top, width) of a toast by rank (0 = newest) for the current pile state, in logical px."""
        w = SIZE['toast_w']  # full width
        if self.expanded:  # readable list: stacked downward with 8 px gaps
            return (space('4'), space('4') + rank * (SIZE['toast_h'] + space('2')), w)  # one row per toast
        return (space('4') + rank * 10, space('4') + rank * 8, w - rank * 20)  # compressed: each older layer peeks below, narrower

    def _apply(self, toast: Toast, x: float, y: float, w: float, rank: int) -> None:
        """Position one card (anchored to the window's top-right corner)."""
        toast.rank_xyw = (x, y, w)  # remember for animations
        if rank >= VISIBLE_IN_PILE and not self.expanded:  # deep layers stay hidden in the pile
            toast.place_forget()  # unmap
            return  # done
        toast.configure(width=max(1, int(w)))  # customtkinter takes the size through configure, not place
        toast.place(relx=1.0, rely=0.0, anchor='ne', x=-int(x), y=int(y))  # place scales logical px by itself
        toast.lift()  # newest ends on top because lifting runs oldest to newest

    def _layout(self, animate: bool, only: Toast = None, entering: bool = False) -> None:
        """Move every card to its slot, gliding there in 180 ms when animate is True."""
        count = len(self.toasts)  # pile size
        plan = [(t, count - 1 - i) for i, t in enumerate(self.toasts)]  # (toast, rank) with rank 0 newest
        if only is not None:  # first placement of a newcomer
            for toast, rank in plan:  # find it
                if toast is only:  # match
                    x, y, w = self._target(rank)  # its slot
                    self._apply(toast, x, y - (14 if entering and not reduced_motion() else 0), w, rank)  # starts slightly higher, then drops into place
            return  # done
        starts = {t: t.rank_xyw for t, _ in plan}  # where cards are now
        goals = {t: self._target(r) for t, r in plan}  # where they should be
        order = plan  # keep ranks for hiding decisions

        def step(p: float) -> None:  # one animation frame
            for toast, rank in order:  # every card
                sx, sy, sw = starts[toast]  # from
                gx, gy, gw = goals[toast]  # to
                self._apply(toast, lerp(sx, gx, p), lerp(sy, gy, p), lerp(sw, gw, p), rank)  # interpolate
            for toast, _ in order:  # lift oldest to newest so the newest card is on top
                toast.lift()  # stacking order

        if self._tween:  # a glide is running
            self._tween.cancel()  # replace it
        if animate:  # glide
            self._tween = Tween(self.root, 180, step, ease=ease_in_out).start()  # smooth move
        else:  # snap
            step(1.0)  # final positions

    def _shake(self, toast: Toast) -> None:
        """Damped horizontal shake that signals an error (320 ms, follow-through settles at rest)."""
        def step(t: float) -> None:  # one frame
            dx = 9 * math.sin(t * 3 * 2 * math.pi) * (1 - t)  # three swings, shrinking to zero
            x, y, w = toast.rank_xyw  # resting slot
            toast.place(relx=1.0, rely=0.0, anchor='ne', x=-int(x + dx), y=int(y))  # shift sideways (place keeps DPI scaling)
        Tween(self.root, 320, step, ease=lambda t: t).start()  # linear time, the sine shapes the motion

    def _pointer_changed(self, _event=None) -> None:
        """Expand while the pointer is over any card; collapse 250 ms after it left them all."""
        self.root.after(30, self._check_hover)  # let Tk finish delivering Enter and Leave pairs first

    def _check_hover(self) -> None:
        """Decide expanded or compressed from where the pointer really is."""
        px, py = self.root.winfo_pointerx(), self.root.winfo_pointery()  # pointer position on screen
        widget = self.root.winfo_containing(px, py)  # widget under the pointer
        inside = False  # is it one of our cards?
        while widget is not None:  # walk up the widget tree
            if widget in self.toasts:  # found a toast
                inside = True  # pointer is over the pile
                break  # done
            widget = getattr(widget, 'master', None)  # parent widget
        if inside:  # pointer on the pile
            if self._collapse_job:  # cancel a pending collapse
                self.root.after_cancel(self._collapse_job)  # remove it
                self._collapse_job = None  # forget it
            if not self.expanded:  # spread out
                self.expanded = True  # new state
                self._layout(animate=True)  # glide to the list layout
        elif self.expanded and self._collapse_job is None:  # pointer left: collapse after a short delay
            self._collapse_job = self.root.after(250, self._collapse)  # delayed collapse

    def _collapse(self) -> None:
        """Return to the compressed pile."""
        self._collapse_job = None  # job has run
        self.expanded = False  # new state
        self._layout(animate=True)  # glide back

    def dismiss(self, toast: Toast, animate: bool = True) -> None:
        """Remove a toast; it slides out to the right and the others close the gap."""
        if toast not in self.toasts:  # already gone
            return  # nothing to do
        self.toasts.remove(toast)  # leaves the pile immediately

        def finish() -> None:  # after the slide
            toast.destroy()  # free the widgets
            self._layout(animate=True)  # remaining cards glide into the free slot

        if animate and not reduced_motion():  # slide away
            x, y, w = toast.rank_xyw  # current slot
            Tween(self.root, 160, lambda p: toast.place(relx=1.0, rely=0.0, anchor='ne', x=-int(x - 80 * p), y=int(y)), finish, ease=ease_out).start()  # moves right
        else:  # instant
            finish()  # clean up now

    def _expire(self) -> None:
        """Dismiss expired toasts; the clock stands still while the pile is spread out."""
        self._ticker = None  # this loop iteration is running
        now = time.monotonic()  # current time
        for toast in list(self.toasts):  # snapshot, because dismiss changes the list
            if self.expanded:  # reading: extend the lifetime
                toast.expires += 0.2  # pause the clock
            elif now >= toast.expires:  # time is up
                self.dismiss(toast)  # remove it
        if self.toasts:  # more to watch
            self._ticker = self.root.after(200, self._expire)  # next check

    def recolor(self) -> None:
        """Redraw the icons after an appearance change (frame colours follow by themselves)."""
        for toast in self.toasts:  # every card
            toast.icon.recolor()  # icons use raw canvases


def burst(root, anchor, role: str = 'accent', background_role: str = 'surface', count: int = 10) -> None:
    """Small particle burst around a widget; 360 ms, tiny frames only, so clicks are never blocked."""
    if reduced_motion():  # respect the system setting
        return  # no particles
    scale = ui_scale(anchor)  # real pixels per logical pixel
    cx = anchor.winfo_rootx() - root.winfo_rootx() + anchor.winfo_width() / 2  # centre x in the window (real px)
    cy = anchor.winfo_rooty() - root.winfo_rooty() + anchor.winfo_height() / 2  # centre y in the window (real px)
    color, ground = resolve(role), resolve(background_role)  # particle colour and the surface it fades into
    rng = random.Random(7)  # fixed seed: the same gentle pattern every time
    size = max(3, round(4 * scale))  # particle edge in real px
    parts = []  # (frame, angle, distance)
    for i in range(count):  # evenly spread directions with a little jitter
        angle = (i / count) * 2 * math.pi + rng.uniform(-0.25, 0.25)  # direction
        distance = rng.uniform(34, 58) * scale  # how far it travels
        frame = tk.Frame(root, width=size, height=size, bg=color)  # a tiny square
        frame.place(x=cx - size / 2, y=cy - size / 2)  # start at the centre
        parts.append((frame, angle, distance))  # remember it

    def step(t: float) -> None:  # one frame
        for frame, angle, distance in parts:  # every particle
            frame.place(x=cx + math.cos(angle) * distance * t - size / 2, y=cy + math.sin(angle) * distance * t - size / 2)  # fly outward
            frame.configure(bg=lerp_color(color, ground, max(0.0, (t - 0.35) / 0.65)))  # fade into the surface in the last two thirds

    def done() -> None:  # clean up
        for frame, _a, _d in parts:  # every particle
            frame.destroy()  # remove it

    Tween(root, 360, step, done, ease=ease_out).start()  # 360 ms burst


def decode_text(label, final: str, duration_ms: int = 300) -> None:
    """Show `final` in a label by resolving scrambled characters left to right (used for the output folder path)."""
    previous = getattr(label, '_decode_tween', None)  # an earlier decode still running?
    if previous:  # replace it
        previous.cancel()  # stop it
    if reduced_motion() or not final:  # nothing to animate
        label.configure(text=final)  # plain swap
        return  # done
    rng = random.Random()  # random scramble characters
    charset = 'abcdefghijklmnopqrstuvwxyz0123456789'  # characters used while scrambling
    keep = set(' \\/:._-~')  # separators stay in place so the path shape is readable

    def step(t: float) -> None:  # one frame
        resolved = int(len(final) * t)  # characters that are already final
        label.configure(text=''.join(ch if i < resolved or ch in keep else rng.choice(charset) for i, ch in enumerate(final)))  # mix

    label._decode_tween = Tween(label, duration_ms, step, ease=lambda t: t).start()  # linear: characters resolve at a steady pace
