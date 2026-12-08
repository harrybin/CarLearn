import copy

import pytest
from pydantic import ValidationError

from learnontheroad_studio.models import ChapterDraft, VisualDraft


def draft_data() -> dict[str, object]:
    return {
        "title": "Grundlagen",
        "segments": [{"segmentId": "s1", "text": "KI hilft bei der Arbeit."}],
        "keyTakeaways": ["Prüfen.", "Verstehen.", "Verantworten."],
        "visuals": [
            {
                "id": "v1",
                "kind": "diagram",
                "title": "Ablauf",
                "caption": "Eingabe und Ausgabe.",
                "drivingText": "Erst prüfen dann teilen",
                "segmentIds": ["s1"],
                "nodes": [{"id": "a", "label": "Eingabe"}, {"id": "b", "label": "Ausgabe"}],
                "edges": [{"source": "a", "target": "b"}],
            }
        ],
    }


def test_valid_chapter_and_schema() -> None:
    chapter = ChapterDraft.model_validate(draft_data())
    assert chapter.visuals[0].edges[0].target == "b"
    assert ChapterDraft.model_json_schema()["additionalProperties"] is False


@pytest.mark.parametrize(
    "text",
    [
        "<script>alert(1)</script>",
        "<svg onload='x'>",
        "```python\nprint(1)\n```",
        "https://evil.example/path",
        "https://learn.microsoft.com.evil.example/",
        "http://learn.microsoft.com/a",
        "file:///secret",
        "javascript:alert(1)",
        "www.evil.example",
        "//evil.example/asset",
        "mailto:someone@example.com",
        "from os import system",
        "graph TD\nA --> B",
        "Hallo\x00Welt",
        "eval('malicious')",
        "print(1)",
        "$(whoami)",
        "SELECT password FROM users",
        "curl https://learn.microsoft.com/",
        " ",
        "A" * 20_001,
    ],
)
def test_rejects_unsafe_speech(text: str) -> None:
    data = draft_data()
    data["segments"] = [{"segmentId": "s1", "text": text}]
    with pytest.raises(ValidationError):
        ChapterDraft.model_validate(data)


@pytest.mark.parametrize(
    "change",
    [
        {"extra": True},
        {"title": 3},
        {"keyTakeaways": ["Nur zwei", "Merksätze"]},
        {"keyTakeaways": ["a", "b", "<img src=x>"]},
        {"segments": [{"segmentId": "../oops", "text": "Hallo"}]},
        {"segments": [{"segmentId": "s1", "text": "a"}, {"segmentId": "s1", "text": "b"}]},
    ],
)
def test_rejects_invalid_chapter(change: dict[str, object]) -> None:
    data = draft_data()
    data.update(change)
    with pytest.raises(ValidationError):
        ChapterDraft.model_validate(data)


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "image"},
        {"segmentIds": ["s2"]},
        {"segmentIds": ["s1", "s1"]},
        {"nodes": [{"id": "a", "label": "a"}, {"id": "a", "label": "b"}]},
        {"edges": [{"source": "a", "target": "missing"}]},
        {"edges": [{"source": "a", "target": "b"}, {"source": "a", "target": "b"}]},
        {"nodes": [{"id": "a", "label": "https://evil.example"}]},
        {"columns": ["<h1>Oops"]},
    ],
)
def test_rejects_invalid_visual(change: dict[str, object]) -> None:
    data = draft_data()
    visuals = data["visuals"]
    assert isinstance(visuals, list)
    visuals[0].update(change)
    with pytest.raises(ValidationError):
        ChapterDraft.model_validate(data)


def test_rejects_duplicate_visual_and_bad_comparison() -> None:
    data = draft_data()
    visuals = data["visuals"]
    assert isinstance(visuals, list)
    visuals.append(copy.deepcopy(visuals[0]))
    with pytest.raises(ValidationError, match="Duplicate visual"):
        ChapterDraft.model_validate(data)
    with pytest.raises(ValidationError, match="column count"):
        VisualDraft.model_validate(
            {
                "id": "v",
                "kind": "comparison",
                "title": "Vergleich",
                "caption": "Zwei Optionen",
                "drivingText": "Vergleichen",
                "segmentIds": ["s1"],
                "columns": ["A", "B"],
                "rows": [["Nur A"]],
            }
        )


def test_allows_only_learn_links_in_prose() -> None:
    data = draft_data()
    data["title"] = "Mehr unter https://learn.microsoft.com/de-de/training/."
    assert ChapterDraft.model_validate(data).title.startswith("Mehr")
