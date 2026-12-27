"""Motion engine: easing curves, colour blending, a time-based tween, and the reduced-motion switch."""

import os  # environment override for reduced motion
import sys  # platform check
import time  # monotonic clock for time-based animation

import tkinter  # TclError when a widget disappears during an animation

FRAME_MS = 16  # about 60 frames per second
FORCE_REDUCED = False  # set from Settings > Appearance > Reduce motion (on top of the operating system's own setting)


def set_forced_reduced(flag: bool) -> None:
    """Switch every animation off (True) or follow the system setting again (False); called when the setting changes."""
    global FORCE_REDUCED  # module-level switch read by reduced_motion()
    FORCE_REDUCED = bool(flag)  # remember the choice


def reduced_motion() -> bool:
    """True when animation is off: the Settings switch, the Windows "Show animations" setting, or TXT2MD_REDUCE_MOTION=1."""
    if FORCE_REDUCED or os.environ.get('TXT2MD_REDUCE_MOTION') == '1':  # the Settings switch, or the environment override (handy for tests)
        return True  # skip all animation
    if sys.platform.startswith('win'):  # Windows: "Show animations in Windows" setting
        try:  # ctypes is part of the standard library
            import ctypes  # call the Win32 API
            flag = ctypes.c_int(1)  # receives 1 when animations are enabled
            ok = ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(flag), 0)  # SPI_GETCLIENTAREAANIMATION
            return bool(ok) and flag.value == 0  # animations switched off by the person
        except Exception:  # API unavailable
            return False  # animate normally
    return False  # other systems: animate normally


def ease_out(t: float) -> float:
    """Slow-out (cubic): fast start, gentle stop; the default curve for appearing things."""
    return 1 - (1 - t) ** 3  # decelerating curve from 0 to 1


def ease_in_out(t: float) -> float:
    """Slow-in and slow-out (cubic): used for movements between two resting places."""
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2  # accelerate then decelerate


def lerp(a: float, b: float, t: float) -> float:
    """Linear blend of two numbers."""
    return a + (b - a) * t  # t=0 gives a, t=1 gives b


def lerp_color(a: str, b: str, t: float) -> str:
    """Blend two '#rrggbb' colours; used to fade things in and out without real transparency."""
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]  # channels of the first colour
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]  # channels of the second colour
    return '#' + ''.join(f'{round(lerp(x, y, t)):02x}' for x, y in zip(ca, cb))  # blended hex colour


class Tween:
    """Runs on_step(eased_progress) from 0 to 1 over duration_ms on the Tk event loop, then on_done()."""

    def __init__(self, widget, duration_ms: int, on_step, on_done=None, ease=ease_out) -> None:
        self.widget = widget  # any widget; its after() drives the frames and its death stops the tween
        self.duration = max(1, duration_ms) / 1000.0  # seconds
        self.on_step = on_step  # called every frame with the eased progress
        self.on_done = on_done  # called once after the last frame (not after cancel)
        self.ease = ease  # easing function
        self._job = None  # pending after() id
        self._start = 0.0  # time the animation began
        self._cancelled = False  # set by cancel()

    def start(self) -> 'Tween':
        """Begin (or restart) the animation; with reduced motion it jumps straight to the end state."""
        self.cancel()  # a running run of this tween stops first
        self._cancelled = False  # allow frames again
        if reduced_motion():  # no animation wanted
            self._finish()  # end state immediately
            return self  # chainable
        self._start = time.perf_counter()  # remember when we began
        self._tick()  # draw the first frame now
        return self  # chainable

    def cancel(self) -> None:
        """Stop without calling on_done (a newer animation takes over)."""
        self._cancelled = True  # frames already scheduled will not run
        if self._job is not None:  # a frame is waiting
            try:  # the widget may already be gone
                self.widget.after_cancel(self._job)  # remove it from the event loop
            except tkinter.TclError:  # widget destroyed
                pass  # nothing to cancel
            self._job = None  # forget it

    def _finish(self) -> None:
        """Deliver the end state and the done callback."""
        try:  # widgets can disappear between frames
            self.on_step(1.0)  # exact end state
            if self.on_done:  # optional follow-up
                self.on_done()  # e.g. the next phase of an animation
        except tkinter.TclError:  # widget destroyed meanwhile
            pass  # nothing to update

    def _tick(self) -> None:
        """One animation frame, based on elapsed time so slow frames do not stretch the duration."""
        self._job = None  # this frame is running now
        if self._cancelled:  # replaced or cancelled
            return  # stop
        progress = min(1.0, (time.perf_counter() - self._start) / self.duration)  # 0..1 linear
        if progress >= 1.0:  # finished
            self._finish()  # end state and callback
            return  # done
        try:  # the widget may vanish
            self.on_step(self.ease(progress))  # draw this frame
            self._job = self.widget.after(FRAME_MS, self._tick)  # schedule the next one
        except tkinter.TclError:  # widget destroyed
            self._job = None  # stop quietly
