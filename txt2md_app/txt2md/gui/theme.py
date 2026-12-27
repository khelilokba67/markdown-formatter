"""Bridge between the generated design tokens (tokens.py) and customtkinter, including live accent switching."""

import customtkinter as ctk  # appearance mode and the scaling tracker

from .tokens import DEFAULT_PALETTE, PALETTES, RADIUS, SIZE, SPACE, TYPE  # generated tokens (single source of truth)

__all__ = ['pair', 'resolve', 'is_dark', 'ui_scale', 'space', 'type_px', 'palette_names', 'current_palette', 'swatch',
           'apply_palette', 'remap_colors', 'RADIUS', 'SIZE', 'SPACE', 'TYPE']  # public names

LIGHT = dict(PALETTES[DEFAULT_PALETTE]['light'])  # role -> hex of the ACTIVE palette, light appearance (changed in place by apply_palette)
DARK = dict(PALETTES[DEFAULT_PALETTE]['dark'])  # same for the dark appearance
_current = [DEFAULT_PALETTE]  # name of the active palette (a list so functions can change it without "global")
COLOR_KEYS = ('fg_color', 'bg_color', 'hover_color', 'text_color', 'text_color_disabled', 'border_color', 'progress_color',
              'button_color', 'button_hover_color', 'scrollbar_button_color', 'scrollbar_button_hover_color')  # colour options that hold (light, dark) pairs


def palette_names() -> list:
    """Names of the accent presets in display order."""
    return list(PALETTES)  # Indigo, Teal, ...


def current_palette() -> str:
    """Name of the active accent preset."""
    return _current[0]  # set by apply_palette


def swatch(name: str) -> str:
    """Hex of a preset's brand colour (shown on its swatch in Settings)."""
    return PALETTES[name]['light']['brand']  # the brand fill is the same in both appearances


def apply_palette(name: str) -> dict:
    """Make `name` the active palette; returns {(old light, old dark): (new light, new dark)} for remapping existing widgets."""
    pair_map = {}  # old pair -> new pair, one entry per role
    new = PALETTES[name]  # the colours to switch to
    for role in LIGHT:  # every role token
        old_pair, new_pair = (LIGHT[role], DARK[role]), (new['light'][role], new['dark'][role])  # before and after
        pair_map.setdefault(old_pair, new_pair)  # roles that share an old pair also share a new one (checked in the tests)
    LIGHT.clear()  # replace the light dictionary content in place (other modules hold the same object)
    LIGHT.update(new['light'])  # new light colours
    DARK.clear()  # same for dark
    DARK.update(new['dark'])  # new dark colours
    _current[0] = name  # remember which palette is active
    return pair_map  # used by remap_colors


def remap_colors(widget, pair_map: dict) -> int:
    """Walk a widget tree and swap every old (light, dark) colour pair for its new one; returns how many options changed."""
    changed = 0  # counter, reported to the tests
    updates = {}  # options to change on this widget
    for key in COLOR_KEYS:  # every colour option customtkinter widgets may have
        try:  # not every widget has every option
            value = widget.cget(key)  # current value
        except Exception:  # option unsupported
            continue  # next option
        if isinstance(value, (tuple, list)) and tuple(value) in pair_map:  # a pair of the old palette
            updates[key] = pair_map[tuple(value)]  # its replacement
    if updates:  # something to change
        try:  # one call keeps redraws to a minimum
            widget.configure(**updates)  # apply all options together
            changed += len(updates)  # count them
        except Exception:  # a widget rejected one option: apply them one by one
            for key, value in updates.items():  # each option separately
                try:  # best effort
                    widget.configure(**{key: value})  # apply
                    changed += 1  # count it
                except Exception:  # unsupported after all
                    pass  # skip it
    for child in widget.winfo_children():  # then the children
        changed += remap_colors(child, pair_map)  # recurse
    return changed  # total number of options changed


def pair(role: str) -> tuple:
    """(light, dark) colour pair of a role; customtkinter switches between them by itself when the mode changes."""
    return (LIGHT[role], DARK[role])  # tuple accepted by every fg_color, text_color and border_color option


def is_dark() -> bool:
    """True while the window is drawn in the dark appearance (also when the mode is 'System' and the OS is dark)."""
    return ctk.get_appearance_mode() == 'Dark'  # customtkinter resolves 'System' to Light or Dark


def resolve(role_or_hex: str) -> str:
    """Hex colour of a role for the CURRENT appearance and palette; plain canvases and tag colours need this (they cannot take pairs)."""
    if role_or_hex.startswith('#'):  # already a hex colour: nothing to look up
        return role_or_hex  # return unchanged
    return (DARK if is_dark() else LIGHT)[role_or_hex]  # pick the dictionary of the active mode


def ui_scale(widget) -> float:
    """DPI and user scaling factor customtkinter applies to this widget (raw canvases must apply it themselves)."""
    try:  # the tracker exists in every supported customtkinter version
        return float(ctk.ScalingTracker.get_widget_scaling(widget))  # e.g. 1.25 on a 125 percent display
    except Exception:  # not available: draw at natural size
        return 1.0  # no scaling


def space(step: str) -> int:
    """Spacing token in px: space('4') is 16."""
    return SPACE[step]  # looked up in the 4-pt scale


def type_px(name: str) -> int:
    """Type size token in px: type_px('body') is 14."""
    return TYPE[name]  # looked up in the type scale

