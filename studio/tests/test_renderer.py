import io
import logging
import shutil
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from learnontheroad_studio import renderer
from learnontheroad_studio.models import VisualDraft
from learnontheroad_studio.renderer import driving_text, render_cover, render_drive, render_phone


@pytest.mark.parametrize(
    ("kind", "body"),
    [
        (
            "diagram",
            {
                "nodes": [{"id": "a", "label": "Eingabe"}, {"id": "b", "label": "Ausgabe"}],
                "edges": [{"source": "a", "target": "b"}],
            },
        ),
        ("termCard", {"terms": [{"term": "Grounding", "definition": "Antworten mit Wissen verankern."}]}),
        ("comparison", {"columns": ["A", "B"], "rows": [["Schnell", "Gründlich"]]}),
        ("takeaway", {}),
    ],
)
def test_renders_local_pngs(kind: str, body: dict[str, object]) -> None:
    visual = VisualDraft.model_validate(
        {
            "id": "v1",
            "kind": kind,
            "title": "Wissen verstehen",
            "caption": "Ergebnisse immer prüfen.",
            "drivingText": "Erst prüfen dann teilen",
            "segmentIds": ["s1"],
            **body,
        }
    )
    for payload, size in ((render_phone(visual), (1600, 1000)), (render_drive(visual), (512, 512))):
        image = Image.open(io.BytesIO(payload))
        assert image.format == "PNG"
        assert image.size == size
        assert image.getpixel((0, 100)) == (6, 8, 14)
        assert image.getpixel((0, 0)) == (39, 187, 237)
        assert len(image.getcolors(maxcolors=1_000_000) or []) > 2


def test_driving_text_truncation_logs(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        assert driving_text("eins zwei drei vier fünf sechs sieben acht") == "eins zwei drei vier fünf sechs"
    assert "six words" in caplog.text


def test_long_words_do_not_shrink_or_crash(caplog: pytest.LogCaptureFixture) -> None:
    visual = VisualDraft.model_validate(
        {
            "id": "v",
            "kind": "takeaway",
            "title": "A" * 160,
            "caption": "B" * 300,
            "drivingText": "C" * 180,
            "segmentIds": ["s"],
        }
    )
    with caplog.at_level(logging.WARNING):
        assert Image.open(io.BytesIO(render_drive(visual))).size == (512, 512)
        assert Image.open(io.BytesIO(render_phone(visual))).size == (1600, 1000)
    assert "truncating display" in caplog.text


def test_font_dir_env_takes_precedence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo_font = renderer._font(20)
    assert isinstance(repo_font, ImageFont.FreeTypeFont)
    copied = tmp_path / "atkinson_hyperlegible_regular.ttf"
    shutil.copyfile(str(repo_font.path), copied)
    monkeypatch.setenv("CARLEARN_STUDIO_FONT_DIR", str(tmp_path))
    font = renderer._font(20)
    assert isinstance(font, ImageFont.FreeTypeFont)
    assert Path(str(font.path)) == copied


def test_font_dir_env_without_file_falls_back_to_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CARLEARN_STUDIO_FONT_DIR", str(tmp_path))
    font = renderer._font(20, bold=True)
    assert isinstance(font, ImageFont.FreeTypeFont)
    assert Path(str(font.path)).name == "atkinson_hyperlegible_bold.ttf"
    assert Path(str(font.path)).parent != tmp_path


@pytest.mark.parametrize(
    ("box", "text", "size", "min_size"),
    [
        ((560, 250, 992, 470), "Shared responsibility", 42, 26),
        ((1040, 250, 1472, 470), "Public, private, hybrid", 42, 26),
        ((24, 100, 488, 480), "Verantwortungsaufteilungsmodell Infrastrukturverantwortlichkeit", 56, 40),
        ((80, 240, 560, 300), "Ein sehr langer Vergleichszelleninhalt " * 6, 32, 22),
    ],
)
def test_bold_text_stays_inside_its_box(box: tuple[int, int, int, int], text: str, size: int, min_size: int) -> None:
    draw = ImageDraw.Draw(Image.new("RGB", (1600, 1000)))
    font, placed = renderer._layout(draw, box, text, size, bold=True, min_size=min_size)
    assert placed
    for x, y, line in placed:
        left, top, right, bottom = draw.textbbox((x, y), line, font=font)
        assert box[0] <= left, line
        assert right <= box[2], line
        assert box[1] <= top, line
        assert bottom <= box[3], line


def test_drive_and_cover_keep_a_right_margin() -> None:
    visual = VisualDraft.model_validate(
        {
            "id": "v",
            "kind": "termCard",
            "title": "Begriffe",
            "caption": "x",
            "drivingText": "Verantwortungsaufteilungsmodell Infrastrukturverantwortlichkeit",
            "segmentIds": ["s"],
            "terms": [{"term": "A", "definition": "B"}],
        }
    )
    for payload in (render_drive(visual), render_cover("Microsoft zertifiziert: AI Business Professional")):
        image = Image.open(io.BytesIO(payload)).convert("RGB")
        margin = [image.getpixel((x, y)) for x in range(496, 512) for y in range(20, 512)]
        assert all(pixel == (6, 8, 14) for pixel in margin)
