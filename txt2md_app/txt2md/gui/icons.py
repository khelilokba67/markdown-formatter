"""Small icons drawn at run time (no image files to ship): currently the settings gear."""

import math  # tooth angles

import customtkinter as ctk  # CTkImage
from PIL import Image, ImageDraw  # drawing (Pillow is installed together with customtkinter)

from .theme import DARK, LIGHT  # live colour dictionaries of the active palette


def _gear(size_px: int, color: str) -> Image.Image:
    """One gear glyph as an RGBA image of size_px x size_px (drawn at 8x and scaled down for smooth edges)."""
    big = size_px * 8  # supersampled canvas edge
    mask = Image.new('L', (big, big), 0)  # grey mask: 255 where the gear is
    pen = ImageDraw.Draw(mask)  # drawing context
    centre = big / 2  # middle of the canvas
    outer, root, teeth = big * 0.47, big * 0.34, 8  # tooth tip radius, radius between teeth, number of teeth
    points = []  # outline of the gear
    for i in range(teeth):  # one tooth after another
        base = i * 2 * math.pi / teeth  # direction of this tooth
        step = 2 * math.pi / teeth  # angle between two teeth
        for angle, radius in ((base - 0.30 * step, root), (base - 0.17 * step, outer), (base + 0.17 * step, outer), (base + 0.30 * step, root)):  # tooth flank, tip, tip, flank
            points.append((centre + radius * math.cos(angle), centre + radius * math.sin(angle)))  # outline point
        for fraction in (0.45, 0.60, 0.75):  # the rim between this tooth and the next follows the root circle
            angle = base + fraction * step  # intermediate direction
            points.append((centre + root * math.cos(angle), centre + root * math.sin(angle)))  # rim point
    pen.polygon(points, fill=255)  # the toothed disc
    hole = big * 0.16  # radius of the centre hole
    pen.ellipse((centre - hole, centre - hole, centre + hole, centre + hole), fill=0)  # cut the hole
    rgb = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))  # '#rrggbb' to numbers
    glyph = Image.new('RGBA', (big, big), rgb + (0,))  # solid colour layer
    glyph.putalpha(mask)  # the mask becomes the transparency
    return glyph.resize((size_px, size_px), Image.LANCZOS)  # smooth downscale


def gear_image(size: int = 20) -> ctk.CTkImage:
    """CTkImage of the gear in the text colour of both appearances (rendered at 2x for high-DPI screens)."""
    return ctk.CTkImage(light_image=_gear(size * 2, LIGHT['text']), dark_image=_gear(size * 2, DARK['text']), size=(size, size))  # drawn at logical size
