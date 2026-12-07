import io
import logging
import shutil
from pathlib import Path

import pytest
from PIL import Image, ImageFont

from carlearn_studio import renderer
from carlearn_studio.models import VisualDraft
from carlearn_studio.renderer import driving_text, render_drive, render_phone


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
