"""Generates the LearnOnTheRoad brand assets from one motif definition.

An open book and blue audio wave sit on a grey disc; only the space outside the disc is transparent.
Dark gradients, slate surfaces and one blue accent form the app's own visual identity.

    uv run --with resvg-py --with pillow python tools/brand/icons.py

Keep `core/designsystem/src/main/res/drawable/ic_launcher_*.xml` in sync when changing the geometry.
"""

import io
import shutil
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
SHADOW = '<path clip-path="url(#clip)" d="M72 48 116 92 90 118 36 70Z" fill="#0c101b" opacity=".8"/>'
BOOK_D = "M33 49Q44 45 54 51Q64 45 75 49V71Q64 67 54 73Q44 67 33 71Z"
BOOK = (
    f'<path d="{BOOK_D}" fill="url(#slate)" stroke="#858995" stroke-width="1.2" stroke-linejoin="round"/>'
    f'<path d="M54 52v19M38 56q6-2 11 1M38 62q6-2 11 1M59 57q5-3 11-1M59 63q5-3 11-1" '
    f'fill="none" stroke="{INK}" stroke-width="2" stroke-linecap="round"/>'
)
WAVE_D = "M42 39v3M48 35v10M54 31v16M60 35v10M66 39v3"
WAVE = f'<path d="{WAVE_D}" stroke="{BLUE}" stroke-width="3.2" stroke-linecap="round"/>'
MOTIF = DISC + SHADOW + BOOK + WAVE

MONO = (
    f'<path d="{BOOK_D}M54 52v19" fill="none" stroke="#fff" stroke-width="3" stroke-linejoin="round"/>'
    f'<path d="{WAVE_D}" stroke="#fff" stroke-width="3.2" stroke-linecap="round"/>'
)


def svg(view: str, size: int, body: str, label: str = "LearnOnTheRoad") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}" width="{size}" height="{size}" role="img" '
        f'aria-label="{label}">{DEFS}{body}</svg>\n'
    )


LOGO = svg("0 0 108 108", 432, MOTIF)
MONOCHROME = svg("0 0 108 108", 432, MONO, "LearnOnTheRoad monochrom")
# Explicit branding choice: retain the disc and transparency outside it, including the Play export.
PLAY = svg("14 14 80 80", 512, MOTIF)
TRANSPARENT = svg("14 14 80 80", 512, MOTIF, "LearnOnTheRoad transparent")
# Windows uses the same disc, with transparent corners.
WINDOWS = svg("20 20 68 68", 256, MOTIF)

FEATURE = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 500" width="1024" height="500" role="img" aria-label="LearnOnTheRoad Feature Graphic">
{DEFS}
<rect width="1024" height="500" fill="url(#bg)"/>
<g stroke="{BLUE}" stroke-opacity="0.14" stroke-width="10" stroke-linecap="round">
<path d="M560 300v60M600 270v120M640 240v180M680 280v100M720 310v40M760 260v140M800 230v200M840 270v120M880 300v60M920 285v90M960 310v40"/>
</g>
<g transform="translate(174 250) scale(4.4) translate(-54 -54)">{MOTIF}</g>
<text x="340" y="190" font-family="Atkinson Hyperlegible, sans-serif" font-size="62" font-weight="700" fill="#E8EAF0">Learn<tspan fill="{BLUE}">OnTheRoad</tspan></text>
<text x="344" y="256" font-family="Atkinson Hyperlegible, sans-serif" font-size="34" fill="#E8EAF0">Dein Wissen. Dein Tempo.</text>
<text x="344" y="306" font-family="Atkinson Hyperlegible, sans-serif" font-size="30" fill="#A4A7B5">Hörbücher und Grafiken zum Lernen.</text>
<rect x="344" y="342" width="608" height="46" rx="23" fill="{BLUE}"/>
<text x="648" y="373" text-anchor="middle" font-family="Atkinson Hyperlegible, sans-serif" font-size="24" font-weight="700" fill="#06080E">Am Handy lernen · unterwegs weiterhören</text>
</svg>
"""


# Windows Studio startup splash (PyInstaller bootloader). Fully opaque: the Tk splash only supports a
# magenta colour key, which would fringe antialiased edges. The bootloader draws the status text at y=300.
SPLASH = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 560 340" width="560" height="340" role="img" aria-label="LearnOnTheRoad Studio">
{DEFS}
<rect width="560" height="340" fill="url(#bg)"/>
<g stroke="{BLUE}" stroke-opacity="0.12" stroke-width="7" stroke-linecap="round">
<path d="M330 180v40M358 160v80M386 140v120M414 165v70M442 150v100M470 170v60M498 185v30"/>
</g>
<g transform="translate(280 112) scale(2.6) translate(-54 -54)">{MOTIF}</g>
<circle cx="280" cy="112" r="84" fill="none" stroke="#3a3b47" stroke-width="2"/>
<text x="280" y="232" text-anchor="middle" font-family="Atkinson Hyperlegible, sans-serif" font-size="34" font-weight="700" fill="#E8EAF0">Learn<tspan fill="{BLUE}">OnTheRoad</tspan> Studio</text>
<rect x="200" y="258" width="160" height="4" rx="2" fill="{BLUE}"/>
<rect y="336" width="560" height="4" fill="{BLUE}"/>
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
        "logo-transparent.svg": TRANSPARENT,
        "learnontheroad-windows.svg": WINDOWS,
        "feature-graphic.svg": FEATURE,
    }.items():
        (DESIGN / name).write_text(markup, encoding="utf-8", newline="\n")
    render(PLAY, 512).save(DESIGN / "play-icon-512.png", optimize=True)
    render(TRANSPARENT, 512).save(DESIGN / "logo-transparent-512.png", optimize=True)
    render(FEATURE, 1024, 500).convert("RGB").save(DESIGN / "feature-graphic-1024x500.png", optimize=True)
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    render(WINDOWS, 256).save(DESIGN / "learnontheroad.ico", sizes=[(s, s) for s in sizes])
    (ROOT / "desktop/src/ui/assets/learnontheroad.svg").write_text(LOGO, encoding="utf-8", newline="\n")
    shutil.copyfile(DESIGN / "learnontheroad.ico", ROOT / "desktop/assets/learnontheroad.ico")
    render(SPLASH, 560, 340).convert("RGB").save(ROOT / "desktop/assets/splash.png", optimize=True)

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
