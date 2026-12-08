"""Generates the CarLearn brand assets from one motif definition.

The icon shows a steering wheel whose hub carries a blue audio wave (learning by listening in the car).
Style and colours follow the harrybin logo (dark gradients, 45 degree long shadow, slate shapes, one blue
round-capped line); the harrybin logo itself is not part of the app.

    uv run --with resvg-py --with pillow python tools/brand/icons.py

Keep `core/designsystem/src/main/res/drawable/ic_launcher_*.xml` in sync when changing the geometry.
"""

import io
from pathlib import Path

import resvg_py
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
DESIGN = ROOT / "docs/design"
FONTS = [str(p) for p in (ROOT / "core/designsystem/src/main/res/font").glob("*.ttf")]

BLUE = "#27bbed"
INK = "#0c0e16"

DEFS = """<defs>
<linearGradient id="bg" x1="0" x2="1" y1="0" y2="1"><stop stop-color="#1a1b24"/><stop offset="1" stop-color="#06080e"/></linearGradient>
<linearGradient id="disc" x1="0" x2="1" y1="0" y2="1"><stop stop-color="#202129"/><stop offset="1" stop-color="#181a23"/></linearGradient>
<linearGradient id="slate" gradientUnits="userSpaceOnUse" x1="32" x2="76" y1="32" y2="76"><stop stop-color="#454655"/><stop offset="1" stop-color="#30313d"/></linearGradient>
<clipPath id="clip"><circle cx="54" cy="54" r="32"/></clipPath>
</defs>"""

# 108-unit adaptive-icon grid, centre (54,54); everything stays inside the 66-unit safe zone (r <= 33).
DISC = '<circle cx="54" cy="54" r="32" fill="url(#disc)"/>'
SHADOW = '<path clip-path="url(#clip)" d="M72.38 35.62 132.38 95.62 95.62 132.38 35.62 72.38Z" fill="#0c101b" opacity=".8"/>'
WHEEL = (
    '<circle cx="54" cy="54" r="22" fill="none" stroke="url(#slate)" stroke-width="7"/>'
    '<path d="M33 51h5v6h-5zM70 51h5v6h-5zM50.5 64h7v12h-7z" fill="url(#slate)"/>'
    '<rect x="37" y="43" width="34" height="22" rx="11" fill="url(#slate)"/>'
)
HUB = f'<rect x="40.5" y="46.5" width="27" height="15" rx="7.5" fill="{INK}"/>'
WAVE_D = "M46 52.5v3M50 50v8M54 47.5v13M58 50v8M62 52.5v3"
WAVE = f'<path d="{WAVE_D}" stroke="{BLUE}" stroke-width="2.8" stroke-linecap="round"/>'
MOTIF = DISC + SHADOW + WHEEL + HUB + WAVE

BARS = ((46, 52.5, 55.5), (50, 50, 58), (54, 47.5, 60.5), (58, 50, 58), (62, 52.5, 55.5))
# Solid hub with the wave bars cut out (even-odd), so the monochrome icon needs no second colour.
HUB_MONO_D = "M48 43h12a11 11 0 0 1 0 22H48a11 11 0 0 1 0-22z" + "".join(
    f"M{x - 1.4:g} {y1:g}a1.4 1.4 0 0 1 2.8 0v{y2 - y1:g}a1.4 1.4 0 0 1-2.8 0z" for x, y1, y2 in BARS
)

MONO = (
    '<circle cx="54" cy="54" r="22" fill="none" stroke="#fff" stroke-width="7"/>'
    '<path d="M33 51h5v6h-5zM70 51h5v6h-5zM50.5 64h7v12h-7z" fill="#fff"/>'
    f'<path fill="#fff" fill-rule="evenodd" d="{HUB_MONO_D}"/>'
)


def svg(view: str, size: int, body: str, label: str = "CarLearn") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}" width="{size}" height="{size}" role="img" '
        f'aria-label="{label}">{DEFS}{body}</svg>\n'
    )


LOGO = svg("0 0 108 108", 432, '<rect width="108" height="108" fill="url(#bg)"/>' + MOTIF)
MONOCHROME = svg("0 0 108 108", 432, MONO, "CarLearn monochrom")
# Play Store: full bleed square, Play applies its own mask; motif scaled up around the centre.
PLAY = svg("14 14 80 80", 512, '<rect x="14" y="14" width="80" height="80" fill="url(#bg)"/>' + MOTIF)
# Windows: transparent corners, rounded tile.
WINDOWS = svg("20 20 68 68", 256, '<rect x="20" y="20" width="68" height="68" rx="15" fill="url(#bg)"/>' + MOTIF)

FEATURE = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 500" width="1024" height="500" role="img" aria-label="CarLearn Feature Graphic">
{DEFS}
<rect width="1024" height="500" fill="url(#bg)"/>
<g stroke="{BLUE}" stroke-opacity="0.14" stroke-width="10" stroke-linecap="round">
<path d="M560 300v60M600 270v120M640 240v180M680 280v100M720 310v40M760 260v140M800 230v200M840 270v120M880 300v60M920 285v90M960 310v40"/>
</g>
<g transform="translate(205 250) scale(5.4) translate(-54 -54)">{MOTIF}</g>
<text x="400" y="200" font-family="Atkinson Hyperlegible, sans-serif" font-size="92" font-weight="700" fill="#E8EAF0">Car<tspan fill="{BLUE}">Learn</tspan></text>
<text x="404" y="262" font-family="Atkinson Hyperlegible, sans-serif" font-size="34" fill="#A4A7B5">Zertifikate lernen – unterwegs hören,</text>
<text x="404" y="306" font-family="Atkinson Hyperlegible, sans-serif" font-size="34" fill="#A4A7B5">zu Hause verstehen.</text>
<rect x="404" y="340" width="324" height="44" rx="22" fill="{BLUE}"/>
<text x="566" y="370" text-anchor="middle" font-family="Atkinson Hyperlegible, sans-serif" font-size="22" font-weight="700" fill="#06080E">Android-App · Handy &amp; Auto</text>
</svg>
"""


def render(markup: str, width: int, height: int | None = None) -> Image.Image:
    data = resvg_py.svg_to_bytes(svg_string=markup, width=width, height=height or width, font_files=FONTS)
    return Image.open(io.BytesIO(bytes(data))).convert("RGBA")


def launcher(markup: str, size: int, shape: str) -> Image.Image:
    """Simulates a launcher mask over the visible 72/108 of an adaptive icon."""
    full = render(markup, size * 108 // 72)
    o = (full.size[0] - size) // 2
    crop = full.crop((o, o, o + size, o + size))
    mask = Image.new("L", (size * 4, size * 4), 0)
    d = ImageDraw.Draw(mask)
    if shape == "circle":
        d.ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    else:
        d.rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), radius=size, fill=255)
    crop.putalpha(mask.resize((size, size), Image.LANCZOS))
    return crop


def themed(size: int) -> Image.Image:
    """Material You themed icon preview: tinted background plus the monochrome layer."""
    tile = svg("0 0 108 108", 432, '<rect width="108" height="108" fill="#cfe6f1"/>' + MONO.replace('"#fff"', '"#004c6b"'))
    return launcher(tile, size, "circle")


def main() -> None:
    for name, markup in {
        "logo.svg": LOGO,
        "logo-monochrome.svg": MONOCHROME,
        "play-icon.svg": PLAY,
        "carlearn-windows.svg": WINDOWS,
        "feature-graphic.svg": FEATURE,
    }.items():
        (DESIGN / name).write_text(markup, encoding="utf-8", newline="\n")
    render(PLAY, 512).convert("RGB").save(DESIGN / "play-icon-512.png", optimize=True)
    render(FEATURE, 1024, 500).convert("RGB").save(DESIGN / "feature-graphic-1024x500.png", optimize=True)
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    render(WINDOWS, 256).save(DESIGN / "carlearn.ico", sizes=[(s, s) for s in sizes])

    previews = DESIGN / "previews"
    previews.mkdir(exist_ok=True)
    sheet = Image.new("RGBA", (980, 300), "#f4f5f8")
    x = 20
    for img in (launcher(LOGO, 192, "circle"), launcher(LOGO, 192, "squircle"), themed(192)):
        sheet.alpha_composite(img, (x, 20))
        x += 212
    for px in (48, 32):
        sheet.alpha_composite(launcher(LOGO, px, "circle"), (x, 20))
        sheet.alpha_composite(launcher(LOGO, px, "squircle"), (x, 90))
        sheet.alpha_composite(themed(px), (x, 160))
        x += 70
    for i, px in enumerate((16, 24, 32, 48)):
        sheet.alpha_composite(render(WINDOWS, px), (20 + i * 60, 240))
    sheet.save(previews / "launcher-icons.png")
    launcher(LOGO, 192, "circle").save(previews / "launcher-round.png")
    launcher(LOGO, 192, "squircle").save(previews / "launcher-squircle.png")
    themed(192).save(previews / "themed-icon.png")


main()
