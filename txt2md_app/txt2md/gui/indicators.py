"""Canvas-drawn indicators: a rolling number (Odometer) and a status icon whose circle and glyph draw themselves."""

import math  # arc lengths of the drawn glyphs
import tkinter as tk  # raw canvas
import tkinter.font as tkfont  # measures digit widths

from .motion import Tween, ease_in_out, ease_out  # animation helpers
from .theme import resolve, ui_scale  # colours for the current appearance and the DPI factor


class Odometer(tk.Canvas):
    """A number whose changed digits roll upward into place (a plain swap when animation is off or the number grows)."""

    def __init__(self, master, family: str, size_px: int, color_role: str = 'text', bg_role: str = 'surface') -> None:
        super().__init__(master, highlightthickness=0, bd=0)  # no border or focus rectangle
        self.family = family  # font family (a monospace one keeps digit widths equal)
        self.size_px = size_px  # logical font size in px
        self.color_role = color_role  # token of the digit colour
        self.bg_role = bg_role  # token of the surface behind the digits (a canvas cannot be transparent)
        self.text = ''  # digits currently shown
        self._cur = []  # per slot: canvas item that shows the current digit
        self._nxt = []  # per slot: spare canvas item that slides in the new digit
        self._tween = None  # running roll animation
        self._slot_w = 0  # width of one digit slot in real px
        self._h = 0  # canvas height in real px
        self.recolor()  # initial colours

    def _font(self) -> tuple:
        """Tk font tuple at the real pixel size (negative size means pixels)."""
        return (self.family, -round(self.size_px * ui_scale(self)))  # scaled for the current DPI

    def recolor(self) -> None:
        """Apply the colours of the current appearance (called when the theme changes)."""
        self.configure(bg=resolve(self.bg_role))  # surface behind the digits
        for item in self._cur + self._nxt:  # every digit item
            self.itemconfigure(item, fill=resolve(self.color_role))  # digit colour

    def _build(self, text: str) -> None:
        """Create the canvas items for a number of this length (all digits are drawn without animation)."""
        self.delete('all')  # clear previous items
        font = tkfont.Font(family=self.family, size=self._font()[1])  # measuring font
        self._slot_w = font.measure('0') + 1  # one slot per digit
        self._h = font.metrics('linespace') + 2  # line height plus a little air
        self.configure(width=self._slot_w * len(text), height=self._h)  # size the canvas to the number
        self._cur, self._nxt = [], []  # reset item lists
        for i, ch in enumerate(text):  # one slot per character
            cx = self._slot_w * i + self._slot_w / 2  # slot centre
            self._cur.append(self.create_text(cx, self._h / 2, text=ch, font=self._font(), fill=resolve(self.color_role)))  # shown digit
            self._nxt.append(self.create_text(cx, self._h * 1.5, text=ch, font=self._font(), fill=resolve(self.color_role)))  # waits below the clip
        self.text = text  # remember what is drawn

    def set(self, value: int, animate: bool = True) -> None:
        """Show a new number; changed digits roll up in 220 ms when animate is True."""
        text = str(int(value))  # plain digits
        if text == self.text:  # nothing changed
            return  # no work
        if self._tween:  # a roll is still running
            self._tween.cancel()  # finish it abruptly
            self._tween = None  # forget it
        if len(text) != len(self.text) or not animate:  # width changes or animation is not wanted
            self._build(text)  # redraw statically
            return  # done
        changed = [i for i, (a, b) in enumerate(zip(self.text, text)) if a != b]  # slots that need a roll
        for i in changed:  # prepare the incoming digit below the clip
            self.itemconfigure(self._nxt[i], text=text[i])  # the new digit
            self.coords(self._nxt[i], self._slot_w * i + self._slot_w / 2, self._h * 1.5)  # start below the visible area
        self.text = text  # state after the change

        def step(t: float) -> None:  # one frame of the roll
            for i in changed:  # only changed slots move
                cx = self._slot_w * i + self._slot_w / 2  # slot centre
                self.coords(self._cur[i], cx, self._h / 2 - self._h * t)  # old digit leaves upward
                self.coords(self._nxt[i], cx, self._h * 1.5 - self._h * t)  # new digit arrives from below

        def done() -> None:  # settle: the spare item becomes the shown one
            for i in changed:  # only changed slots
                cx = self._slot_w * i + self._slot_w / 2  # slot centre
                self.itemconfigure(self._cur[i], text=text[i])  # final digit
                self.coords(self._cur[i], cx, self._h / 2)  # back to the resting place
                self.coords(self._nxt[i], cx, self._h * 1.5)  # spare item hidden below

        self._tween = Tween(self, 220, step, done, ease=ease_out).start()  # run the roll


class StatusIcon(tk.Canvas):
    """20 px status glyph: success draws a circle then a check, failure a cross, info an i, warning a triangle, busy spins."""

    def __init__(self, master, size: int = 20, bg_role: str = 'surface') -> None:
        super().__init__(master, highlightthickness=0, bd=0)  # plain canvas
        self.edge = size  # logical edge length in px (not called size: tkinter's Misc.size() exists)
        self.bg_role = bg_role  # token of the surface behind the icon
        self.state = 'idle'  # idle, queued, busy, success, skipped, failed, info, warning
        self._tween = None  # running draw animation
        self._spin_job = None  # pending after() id of the spinner
        self._angle = 0  # spinner rotation in degrees
        self.recolor()  # initial colours and size

    def _px(self) -> int:
        """Real pixel size (DPI scaled)."""
        return max(8, round(self.edge * ui_scale(self)))  # never smaller than 8 px

    def _color(self, state: str) -> str:
        """Colour token of a state, resolved for the current appearance."""
        role = {'queued': 'text_muted', 'busy': 'brand_text', 'success': 'success', 'skipped': 'warning', 'failed': 'error', 'info': 'info', 'warning': 'warning'}.get(state, 'text_muted')  # state to token
        return resolve(role)  # hex colour

    def recolor(self) -> None:
        """Resize for the current DPI, repaint the background, and redraw the final glyph."""
        self.configure(width=self._px(), height=self._px(), bg=resolve(self.bg_role))  # canvas size and surface colour
        self._paint(self.state, 1.0)  # static glyph in the new colours

    def set_state(self, state: str, animate: bool = True) -> None:
        """Change the state; success, skipped and failed draw themselves in 340 ms."""
        self._stop()  # stop an old animation or spinner
        self.state = state  # new state
        if state == 'busy':  # loading state: a spinner until the next state arrives
            self._spin()  # start rotating
        elif animate and state in ('success', 'skipped', 'failed', 'info', 'warning'):  # outcome states are drawn progressively
            self._tween = Tween(self, 340, lambda t: self._paint(state, t), ease=ease_in_out).start()  # circle first, then the glyph
        else:  # idle, queued, or no animation
            self._paint(state, 1.0)  # draw the final state at once

    def _stop(self) -> None:
        """Cancel any running animation."""
        if self._tween:  # draw animation
            self._tween.cancel()  # stop it
            self._tween = None  # forget it
        if self._spin_job:  # spinner frame waiting
            self.after_cancel(self._spin_job)  # remove it
            self._spin_job = None  # forget it

    def _spin(self) -> None:
        """One spinner frame every 33 ms (about 30 fps is plenty for a small indicator)."""
        self._angle = (self._angle - 24) % 360  # rotate clockwise
        self._paint('busy', 1.0)  # redraw with the new angle
        self._spin_job = self.after(33, self._spin)  # next frame

    def _paint(self, state: str, t: float) -> None:
        """Paint one frame of a state; t is 0..1 progress of the draw-on animation."""
        self.delete('all')  # clear the previous frame
        s = self._px()  # real size
        pad = max(2, round(s * 0.12))  # distance of the circle from the edge
        box = (pad, pad, s - pad, s - pad)  # circle bounding box
        width = max(2, round(s / 10))  # stroke width
        colour = self._color(state)  # stroke colour
        if state == 'idle':  # nothing to show
            return  # empty canvas
        if state == 'queued':  # waiting: a thin empty circle
            self.create_oval(*box, outline=colour, width=1)  # muted outline
            return  # done
        if state == 'busy':  # spinner: faint ring plus a rotating arc
            self.create_oval(*box, outline=resolve('border'), width=width)  # track
            self.create_arc(*box, start=self._angle, extent=100, style='arc', outline=colour, width=width)  # moving part
            return  # done
        circle = min(1.0, t / 0.5)  # first half of the animation closes the circle
        glyph = max(0.0, (t - 0.5) / 0.5)  # second half draws the glyph
        if state == 'warning':  # a triangle replaces the circle, and everything is drawn in one pass
            glyph = t  # the whole animation draws the strokes
        else:  # all other states start with the circle
            self.create_arc(*box, start=90, extent=-359.9 * circle, style='arc', outline=colour, width=width)  # circle stroke grows clockwise
        if glyph <= 0:  # glyph not started
            return  # done
        points = {'success': [(0.30, 0.52), (0.44, 0.66), (0.72, 0.36)],  # check mark path
                  'failed': [(0.34, 0.34), (0.66, 0.66), None, (0.66, 0.34), (0.34, 0.66)],  # two strokes of a cross (None separates them)
                  'skipped': [(0.32, 0.50), (0.68, 0.50)],  # a single dash
                  'info': [(0.50, 0.30), (0.50, 0.31), None, (0.50, 0.46), (0.50, 0.72)],  # a dot and a stem (the letter i)
                  'warning': [(0.50, 0.14), (0.88, 0.82), (0.12, 0.82), (0.50, 0.14), None, (0.50, 0.42), (0.50, 0.60), None, (0.50, 0.70), (0.50, 0.71)]}[state]  # triangle, stem, dot
        strokes, current = [], []  # split the path at None markers
        for p in points:  # walk the points
            if p is None:  # stroke boundary
                strokes.append(current)  # finish this stroke
                current = []  # start the next one
            else:  # ordinary point
                current.append((p[0] * s, p[1] * s))  # scale to pixels
        strokes.append(current)  # last stroke
        total = sum(math.dist(a, b) for st in strokes for a, b in zip(st, st[1:]))  # total path length
        remaining = total * glyph  # length that has been drawn so far
        for stroke in strokes:  # draw strokes in order until the length budget is used
            coords = [stroke[0]]  # start of the stroke
            for a, b in zip(stroke, stroke[1:]):  # each segment
                seg = math.dist(a, b)  # segment length
                if remaining >= seg:  # whole segment fits
                    coords.append(b)  # add its end
                    remaining -= seg  # use up the length
                else:  # partial segment
                    f = remaining / seg if seg else 0  # fraction that fits
                    coords.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))  # cut point
                    remaining = 0  # nothing left
                    break  # stop this stroke
            if len(coords) > 1:  # at least one visible segment
                self.create_line(*[c for xy in coords for c in xy], fill=colour, width=width, capstyle='round', joinstyle='round')  # draw it
            if remaining <= 0:  # budget exhausted
                break  # later strokes are not reached yet
