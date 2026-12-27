"""Draws the app icon (run: python tools/make_icon.py) and writes txt2md/assets/icon.png and icon.ico."""

from pathlib import Path  # output paths

from PIL import Image, ImageDraw  # drawing (Pillow)

ROOT = Path(__file__).resolve().parent.parent  # project folder
ASSETS = ROOT / 'txt2md' / 'assets'  # where the app looks for its icons
BRAND = (0x30, 0x77, 0xCD, 255)  # Main brand colour from design/PALETTE.md (#3077cd)
WHITE = (255, 255, 255, 255)  # glyph colour
BIG = 1024  # drawing size; everything is drawn large and scaled down for smooth edges


def draw_icon() -> Image.Image:
    """Rounded brand tile with a white # (the Markdown heading mark)."""
    image = Image.new('RGBA', (BIG, BIG), (0, 0, 0, 0))  # transparent canvas
    pen = ImageDraw.Draw(image)  # drawing context
    pen.rounded_rectangle((32, 32, BIG - 32, BIG - 32), radius=230, fill=BRAND)  # the tile (rounded square)
    stroke = 92  # thickness of the # bars
    left, right, top, bottom = 290, BIG - 290, 270, BIG - 270  # extent of the glyph
    for x in (400, BIG - 400):  # the two vertical bars, slightly slanted like italic type
        pen.line((x + 38, top, x - 38, bottom), fill=WHITE, width=stroke)  # slanted bar
        pen.ellipse((x + 38 - stroke / 2, top - stroke / 2, x + 38 + stroke / 2, top + stroke / 2), fill=WHITE)  # round top cap
        pen.ellipse((x - 38 - stroke / 2, bottom - stroke / 2, x - 38 + stroke / 2, bottom + stroke / 2), fill=WHITE)  # round bottom cap
    for y in (430, BIG - 430):  # the two horizontal bars
        pen.line((left, y, right, y), fill=WHITE, width=stroke)  # bar
        pen.ellipse((left - stroke / 2, y - stroke / 2, left + stroke / 2, y + stroke / 2), fill=WHITE)  # round left cap
        pen.ellipse((right - stroke / 2, y - stroke / 2, right + stroke / 2, y + stroke / 2), fill=WHITE)  # round right cap
    return image  # finished artwork


def main() -> None:
    """Write the PNG used inside the window and the multi-size ICO used by the .exe and the taskbar."""
    ASSETS.mkdir(parents=True, exist_ok=True)  # make sure the folder exists
    art = draw_icon()  # artwork at 1024 px
    art.resize((256, 256), Image.LANCZOS).save(ASSETS / 'icon.png')  # 256 px PNG (sidebar logo, Linux and macOS window icon)
    art.save(ASSETS / 'icon.ico', sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])  # Windows icon with 7 sizes
    print('wrote', ASSETS / 'icon.png', 'and', ASSETS / 'icon.ico')  # confirmation


if __name__ == '__main__':  # python tools/make_icon.py
    main()  # draw and save
