"""Generates every design token of txt2md from one seed hue (run:  python tools/make_tokens.py).

Outputs (all rewritten on each run):
    txt2md/gui/tokens.py    Python constants imported by the window (colours, spacing, type scale, radii)
    design/tokens.css       the same tokens as CSS variables (light, dark, and prefers-color-scheme)
    design/tokens.json      the same tokens as JSON (for Tailwind configs or other tools)
    design/PALETTE.md       every colour with OKLCH, HSB, hex and the contrast checks

Colour rule (OKLCH): Main is the lightest tone that keeps white text at 4.5:1 with about 80 percent of the
maximum in-gamut chroma; Accent is the seed hue +150 or -150 degrees (chroma at least 0.15, inside sRGB);
neutrals keep the seed hue; text needs 4.5:1, large text and UI parts need 3:1.
"""

import colorsys  # RGB to HSB conversion for the report
import json  # JSON export
import math  # trigonometry and rounding for the colour maths
import sys  # exit code when a contrast check fails
from pathlib import Path  # output paths

ROOT = Path(__file__).resolve().parent.parent  # project folder (this file lives in tools/)
SEEDS = {'Indigo': 255.0, 'Teal': 195.0, 'Violet': 292.0, 'Green': 150.0, 'Rose': 350.0}  # accent presets offered in Settings (hue in OKLCH degrees)
DEFAULT_PALETTE = 'Indigo'  # indigo-blue: calm ink colour for a text tool (255 is the rule's default seed)
SEED_HUE = SEEDS[DEFAULT_PALETTE]  # seed of the default palette (used by the report and the icon)
MAIN_CHROMA_SHARE = 0.80  # Main uses about 80 percent of the maximum chroma the gamut allows
ACCENT_MIN_CHROMA = 0.15  # the accent must keep at least this chroma
WHITE = (1.0, 1.0, 1.0)  # white text colour used on filled controls


# --------------------------------------------------------------------------
# Colour maths: OKLCH <-> sRGB, contrast, gamut
# --------------------------------------------------------------------------
def oklch_to_linear(lightness: float, chroma: float, hue: float):
    """OKLCH to linear-light sRGB (values can fall outside 0..1 when the colour is out of gamut)."""
    a = chroma * math.cos(math.radians(hue))  # OKLab a axis (green-red)
    b = chroma * math.sin(math.radians(hue))  # OKLab b axis (blue-yellow)
    l_ = lightness + 0.3963377774 * a + 0.2158037573 * b  # cone response L (cube-root domain)
    m_ = lightness - 0.1055613458 * a - 0.0638541728 * b  # cone response M
    s_ = lightness - 0.0894841775 * a - 1.2914855480 * b  # cone response S
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3  # back to linear light
    r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s  # linear red
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s  # linear green
    bl = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s  # linear blue
    return r, g, bl  # linear sRGB triple


def gamma_encode(value: float) -> float:
    """Linear-light channel to gamma-encoded sRGB channel (clamped to 0..1)."""
    value = min(1.0, max(0.0, value))  # clip tiny out-of-gamut errors
    return 12.92 * value if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055  # sRGB transfer curve


def in_gamut(linear, eps: float = 1e-6) -> bool:
    """True when every linear channel fits in 0..1 (the colour exists in sRGB)."""
    return all(-eps <= c <= 1 + eps for c in linear)  # tolerance for float noise


def max_chroma(lightness: float, hue: float) -> float:
    """Largest chroma that stays inside sRGB for this lightness and hue (binary search)."""
    low, high = 0.0, 0.45  # chroma search interval (sRGB never exceeds 0.4)
    for _ in range(40):  # 40 halvings give far more precision than needed
        mid = (low + high) / 2  # candidate chroma
        if in_gamut(oklch_to_linear(lightness, mid, hue)):  # candidate fits
            low = mid  # try a larger chroma
        else:  # candidate is outside sRGB
            high = mid  # try a smaller chroma
    return low  # best in-gamut chroma


def luminance(srgb) -> float:
    """WCAG relative luminance of a gamma-encoded sRGB triple (0..1 channels)."""
    def lin(c: float) -> float:  # gamma-encoded channel back to linear light
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4  # inverse sRGB curve
    r, g, b = (lin(c) for c in srgb)  # linear channels
    return 0.2126 * r + 0.7152 * g + 0.0722 * b  # weighted sum defined by WCAG


def contrast(rgb_a, rgb_b) -> float:
    """WCAG contrast ratio between two gamma-encoded sRGB triples."""
    la, lb = luminance(rgb_a), luminance(rgb_b)  # luminances
    hi, lo = max(la, lb), min(la, lb)  # lighter and darker
    return (hi + 0.05) / (lo + 0.05)  # ratio from 1 to 21


class Color:
    """One colour with its OKLCH coordinates, sRGB triple, hex and HSB."""

    def __init__(self, lightness: float, chroma: float, hue: float) -> None:
        self.L = lightness  # OKLCH lightness 0..1
        self.C = chroma  # OKLCH chroma
        self.h = hue % 360  # OKLCH hue in degrees
        self.rgb = tuple(gamma_encode(c) for c in oklch_to_linear(self.L, self.C, self.h))  # gamma sRGB 0..1
        self.hex = '#' + ''.join(f'{round(c * 255):02x}' for c in self.rgb)  # hex string
        hue_h, sat, val = colorsys.rgb_to_hsv(*self.rgb)  # HSB of the rounded display colour
        self.hsb = (round(hue_h * 360), round(sat * 100), round(val * 100))  # (degrees, percent, percent)

    @property
    def oklch(self) -> str:
        """CSS-style oklch() text."""
        return f'oklch({self.L:.3f} {self.C:.3f} {self.h:.0f})'  # compact notation

    def on(self, other: 'Color') -> float:
        """Contrast ratio of this colour drawn on `other`."""
        return contrast(self.rgb, other.rgb)  # symmetrical WCAG ratio


def color_from_hex_free(lightness: float, chroma: float, hue: float) -> Color:
    """Build a colour, lowering the chroma when it would leave sRGB."""
    chroma = min(chroma, max_chroma(lightness, hue) * 0.995)  # stay just inside the gamut
    return Color(lightness, chroma, hue)  # final colour


def solve_fill(hue: float, share: float, floor: float = 0.0, target: float = 4.5) -> Color:
    """Lightest tone of `hue` that keeps white text at `target`:1 (Main and Accent fills)."""
    lightness = 0.92  # start light and walk down until white text is readable
    while lightness > 0.2:  # safety bound
        limit = max_chroma(lightness, hue)  # gamut limit at this lightness
        chroma = max(share * limit, min(floor, limit * 0.995))  # 80 percent of max, but not below the floor
        color = color_from_hex_free(lightness, chroma, hue)  # candidate fill
        if contrast(WHITE, color.rgb) >= target:  # white text readable on it
            return color  # lightest tone that passes
        lightness -= 0.001  # slightly darker and test again
    raise RuntimeError('no tone found')  # never reached with sane inputs


def solve_text_on(hue: float, background: Color, target: float, chroma_share: float = 0.8,
                  chroma_cap: float = 0.16, darker: bool = True) -> Color:
    """Tone of `hue` closest to the background that still reaches `target`:1 on it."""
    lightness = background.L - 0.02 if darker else background.L + 0.02  # start next to the background
    step = -0.002 if darker else 0.002  # walk away from the background
    while 0.05 < lightness < 0.99:  # safety bounds
        chroma = min(chroma_cap, chroma_share * max_chroma(lightness, hue))  # share of the gamut, capped
        color = color_from_hex_free(lightness, chroma, hue)  # candidate
        if contrast(color.rgb, background.rgb) >= target:  # readable enough
            return color  # first tone that passes
        lightness += step  # keep walking
    raise RuntimeError('no readable tone found')  # never reached with sane inputs


# --------------------------------------------------------------------------
# Palette construction
# --------------------------------------------------------------------------
def build(seed: float = SEED_HUE) -> dict:
    """Compute every primitive and role token for one seed hue; returns a dict of everything the exporters need."""
    neutral_hue = 70.0 if 20 <= seed <= 60 else seed  # neutrals keep the seed hue, except for reddish seeds (20-60) where they turn warm gray instead of pink
    main = solve_fill(seed, MAIN_CHROMA_SHARE)  # brand fill with white text at 4.5:1
    candidates = []  # accent candidates at seed +150 and seed -150
    for offset in (150.0, -150.0):  # the two allowed directions
        hue = (seed + offset) % 360  # candidate accent hue
        tone = solve_fill(hue, MAIN_CHROMA_SHARE, floor=ACCENT_MIN_CHROMA)  # same contrast solve
        candidates.append((tone.C >= ACCENT_MIN_CHROMA - 1e-9 and tone.C <= max_chroma(tone.L, hue), tone))  # (fits, tone)
    fitting = [tone for ok, tone in candidates if ok]  # the candidates that keep chroma >= 0.15 inside sRGB
    if not fitting:  # neither direction keeps chroma 0.15 inside sRGB: the seed is unusable
        raise RuntimeError(f'seed {seed}: no accent hue keeps chroma >= {ACCENT_MIN_CHROMA}')  # stop the build
    accent = max(fitting, key=lambda t: max_chroma(t.L, t.h))  # prefer the hue with more gamut headroom
    # neutral ramp: 12 steps, hue = seed, chroma grows slightly toward both ends
    neutral_steps = [  # (name, lightness, chroma)
        ('n0', 0.995, 0.004), ('n50', 0.972, 0.010), ('n100', 0.920, 0.012), ('n200', 0.865, 0.014),
        ('n300', 0.790, 0.016), ('n400', 0.690, 0.018), ('n500', 0.590, 0.020), ('n600', 0.490, 0.024),
        ('n700', 0.390, 0.028), ('n800', 0.315, 0.030), ('n850', 0.255, 0.030), ('n900', 0.215, 0.030)]
    neutral = {name: Color(lightness, chroma, neutral_hue) for name, lightness, chroma in neutral_steps}  # ramp
    # brand ramp: 11 steps; Main sits at 500 and the others follow the same hue
    brand_lightness = [('b50', 0.965), ('b100', 0.925), ('b200', 0.865), ('b300', 0.790), ('b400', 0.690),
                       ('b500', main.L), ('b600', 0.500), ('b700', 0.430), ('b800', 0.355), ('b900', 0.285)]
    brand = {}  # name -> Color
    for name, lightness in brand_lightness:  # one colour per step
        share = 0.35 if lightness > 0.9 else 0.6 if lightness > 0.8 else MAIN_CHROMA_SHARE  # pale tints stay calm
        brand[name] = color_from_hex_free(lightness, share * max_chroma(lightness, seed), seed)  # build
    brand['b500'] = main  # the solved Main replaces the interpolated step
    light = {'surface': neutral['n50'], 'surface_2': neutral['n100'], 'raised': neutral['n0']}  # light layers
    dark = {'surface': neutral['n900'], 'surface_2': neutral['n850'],  # dark layers (never pure black)
            'raised': Color(0.285, 0.030, neutral_hue)}  # raised fields sit above the page in dark mode
    worst_light = light['surface_2']  # darkest light background that text must still pass on
    worst_dark = dark['raised']  # lightest dark background that light text must still pass on
    semantic_hue = {'success': 150.0, 'warning': 78.0, 'error': 25.0, 'info': 235.0}  # status hues
    roles = {'light': {}, 'dark': {}}  # the role tokens of both modes
    r_l, r_d = roles['light'], roles['dark']  # short aliases
    # layers
    for key in ('surface', 'surface_2', 'raised'):  # three layers
        r_l[key], r_d[key] = light[key], dark[key]  # copy them in
    # text
    r_l['text'], r_d['text'] = neutral['n900'], neutral['n50']  # near-black on light, near-white on dark
    r_l['text_muted'] = solve_text_on(neutral_hue, worst_light, 4.5, 0.5, 0.03)  # 4.5:1 on the darkest light band
    r_d['text_muted'] = solve_text_on(neutral_hue, worst_dark, 4.5, 0.5, 0.03, darker=False)  # 4.5:1 on dark raised
    # borders: decorative divider and a stronger one for controls (UI parts need 3:1)
    r_l['border'], r_d['border'] = neutral['n200'], Color(0.36, 0.030, neutral_hue)  # dividers
    r_l['border_strong'] = solve_text_on(neutral_hue, worst_light, 3.0, 0.5, 0.03)  # control outline on light
    r_d['border_strong'] = solve_text_on(neutral_hue, worst_dark, 3.0, 0.5, 0.03, darker=False)  # on dark
    # brand
    r_l['brand'] = r_d['brand'] = main  # fill colour is shared; white text sits on it in both modes
    r_l['brand_hover'] = r_d['brand_hover'] = color_from_hex_free(main.L - 0.035, main.C, seed)  # hover
    r_l['brand_pressed'] = r_d['brand_pressed'] = color_from_hex_free(main.L - 0.07, main.C, seed)  # pressed
    r_l['brand_tint'] = color_from_hex_free(0.905, 0.040, seed)  # selection and active backgrounds (light)
    r_d['brand_tint'] = color_from_hex_free(0.340, 0.070, seed)  # selection and active backgrounds (dark)
    r_l['brand_text'] = solve_text_on(seed, r_l['brand_tint'], 4.5, 0.8, 0.2)  # brand colour as text: passes on the tint too (the darker light background)
    r_d['brand_text'] = solve_text_on(seed, r_d['brand_tint'], 4.5, 0.8, 0.2, darker=False)  # same on dark (the tint is the lighter dark background)
    r_l['on_brand'] = r_d['on_brand'] = Color(1.0, 0.0, 0.0)  # white text on brand fills
    # accent: reserved for the primary action of each screen
    r_l['accent'] = r_d['accent'] = accent  # fill colour shared by both modes
    r_l['accent_hover'] = r_d['accent_hover'] = color_from_hex_free(accent.L - 0.035, accent.C, accent.h)  # hover
    r_l['accent_pressed'] = r_d['accent_pressed'] = color_from_hex_free(accent.L - 0.07, accent.C, accent.h)  # pressed
    r_l['on_accent'] = r_d['on_accent'] = Color(1.0, 0.0, 0.0)  # white text on the accent
    # focus ring: the text colour itself, so it is visible on every fill and surface
    r_l['focus'], r_d['focus'] = r_l['text'], r_d['text']  # highest contrast available
    # semantic colours (used with an icon and a word, never alone)
    for name, hue in semantic_hue.items():  # four statuses
        r_l[name] = solve_text_on(hue, worst_light, 4.5, 0.85, 0.2)  # readable on light bands
        r_d[name] = solve_text_on(hue, worst_dark, 4.5, 0.85, 0.2, darker=False)  # readable on dark layers
    danger = solve_fill(semantic_hue['error'], MAIN_CHROMA_SHARE)  # red fill with white text at 4.5:1 (destructive confirm button)
    r_l['danger'] = r_d['danger'] = danger  # shared by both modes
    r_l['danger_hover'] = r_d['danger_hover'] = color_from_hex_free(danger.L - 0.035, danger.C, danger.h)  # hover
    r_l['on_danger'] = r_d['on_danger'] = Color(1.0, 0.0, 0.0)  # white text on the danger fill
    r_l['error_tint'] = color_from_hex_free(0.890, 0.050, semantic_hue['error'])  # hold-to-confirm fill (light)
    r_d['error_tint'] = color_from_hex_free(0.400, 0.100, semantic_hue['error'])  # hold-to-confirm fill (dark)
    # chart palette (+137.5 degrees per step spreads hues evenly): used for Markdown syntax colours
    chart_hues = [(seed + 137.5 * i) % 360 for i in range(5)]  # five well separated hues
    chart_names = ['chart_heading', 'chart_list', 'chart_code', 'chart_table', 'chart_link']  # their roles
    for name, hue in zip(chart_names, chart_hues):  # one tone per hue and mode
        r_l[name] = solve_text_on(hue, light['raised'], 4.5, 0.85, 0.17)  # readable on the light editor panes
        r_d[name] = solve_text_on(hue, dark['raised'], 4.5, 0.85, 0.17, darker=False)  # and on the dark panes
    return {'main': main, 'accent': accent, 'neutral': neutral, 'brand': brand, 'roles': roles,
            'chart_hues': chart_hues, 'semantic_hue': semantic_hue}  # everything the exporters need


# --------------------------------------------------------------------------
# Non-colour tokens
# --------------------------------------------------------------------------
SPACE = {'1': 4, '2': 8, '3': 12, '4': 16, '5': 24, '6': 32, '7': 48}  # spacing scale in px (4-pt grid)
TYPE = {'caption': 12, 'body': 14, 'lead': 16, 'heading': 20, 'title': 26, 'mono': 13}  # type scale in px
RADIUS = {'control': 8, 'surface': 14}  # two radii: small controls, larger panes (not one radius for everything)
SIZE = {'hit': 44, 'sidebar': 288, 'row': 64, 'toast_w': 340, 'toast_h': 60}  # layout constants in px
ROLE_NOTES = {  # one-line meaning of every role token (written as comments into tokens.py)
    'surface': 'page background (about 60 percent of the window)',
    'surface_2': 'secondary bands: sidebar, toolbar, alternate list rows (about 30 percent)',
    'raised': 'editor panes and toasts, one layer above the page',
    'text': 'primary text', 'text_muted': 'secondary text, still 4.5:1 on every band',
    'border': 'decorative dividers', 'border_strong': 'outline of controls and panes (3:1 for UI parts)',
    'brand': 'selected tab bar, switches on, progress (white text on it)', 'brand_hover': 'brand fill under the pointer',
    'brand_pressed': 'brand fill while pressed', 'brand_text': 'brand colour used as text or a stroke on a surface',
    'brand_tint': 'selection and active-row background', 'on_brand': 'text on brand fills',
    'accent': 'primary action of each screen only (about 10 percent)', 'accent_hover': 'accent fill under the pointer',
    'accent_pressed': 'accent fill while pressed', 'on_accent': 'text on the accent',
    'focus': 'keyboard focus ring', 'success': 'success text and icons', 'warning': 'warning text and icons',
    'error': 'error text and icons', 'info': 'information text and icons',
    'danger': 'destructive confirm button (white text on it)', 'danger_hover': 'danger fill under the pointer', 'on_danger': 'text on the danger fill',
    'error_tint': 'soft red tint for destructive emphasis',
    'chart_heading': 'Markdown heading lines', 'chart_list': 'list markers', 'chart_code': 'code blocks',
    'chart_table': 'table rows', 'chart_link': 'links and e-mail addresses'}


# --------------------------------------------------------------------------
# Contrast checks
# --------------------------------------------------------------------------
def run_checks(data: dict) -> list:
    """Return (label, ratio, required, ok) for every key pair; the build fails if one is not ok."""
    results = []  # collected rows
    for mode in ('light', 'dark'):  # both appearances
        r = data['roles'][mode]  # role tokens of this mode
        bands = [('surface', r['surface']), ('surface_2', r['surface_2']), ('raised', r['raised'])]  # backgrounds in use
        pairs = []  # (label, foreground, background, required ratio)
        for band_name, band in bands:  # text and status colours must pass on all three bands
            pairs += [(f'text on {band_name}', r['text'], band, 4.5), (f'text_muted on {band_name}', r['text_muted'], band, 4.5),
                      (f'brand_text on {band_name}', r['brand_text'], band, 4.5),
                      (f'border_strong on {band_name} (UI)', r['border_strong'], band, 3.0)]  # text and UI outline
            pairs += [(f'{n} on {band_name}', r[n], band, 4.5) for n in ('success', 'warning', 'error', 'info')]  # status
        pairs += [('on_brand on brand', r['on_brand'], r['brand'], 4.5), ('on_accent on accent', r['on_accent'], r['accent'], 4.5),
                  ('on_accent on accent_hover', r['on_accent'], r['accent_hover'], 4.5),
                  ('on_accent on accent_pressed', r['on_accent'], r['accent_pressed'], 4.5),
                  ('on_brand on brand_hover', r['on_brand'], r['brand_hover'], 4.5),
                  ('accent on surface (UI part)', r['accent'], r['surface'], 3.0),
                  ('brand on surface (UI part)', r['brand'], r['surface'], 3.0),
                  ('focus on brand (ring beside a fill)', r['focus'], r['brand'], 3.0),
                  ('focus on accent (ring beside a fill)', r['focus'], r['accent'], 3.0),
                  ('on_danger on danger', r['on_danger'], r['danger'], 4.5), ('on_danger on danger_hover', r['on_danger'], r['danger_hover'], 4.5),
                  ('danger on surface (UI part)', r['danger'], r['surface'], 3.0), ('focus on danger (ring beside a fill)', r['focus'], r['danger'], 3.0),
                  ('text on brand_tint', r['text'], r['brand_tint'], 4.5), ('brand_text on brand_tint', r['brand_text'], r['brand_tint'], 4.5), ('text on error_tint', r['text'], r['error_tint'], 4.5)]  # fills
        pairs += [(f'{n} on raised (editor)', r[n], r['raised'], 4.5) for n in
                  ('chart_heading', 'chart_list', 'chart_code', 'chart_table', 'chart_link')]  # syntax colours on the panes
        for label, fg, bg, need in pairs:  # evaluate each pair
            ratio = fg.on(bg)  # measured contrast
            results.append((f'{mode}: {label}', ratio, need, ratio >= need))  # store the verdict
    return results  # all verdicts


# --------------------------------------------------------------------------
# Exporters
# --------------------------------------------------------------------------
def css_name(key: str) -> str:
    """Role key to CSS custom property name (surface_2 -> --surface-2)."""
    return '--' + key.replace('_', '-')  # underscores become hyphens


def write_tokens_py(palettes: dict) -> None:
    """Write txt2md/gui/tokens.py: every palette plus the scales the window imports (every line commented)."""
    lines = ['"""Design tokens (GENERATED by tools/make_tokens.py: edit that script, not this file)."""', '',  # header
             f'SEEDS = {SEEDS!r}  # OKLCH seed hue of every accent preset offered in Settings',
             f'DEFAULT_PALETTE = {DEFAULT_PALETTE!r}  # preset used until the person chooses another one', '',
             'PALETTES = {  # preset name -> role tokens of the light and the dark appearance (hex strings)']  # container
    for name, data in palettes.items():  # one block per preset
        lines.append(f'    {name!r}: {{  # seed hue {SEEDS[name]:g}')  # preset header
        for mode in ('light', 'dark'):  # two appearances
            lines.append(f"        '{mode}': {{  # {mode} appearance")  # appearance header
            for key, color in data['roles'][mode].items():  # each role
                lines.append(f"            '{key}': '{color.hex}',  # {ROLE_NOTES[key]}")  # one commented entry
            lines.append('        },')  # close the appearance
        lines.append('    },')  # close the preset
    lines += ['}', '',  # close PALETTES
              f'SPACE = {SPACE!r}  # spacing scale in px (4-pt grid), keys are steps',
              f'TYPE = {TYPE!r}  # type scale in px: caption, body, lead, heading, title, mono',
              f'RADIUS = {RADIUS!r}  # corner radii in px: small controls, larger surfaces',
              f'SIZE = {SIZE!r}  # fixed layout sizes in px (hit target 44, sidebar, list row, toast)', '']  # scales
    (ROOT / 'txt2md' / 'gui' / 'tokens.py').write_text('\n'.join(lines), encoding='utf-8')  # save


def write_css(palettes: dict) -> None:
    """Write design/tokens.css: the default palette on :root (dark by attribute or system preference) and the others by data-palette."""
    def block(data: dict, mode: str, indent: str) -> list:  # role variables of one mode
        return [f'{indent}{css_name(k)}: {c.hex};  /* {c.oklch} */' for k, c in data['roles'][mode].items()]  # one per role
    base = palettes[DEFAULT_PALETTE]  # the default palette
    out = ['/* GENERATED by tools/make_tokens.py */', ':root {']  # file header, light defaults
    for name, color in base['neutral'].items():  # neutral ramp
        out.append(f'  --neutral-{name[1:]}: {color.hex};  /* {color.oklch} */')  # primitive
    for name, color in base['brand'].items():  # brand ramp
        out.append(f'  --brand-{name[1:]}: {color.hex};  /* {color.oklch} */')  # primitive
    out += block(base, 'light', '  ')  # roles for light mode
    out += [f'  --space-{k}: {v}px;' for k, v in SPACE.items()]  # spacing tokens
    out += [f'  --text-{k}: {v}px;' for k, v in TYPE.items()]  # type size tokens
    out += [f'  --radius-{k}: {v}px;' for k, v in RADIUS.items()]  # radius tokens
    out += ['}', '', ':root[data-theme="dark"] {'] + block(base, 'dark', '  ') + ['}', '',  # explicit dark theme
            '@media (prefers-color-scheme: dark) {', '  :root:not([data-theme="light"]) {'] + block(base, 'dark', '    ') + ['  }', '}', '']  # system dark
    for name, data in palettes.items():  # the other accent presets override the colour roles
        if name == DEFAULT_PALETTE:  # already written above
            continue  # skip it
        key = name.lower()  # attribute value
        out += [f':root[data-palette="{key}"] {{'] + block(data, 'light', '  ') + ['}', '',  # light variant
                f':root[data-palette="{key}"][data-theme="dark"] {{'] + block(data, 'dark', '  ') + ['}', '']  # dark variant
    (ROOT / 'design' / 'tokens.css').write_text('\n'.join(out), encoding='utf-8')  # save


def write_json(palettes: dict) -> None:
    """Write design/tokens.json (default palette in detail, every palette's roles, scales)."""
    def entry(c: Color) -> dict:  # one colour as JSON
        return {'hex': c.hex, 'oklch': c.oklch, 'hsb': list(c.hsb)}  # same facts as the report
    base = palettes[DEFAULT_PALETTE]  # the default palette
    payload = {'seed_hue': SEED_HUE, 'main': entry(base['main']), 'accent': entry(base['accent']),
               'neutral': {k: entry(v) for k, v in base['neutral'].items()},
               'brand': {k: entry(v) for k, v in base['brand'].items()},
               'roles': {m: {k: entry(v) for k, v in base['roles'][m].items()} for m in ('light', 'dark')},
               'palettes': {n: {'seed_hue': SEEDS[n], 'main': entry(d['main']), 'accent': entry(d['accent']),
                                'roles': {m: {k: entry(v) for k, v in d['roles'][m].items()} for m in ('light', 'dark')}}
                            for n, d in palettes.items()},
               'space': SPACE, 'type': TYPE, 'radius': RADIUS, 'size': SIZE}  # whole system
    (ROOT / 'design' / 'tokens.json').write_text(json.dumps(payload, indent=2), encoding='utf-8')  # save


def write_report(palettes: dict, checks: dict) -> None:
    """Write design/PALETTE.md: the default palette in full (OKLCH, HSB, hex, contrast) and a summary of every preset."""
    data = palettes[DEFAULT_PALETTE]  # the default palette
    def row(name: str, c: Color) -> str:  # one table row
        return f'| {name} | `{c.oklch}` | {c.hsb[0]}, {c.hsb[1]}%, {c.hsb[2]}% | `{c.hex}` |'  # four columns
    head = ['| Token | OKLCH | HSB | Hex |', '| --- | --- | --- | --- |']  # table header
    out = ['# txt2md palette', '',
           f'Default seed hue {SEED_HUE:g} ({DEFAULT_PALETTE}). Generated by `tools/make_tokens.py`.', '',
           f'- Main (brand fill, white text {data["main"].on(Color(1, 0, 0)):.2f}:1): `{data["main"].oklch}` `{data["main"].hex}`',
           f'- Accent (seed +150 or -150, the one that fits sRGB at chroma 0.15 or more): '
           f'`{data["accent"].oklch}` `{data["accent"].hex}`, used for the primary action of each screen only',
           '- Light surface `n50` (L 0.972), Light-2 `n100` (L 0.920), Dark `n900` (L 0.215, off-black)',
           '- Neutrals keep the seed hue (it is outside 20 to 60, so no warm shift is needed)',
           '- Proportions: about 60 percent surface, 30 percent secondary bands (sidebar, toolbar, alternate rows), 10 percent accent', '',
           '## Accent presets (Settings > Appearance)', '', '| Preset | Seed hue | Main | Accent | Contrast checks passed |', '| --- | --- | --- | --- | --- |']  # summary
    for name, d in palettes.items():  # one row per preset
        passed = sum(1 for c in checks[name] if c[3])  # passing checks
        out.append(f'| {name} | {SEEDS[name]:g} | `{d["main"].hex}` | `{d["accent"].hex}` | {passed} of {len(checks[name])} |')  # row
    out += ['', '## Neutral ramp (12 steps)', ''] + head + [row(k, v) for k, v in data['neutral'].items()]  # neutrals
    out += ['', '## Brand ramp (10 steps, b500 is Main)', ''] + head + [row(k, v) for k, v in data['brand'].items()]  # brand
    for mode in ('light', 'dark'):  # role tokens of each mode
        out += ['', f'## Role tokens, {mode} mode', ''] + head + [row(k, v) for k, v in data['roles'][mode].items()]  # roles
    out += ['', '## Contrast checks of the default palette (text needs 4.5:1, UI parts and large text 3:1)', '',
            '| Pair | Ratio | Needs | Result |', '| --- | --- | --- | --- |']  # contrast table header
    out += [f'| {label} | {ratio:.2f}:1 | {need:g}:1 | {"pass" if ok else "FAIL"} |' for label, ratio, need, ok in checks[DEFAULT_PALETTE]]  # rows
    (ROOT / 'design' / 'PALETTE.md').write_text('\n'.join(out) + '\n', encoding='utf-8')  # save


def main() -> int:
    """Build every palette, check contrast, write all exports; exit code 1 when a check fails."""
    (ROOT / 'design').mkdir(exist_ok=True)  # output folder for the exports
    palettes = {name: build(seed) for name, seed in SEEDS.items()}  # compute every preset
    checks = {name: run_checks(data) for name, data in palettes.items()}  # verify contrast of each
    failed = [(n, c) for n, cs in checks.items() for c in cs if not c[3]]  # pairs below their requirement
    write_tokens_py(palettes)  # Python module for the window
    write_css(palettes)  # CSS variables
    write_json(palettes)  # JSON tokens
    write_report(palettes, checks)  # human-readable report
    for name, data in palettes.items():  # one summary line per preset
        print(f'{name:7} Main {data["main"].hex}  Accent {data["accent"].hex}  {sum(c[3] for c in checks[name])} of {len(checks[name])} checks pass')  # summary
    for name, (label, ratio, need, _ok) in failed:  # list every failure
        print(f'  FAIL {name} {label}: {ratio:.2f} < {need:g}')  # detail
    return 1 if failed else 0  # non-zero when something must be fixed


if __name__ == '__main__':  # python tools/make_tokens.py
    sys.exit(main())  # hand the exit code to the shell
