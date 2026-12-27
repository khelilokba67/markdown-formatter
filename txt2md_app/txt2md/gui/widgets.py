"""Interactive widgets built on customtkinter: every one is keyboard operable and shows a visible focus ring."""

import customtkinter as ctk  # base widgets

from .motion import Tween, ease_in_out  # animation helpers
from .theme import RADIUS, SIZE, pair, space  # design tokens as customtkinter values

_fonts = None  # the Fonts object, set once by the application before any widget is created


def use_fonts(fonts) -> None:
    """Give the widgets the application's font set (called once from App.__init__, before building the window)."""
    global _fonts  # module-level handle shared by all widgets
    _fonts = fonts  # remember it


# role names (see tokens.py) used by each button look
VARIANTS = {
    'primary': {'fg': 'accent', 'hover': 'accent_hover', 'text': 'on_accent', 'border': None},  # the one main action of a screen
    'secondary': {'fg': 'raised', 'hover': 'surface', 'text': 'text', 'border': 'border_strong'},  # every other action
    'ghost': {'fg': None, 'hover': 'brand_tint', 'text': 'text', 'border': None},  # low emphasis and tabs
    'danger': {'fg': 'danger', 'hover': 'danger_hover', 'text': 'on_danger', 'border': None},  # confirm button of destructive actions
}


def _fill(role):
    """Colour value for a role name; None means a transparent fill."""
    return 'transparent' if role is None else pair(role)  # customtkinter keyword for 'no fill'


class Button(ctk.CTkButton):
    """CTkButton with design-token colours, a 44 px hit area, Tab focus, Enter/Space activation and a focus ring."""

    def __init__(self, master, text: str, command=None, variant: str = 'secondary', width: int = 0,
                 height: int = SIZE['hit'], **kwargs) -> None:
        spec = VARIANTS[variant]  # colours of this look
        self.variant = variant  # remembered for set_enabled()
        self._spec = spec  # colour roles of this look
        self._rest_border = 1 if spec['border'] else 0  # outline width while not focused
        self._focused = False  # True while the keyboard focus is on this button
        label_width = int(_fonts.body_medium.measure(text)) + 2 * space('5') + (28 if 'image' in kwargs else 0) if _fonts else 96  # text + 24 px each side (+ room for an icon)
        super().__init__(master, text=text, command=command, width=width or max(88, label_width), height=height,  # one-line label
                         corner_radius=RADIUS['control'], fg_color=_fill(spec['fg']), hover_color=pair(spec['hover']),
                         text_color=pair(spec['text']), text_color_disabled=pair('text_muted'),
                         border_width=self._rest_border, border_color=pair(spec['border'] or 'border_strong'),
                         font=_fonts.body_medium, **kwargs)  # standard CTkButton with our look
        self._canvas.configure(takefocus=0)  # the drawing canvas must not be a second Tab stop (it has key bindings, so Tk would offer it)
        self._text_label.configure(takefocus=1)  # the text label is what Tab can reach
        self.bind('<FocusIn>', self._focus_in, add='+')  # keyboard focus arrives: show the ring
        self.bind('<FocusOut>', self._focus_out, add='+')  # keyboard focus leaves: hide the ring
        self.bind('<Return>', self._key_invoke, add='+')  # Enter activates like a click
        self.bind('<KP_Enter>', self._key_invoke, add='+')  # numeric keypad Enter
        self.bind('<space>', self._key_invoke, add='+')  # Space activates like a click

    def _focus_in(self, _event=None) -> None:
        """Draw the focus ring: a 2 px outline in the text colour (3:1 or better against every fill and surface)."""
        self._focused = True  # remembered so other code can restore the ring
        self.configure(border_width=2, border_color=pair('focus'))  # ring replaces the resting outline

    def _focus_out(self, _event=None) -> None:
        """Remove the focus ring and go back to the resting outline."""
        self._focused = False  # no longer focused
        self.configure(border_width=self._rest_border, border_color=pair(self._spec['border'] or 'border_strong'))  # resting look

    def _key_invoke(self, _event=None) -> str:
        """Run the button's command from the keyboard and stop the key from reaching other bindings."""
        self.invoke()  # same code path as a mouse click
        return 'break'  # event fully handled

    def set_enabled(self, enabled: bool) -> None:
        """Enable or disable the button; a disabled primary button drops its accent fill so only one thing looks clickable."""
        self.configure(state='normal' if enabled else 'disabled')  # blocks clicks and keys
        if self.variant == 'primary':  # the accent fill must not stay on a disabled button
            self.configure(fg_color=pair('accent') if enabled else pair('surface_2'),  # muted fill while disabled
                           text_color=pair('on_accent') if enabled else pair('text_muted'))  # readable muted text


class Switch(ctk.CTkFrame):
    """Labelled on/off switch with a helper line; the whole row is one 44 px target with a focus ring around it."""

    def __init__(self, master, text: str, helper: str, variable, command=None, wrap: int = 0) -> None:
        super().__init__(master, fg_color='transparent', corner_radius=RADIUS['control'])  # outer frame doubles as the focus ring
        self.variable = variable  # BooleanVar shared with the application
        self.columnconfigure(0, weight=1)  # content stretches to the sidebar width
        self.switch = ctk.CTkSwitch(self, text=text, variable=variable, command=command, onvalue=True, offvalue=False,  # the control
                                    switch_width=44, switch_height=24, height=SIZE['hit'], font=_fonts.body,
                                    progress_color=pair('brand'), fg_color=pair('border_strong'),
                                    button_color=pair('on_brand'), button_hover_color=pair('on_brand'),
                                    text_color=pair('text'))  # off track keeps 3:1 against the sidebar
        self.switch.grid(row=0, column=0, sticky='w', padx=2, pady=2)  # 2 px inset leaves room for the ring
        if helper:  # the helper line is optional (the Batch toolbar uses a compact switch)
            self.note = ctk.CTkLabel(self, text=helper, font=_fonts.caption, text_color=pair('text_muted'),  # what the switch does
                                     anchor='w', justify='left', wraplength=wrap or SIZE['sidebar'] - 2 * space('5') - 52 - 6)  # wraps inside the free width (sidebar default), never scrolls sideways
            self.note.grid(row=1, column=0, sticky='w', padx=(2 + 44 + 6, 2), pady=(0, 6))  # aligned with the switch label
        self.switch._canvas.configure(takefocus=0)  # canvas is not a Tab stop
        self.switch._text_label.configure(takefocus=1)  # Tab reaches the switch through its label
        self.switch.bind('<FocusIn>', lambda _e: self.configure(fg_color=pair('focus')), add='+')  # ring on
        self.switch.bind('<FocusOut>', lambda _e: self.configure(fg_color='transparent'), add='+')  # ring off
        self.switch.bind('<space>', lambda _e: (self.switch.toggle(), 'break')[1], add='+')  # Space toggles
        self.switch.bind('<Return>', lambda _e: (self.switch.toggle(), 'break')[1], add='+')  # Enter toggles too


class Segmented(ctk.CTkFrame):
    """Small exclusive choice (for example Dark / Light / System) made of focusable buttons."""

    def __init__(self, master, options: list, value: str, on_change, button_width: int = 74) -> None:
        super().__init__(master, fg_color='transparent')  # no own background
        self.on_change = on_change  # called with the chosen option text
        self.buttons = {}  # option text -> Button
        for i, option in enumerate(options):  # one button per option
            button = Button(self, text=option, command=lambda o=option: self.select(o), width=button_width)  # 74 px: three buttons plus gaps fit the 240 px sidebar column
            button.grid(row=0, column=i, padx=(0 if i == 0 else space('1'), 0))  # 4 px gaps
            self.buttons[option] = button  # remember it for restyling
        self.value = value  # currently selected option
        self._restyle()  # initial look

    def select(self, option: str) -> None:
        """Choose an option, restyle, and tell the owner (does nothing when it is already selected)."""
        if option == self.value:  # already selected
            return  # nothing to do
        self.value = option  # new choice
        self._restyle()  # update the buttons
        self.on_change(option)  # notify the application

    def set_value(self, option: str) -> None:
        """Change the selection from code without calling on_change (used when another control already did the work)."""
        self.value = option  # new selection
        self._restyle()  # update the buttons

    def _restyle(self) -> None:
        """Selected option: tinted fill and a brand outline; the others: the normal secondary look."""
        for option, button in self.buttons.items():  # every button
            selected = option == self.value  # is this the chosen one?
            button._rest_border = 2 if selected else 1  # selected state is visible by outline width as well as colour
            button._spec = dict(button._spec, border='brand_text' if selected else 'border_strong')  # outline colour
            button.configure(fg_color=pair('brand_tint') if selected else pair('raised'),  # fill
                             text_color=pair('brand_text') if selected else pair('text'),  # text
                             border_width=2 if selected else 1,  # outline width
                             border_color=pair('brand_text') if selected else pair('border_strong'))  # outline colour


class ToggleButton(Button):
    """A button that stays pressed: the selected look (tinted fill, brand outline) shows that it is on."""

    def __init__(self, master, text: str, on_toggle, **kwargs) -> None:
        super().__init__(master, text=text, command=self._clicked, **kwargs)  # an ordinary secondary button first
        self.active = False  # off at the start
        self._on_toggle = on_toggle  # called with the new state after a click or key press

    def _clicked(self) -> None:
        """Flip the state and tell the owner (mouse click, Enter and Space all arrive here)."""
        self.set_active(not self.active)  # new look
        self._on_toggle(self.active)  # owner reacts

    def set_active(self, active: bool) -> None:
        """Show the on or off look without calling on_toggle (the owner may change the state from code)."""
        self.active = active  # remembered
        self._rest_border = 2 if active else 1  # outline width when not focused
        self._spec = dict(self._spec, border='brand_text' if active else 'border_strong')  # outline colour role (the focus ring code reads it)
        self.configure(fg_color=pair('brand_tint') if active else pair('raised'),  # tinted fill while on
                       text_color=pair('brand_text') if active else pair('text'),  # brand text while on
                       border_width=2 if (active or self._focused) else 1,  # outline width
                       border_color=pair('focus') if self._focused else pair('brand_text' if active else 'border_strong'))  # the focus ring stays visible


class TabBar(ctk.CTkFrame):
    """Underlined tabs: arrow keys move between tabs, and the underline slides to the selected one."""

    def __init__(self, master, names: list, on_change) -> None:
        super().__init__(master, fg_color='transparent', height=SIZE['hit'] + 8)  # tall enough for 44 px buttons + underline
        self.names = names  # tab titles in order
        self.on_change = on_change  # called with the selected title
        self.active = names[0]  # selected tab
        self.buttons = {}  # title -> Button
        for i, name in enumerate(names):  # one ghost button per tab
            button = Button(self, text=name, variant='ghost', command=lambda n=name: self.select(n), width=104)  # 104 px fits the labels
            button.grid(row=0, column=i, padx=(0, space('2')), pady=(0, 4), sticky='n')  # small gap between tabs
            button.bind('<Left>', lambda _e, n=name: self._step(n, -1), add='+')  # Left arrow: previous tab
            button.bind('<Right>', lambda _e, n=name: self._step(n, +1), add='+')  # Right arrow: next tab
            self.buttons[name] = button  # remember it
        self.underline = ctk.CTkFrame(self, height=3, corner_radius=2, fg_color=pair('brand'))  # the sliding bar
        self._line_x = 0.0  # current left edge of the bar in px
        self._line_w = 0.0  # current width of the bar in px
        self._tween = None  # running slide animation
        self.bind('<Configure>', lambda _e: self._place_line(self.active, animate=False), add='+')  # keep the bar under its tab on resize
        self._style()  # tab text styles

    def _step(self, name: str, delta: int) -> str:
        """Move to the neighbouring tab and keep keyboard focus on it."""
        target = self.names[(self.names.index(name) + delta) % len(self.names)]  # wraps around at the ends
        self.select(target)  # change the page
        self.buttons[target]._text_label.focus_set()  # focus follows the selection
        return 'break'  # arrow key consumed

    def select(self, name: str) -> None:
        """Select a tab: restyle, slide the bar, and notify the owner."""
        changed = name != self.active  # only notify on a real change
        self.active = name  # new selection
        self._style()  # restyle texts
        self._place_line(name, animate=True)  # slide the underline
        if changed:  # avoid duplicate notifications
            self.on_change(name)  # show the page

    def _style(self) -> None:
        """Selected tab text in the brand colour, the others muted (the underline marks the selection as well)."""
        for name, button in self.buttons.items():  # all tabs
            selected = name == self.active  # selected?
            button.configure(text_color=pair('brand_text') if selected else pair('text_muted'))  # colour of the label

    def _place_line(self, name: str, animate: bool) -> None:
        """Put the underline under a tab, sliding there in 200 ms when animate is True."""
        self.update_idletasks()  # make sure widths are known
        button = self.buttons[name]  # target tab
        x, w = float(button.winfo_x()), float(max(1, button.winfo_width()))  # target position and width in real pixels
        y = self.winfo_height() - 3  # bar sits on the bottom edge of the tab bar
        if self._tween:  # a slide is already running
            self._tween.cancel()  # stop it
        start_x, start_w = self._line_x, self._line_w  # where the bar is now

        def step(t: float) -> None:  # one animation frame
            self._line_x = start_x + (x - start_x) * t  # eased position
            self._line_w = start_w + (w - start_w) * t  # eased width
            self.underline.configure(width=max(1, int(self._line_w)), height=3)  # customtkinter takes the size through configure, not place
            self.underline.place(x=int(self._line_x), y=y)  # then move the bar

        if animate and start_w > 0:  # a previous position exists to slide from
            self._tween = Tween(self, 200, step, ease=ease_in_out).start()  # slide between two resting places
        else:  # first placement or resize
            self._line_x, self._line_w = x, w  # jump
            step(1.0)  # draw at the target


class Stepper(ctk.CTkFrame):
    """Number control with minus and plus buttons (44 px targets) and the value between them."""

    def __init__(self, master, value: int, low: int, high: int, on_change, unit: str = '') -> None:
        super().__init__(master, fg_color='transparent')  # no own background
        self.low, self.high = low, high  # allowed range
        self.value = value  # current number
        self.unit = unit  # text after the number, e.g. "px"
        self.on_change = on_change  # called with the new number
        self.minus = Button(self, text='\u2212', command=lambda: self.step(-1), width=SIZE['hit'])  # decrease (a true minus sign)
        self.minus.grid(row=0, column=0)  # left
        self.label = ctk.CTkLabel(self, text=f'{value} {unit}'.strip(), font=_fonts.body_medium, text_color=pair('text'), width=64)  # value
        self.label.grid(row=0, column=1, padx=space('2'))  # middle
        self.plus = Button(self, text='+', command=lambda: self.step(+1), width=SIZE['hit'])  # increase
        self.plus.grid(row=0, column=2)  # right
        self._refresh()  # disable a button at the end of the range

    def step(self, delta: int) -> None:
        """Move by one, stay inside the range, and tell the owner."""
        new = min(self.high, max(self.low, self.value + delta))  # clamped
        if new != self.value:  # something changed
            self.set_value(new)  # update the display
            self.on_change(new)  # notify

    def set_value(self, value: int) -> None:
        """Show a number without notifying (used when settings are reset)."""
        self.value = min(self.high, max(self.low, value))  # clamped
        self.label.configure(text=f'{self.value} {self.unit}'.strip())  # text
        self._refresh()  # button states

    def _refresh(self) -> None:
        """Disable the button that would leave the range."""
        self.minus.set_enabled(self.value > self.low)  # nothing below the minimum
        self.plus.set_enabled(self.value < self.high)  # nothing above the maximum


class SelectionToolbar:
    """Small floating toolbar that appears above the selected text of a textbox and disappears when the selection clears."""

    def __init__(self, textbox: ctk.CTkTextbox, actions: list) -> None:
        self.text = textbox._textbox  # the underlying tkinter Text (selection events and coordinates live there)
        self.frame = ctk.CTkFrame(self.text, corner_radius=RADIUS['control'], fg_color=pair('raised'),  # floating surface
                                  border_width=1, border_color=pair('border_strong'))  # outline keeps it visible on any text
        for i, (label, handler) in enumerate(actions):  # one button per action
            Button(self.frame, text=label, command=handler, variant='ghost').grid(row=0, column=i, padx=2, pady=2)  # 44 px targets
        self._visible = False  # True while placed over the text
        self.text.bind('<<Selection>>', self._on_selection, add='+')  # selection changed (also fires when it is cleared)
        self.text.bind('<ButtonPress-1>', lambda _e: self.hide(), add='+')  # a new click starts a new selection: hide first
        self.text.bind('<ButtonRelease-1>', lambda _e: self.text.after(20, self.refresh), add='+')  # show after the drag ended
        self.text.bind('<KeyRelease>', lambda _e: self.refresh(), add='+')  # keyboard selections (Shift+arrows)

    def _on_selection(self, _event=None) -> None:
        """Hide as soon as the selection disappears; showing waits for the mouse release to avoid flicker while dragging."""
        if not self.text.tag_ranges('sel'):  # nothing selected any more
            self.hide()  # dismiss

    def refresh(self) -> None:
        """Place the toolbar above the first selected character, or hide it when nothing is selected."""
        if not self.text.tag_ranges('sel'):  # no selection
            self.hide()  # nothing to anchor to
            return  # done
        box = self.text.bbox('sel.first')  # (x, y, w, h) of the first selected character, None when scrolled out of view
        if not box:  # anchor not visible
            self.hide()  # cannot place it sensibly
            return  # done
        self.frame.update_idletasks()  # make sure the toolbar's size is known
        width, height = self.frame.winfo_reqwidth(), self.frame.winfo_reqheight()  # toolbar size in px
        x = min(max(4, box[0]), max(4, self.text.winfo_width() - width - 4))  # keep it inside the text area horizontally
        y = box[1] - height - 6 if box[1] - height - 6 >= 4 else box[1] + box[3] + 6  # above the line, below when there is no room
        self.frame.place(x=x, y=y)  # show it
        self.frame.lift()  # above the text
        self._visible = True  # remember

    def hide(self) -> None:
        """Remove the toolbar from view."""
        if self._visible:  # only when shown
            self.frame.place_forget()  # unmap it
            self._visible = False  # remember
