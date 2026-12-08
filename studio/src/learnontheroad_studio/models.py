"""Strict declarative output accepted from the language model."""

from __future__ import annotations

import re
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from learnontheroad_studio.allowlist import is_allowed_url

Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
_UNSAFE = re.compile(
    r"<\s*[!/?A-Za-z]|`|(?:^|\n)\s*(?:import\s|from\s+\w+\s+import|def\s|class\s|"
    r"function\s|(?:const|let|var)\s+\w+\s*=|graph\s+[A-Z]|flowchart\s)|"
    r"\b(?:javascript|data|file|vbscript|mailto|tel):|=>|</|"
    r"\b(?:eval|exec|print|alert|require|__import__|document\.write|os\.system|subprocess\.run)\s*\(|"
    r"\$\(|(?:^|\n)\s*(?:SELECT\s+.+\s+FROM|curl\s|wget\s|Invoke-Expression\s)",
    re.IGNORECASE,
)
_URL = re.compile(r"(?:[A-Za-z][A-Za-z0-9+.-]*://|www\.|(?<!:)//)[^\s<>\"']+")


def safe_text(value: str) -> str:
    """Reject executable/markup content rather than trying to sanitize it."""
    if not value.strip() or _UNSAFE.search(value) or any(ord(char) < 32 and char not in "\n\t" for char in value):
        raise ValueError("Text must be nonempty plain prose, without markup or code")
    for match in _URL.finditer(value):
        if not is_allowed_url(match.group().rstrip(".,;!?)")):
            raise ValueError("Only Microsoft Learn HTTPS URLs are allowed")
    return value


MAX_INSTRUCTIONS = 2000


def normalize_instructions(value: str | None) -> str:
    """Validate optional user authoring notes; blank means none."""
    text = (value or "").strip().replace("\r\n", "\n")
    if not text:
        return ""
    if len(text) > MAX_INSTRUCTIONS:
        raise ValueError(f"Authoring notes must not exceed {MAX_INSTRUCTIONS} characters")
    if "<<<" in text or ">>>" in text:
        raise ValueError("Authoring notes must not contain block delimiters")
    return safe_text(text)


class StrictDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    @field_validator("*")
    @classmethod
    def validate_text(cls, value: object) -> object:
        if isinstance(value, str):
            safe_text(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str):
                    safe_text(item)
                elif isinstance(item, list):
                    for cell in item:
                        if isinstance(cell, str):
                            safe_text(cell)
        return value


class SpeechSegment(StrictDraft):
    segmentId: Identifier  # noqa: N815 - JSON wire format
    text: str = Field(min_length=1, max_length=20_000)


class VisualNode(StrictDraft):
    id: Identifier
    label: str = Field(min_length=1, max_length=100)


class VisualEdge(StrictDraft):
    source: Identifier
    target: Identifier


class VisualTerm(StrictDraft):
    term: str = Field(min_length=1, max_length=100)
    definition: str = Field(min_length=1, max_length=600)


class VisualDraft(StrictDraft):
    id: Identifier
    kind: Literal["diagram", "termCard", "comparison", "takeaway"]
    title: str = Field(min_length=1, max_length=160)
    caption: str = Field(min_length=1, max_length=300)
    drivingText: str = Field(min_length=1, max_length=180)  # noqa: N815
    segmentIds: list[Identifier] = Field(min_length=1, max_length=100)  # noqa: N815
    nodes: list[VisualNode] = Field(default_factory=list, max_length=6)
    edges: list[VisualEdge] = Field(default_factory=list, max_length=12)
    terms: list[VisualTerm] = Field(default_factory=list, max_length=3)
    columns: list[Annotated[str, StringConstraints(min_length=1, max_length=80)]] = Field(
        default_factory=list, max_length=3
    )
    rows: list[list[Annotated[str, StringConstraints(min_length=1, max_length=160)]]] = Field(
        default_factory=list, max_length=4
    )

    @model_validator(mode="after")
    def validate_structure(self) -> Self:
        if len(set(self.segmentIds)) != len(self.segmentIds):
            raise ValueError("Duplicate segment references")
        node_ids = {node.id for node in self.nodes}
        if len(node_ids) != len(self.nodes):
            raise ValueError("Duplicate node IDs")
        links = [(edge.source, edge.target) for edge in self.edges]
        if len(set(links)) != len(links) or any(
            source not in node_ids or target not in node_ids or source == target for source, target in links
        ):
            raise ValueError("Invalid or duplicate diagram edges")
        if self.kind == "diagram":
            if not self.nodes or self.terms or self.columns or self.rows:
                raise ValueError("A diagram requires nodes and optional edges only")
        elif self.kind == "comparison":
            if len(self.columns) < 2 or not self.rows or self.nodes or self.edges or self.terms:
                raise ValueError("A comparison requires columns and rows only")
            if any(len(row) != len(self.columns) for row in self.rows):
                raise ValueError("Comparison rows must match column count")
        elif self.kind == "termCard":
            if not self.terms or self.nodes or self.edges or self.columns or self.rows:
                raise ValueError("A term card requires terms only")
        elif self.nodes or self.edges or self.terms or self.columns or self.rows:
            raise ValueError("Takeaway visuals use title and caption only")
        return self


class ChapterDraft(StrictDraft):
    title: str = Field(min_length=1, max_length=200)
    segments: list[SpeechSegment] = Field(min_length=1, max_length=100)
    keyTakeaways: list[Annotated[str, StringConstraints(min_length=1, max_length=500)]] = Field(  # noqa: N815
        min_length=3, max_length=3
    )
    visuals: list[VisualDraft] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        segment_ids = {segment.segmentId for segment in self.segments}
        if len(segment_ids) != len(self.segments):
            raise ValueError("Duplicate segment IDs")
        if len({visual.id for visual in self.visuals}) != len(self.visuals):
            raise ValueError("Duplicate visual IDs")
        if any(segment_id not in segment_ids for visual in self.visuals for segment_id in visual.segmentIds):
            raise ValueError("Visual references an unknown segment")
        return self
