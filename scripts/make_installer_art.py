"""Generate the bitmap artwork used by the Inno Setup wizard."""
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "installer" / "art"
OUT.mkdir(parents=True, exist_ok=True)


def font(size, bold=False):
    name = "segoeuib.ttf" if bold else "segoeui.ttf"
    try:
        return ImageFont.truetype(str(Path("C:/Windows/Fonts") / name), size)
    except OSError:
        return ImageFont.load_default(size=size)


def artwork(width, height):
    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)
    for y in range(height):
        draw.line((0, y, width, y), fill=(7 + y * 5 // height, 19 + y * 17 // height, 32 + y * 23 // height))
    return image, draw


image, draw = artwork(164, 314)
for x in range(0, 164, 16):
    draw.line((x, 0, x, 314), fill="#173449")
for y in range(0, 314, 16):
    draw.line((0, y, 164, y), fill="#173449")
for phase, color in ((0, "#16d9ef"), (1.8, "#277ab9")):
    points = [(x, 170 + 34 * math.sin(x / 27 + phase)) for x in range(164)]
    draw.line(points, fill=color, width=2)
icon = Image.open(ROOT / "assets/lrnmath.ico").convert("RGBA").resize((48, 48), Image.Resampling.LANCZOS)
image.paste(icon, (58, 35), icon)
draw.text((82, 92), "LrnMath", font=font(20, True), fill="#e8f7ff", anchor="mt")
draw.text((82, 267), "DESKTOP", font=font(11, True), fill="#65dce9", anchor="mt")
image.save(OUT / "wizard.bmp")
small, draw = artwork(55, 55)
small.paste(icon, (4, 4), icon)
small.save(OUT / "wizard-small.bmp")
