"""Local preview of finished packages: verify first, then hand media to the UI as data URLs.

Packages are untrusted content. Nothing is extracted to disk and nothing is served over the
network: every read is checked against the Ed25519-signed manifest of this Studio.
"""

import base64
import hashlib
import json
import re
import zipfile
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

MAX_ENTRIES = 2000
MAX_JSON = 4 * 1024 * 1024
MAX_MEDIA = 200 * 1024 * 1024
ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
MEDIA_PATH = re.compile(r"[A-Za-z0-9_-]+(/[A-Za-z0-9_.-]+)*\.(mp3|png|webp|jpg)")
MIME = {"mp3": "audio/mpeg", "png": "image/png", "webp": "image/webp", "jpg": "image/jpeg"}
MARKUP = re.compile(r"<\s*/?\s*[A-Za-z!?]")


class PreviewError(ValueError):
    pass


def _text(value: object, limit: int = 20_000) -> str:
    if not isinstance(value, str) or len(value) > limit or MARKUP.search(value):
        raise PreviewError("Paket enthält ungültigen Text")
    return value


def _int(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise PreviewError("Paket enthält ungültige Zeitmarken")
    return value


class VerifiedPackage:
    """An open package whose manifest signature has been checked against `public_key`."""

    def __init__(self, path: Path, public_key: Ed25519PublicKey) -> None:
        self._archive = zipfile.ZipFile(path)
        try:
            if len(self._archive.infolist()) > MAX_ENTRIES:
                raise PreviewError("Paket enthält zu viele Dateien")
            manifest_bytes = self._read_raw("manifest.json", MAX_JSON)
            try:
                signature = base64.b64decode(self._read_raw("signature.ed25519", 1024), validate=True)
                public_key.verify(signature, hashlib.sha256(manifest_bytes).digest())
            except (InvalidSignature, ValueError):
                raise PreviewError("Signatur ungültig: Paket stammt nicht von diesem Studio") from None
            manifest = json.loads(manifest_bytes)
            if not isinstance(manifest, dict) or manifest.get("formatVersion") != 1:
                raise PreviewError("Unbekanntes Paketformat")
            files = manifest.get("files")
            if not isinstance(files, dict):
                raise PreviewError("Paket ohne Prüfsummen")
            self.manifest: dict[str, Any] = manifest
            self._files: dict[str, str] = {str(key): str(value) for key, value in files.items()}
        except BaseException:
            self._archive.close()
            raise

    def close(self) -> None:
        self._archive.close()

    def __enter__(self) -> "VerifiedPackage":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _read_raw(self, name: str, limit: int) -> bytes:
        try:
            info = self._archive.getinfo(name)
        except KeyError:
            raise PreviewError(f"Datei fehlt im Paket: {name}") from None
        if info.file_size > limit:
            raise PreviewError(f"Datei zu groß: {name}")
        with self._archive.open(info) as source:
            data = source.read(limit + 1)
        if len(data) > limit:
            raise PreviewError(f"Datei zu groß: {name}")
        return data

    def read(self, name: str, limit: int = MAX_MEDIA) -> bytes:
        expected = self._files.get(name)
        if expected is None:
            raise PreviewError(f"Datei nicht im signierten Manifest: {name}")
        data = self._read_raw(name, limit)
        if hashlib.sha256(data).hexdigest() != expected:
            raise PreviewError(f"Prüfsumme stimmt nicht: {name}")
        return data

    def data_url(self, name: object) -> str:
        if not isinstance(name, str) or not MEDIA_PATH.fullmatch(name) or ".." in name.split("/"):
            raise PreviewError("Ungültiger Medienpfad im Paket")
        mime = MIME[name.rsplit(".", 1)[1]]
        return f"data:{mime};base64," + base64.b64encode(self.read(name)).decode("ascii")

    def cues(self) -> dict[str, Any]:
        cues = json.loads(self.read("cues.json", MAX_JSON))
        if not isinstance(cues, dict) or not isinstance(cues.get("chapters"), dict):
            raise PreviewError("cues.json ist ungültig")
        return cues


def outline(package: VerifiedPackage) -> dict[str, Any]:
    """Course metadata and chapter texts; no media."""
    manifest = package.manifest
    chapters = []
    for chapter in manifest.get("chapters") or []:
        if not isinstance(chapter, dict) or not ID.fullmatch(str(chapter.get("id"))):
            raise PreviewError("Ungültiges Kapitel im Paket")
        chapters.append(
            {
                "id": chapter["id"],
                "title": _text(chapter.get("title"), 500),
                "durationMs": _int(chapter.get("durationMs")),
                "segments": [
                    {
                        "id": str(segment.get("id")),
                        "text": _text(segment.get("text")),
                        "startMs": _int(segment.get("startMs")),
                        "endMs": _int(segment.get("endMs")),
                    }
                    for segment in chapter.get("segments") or []
                    if isinstance(segment, dict)
                ],
                "keyTakeaways": [_text(item, 1000) for item in chapter.get("keyTakeaways") or []],
            }
        )
    if not chapters:
        raise PreviewError("Paket enthält keine Kapitel")
    return {
        "title": _text(manifest.get("title"), 500),
        "examCode": str(manifest.get("examCode") or ""),
        "language": str(manifest.get("language") or ""),
        "cover": package.data_url(manifest["cover"]) if manifest.get("cover") else None,
        "chapters": chapters,
    }


def chapter_media(package: VerifiedPackage, chapter_id: str) -> dict[str, Any]:
    """Audio, cue list and the phone visuals referenced by one chapter's cues."""
    if not ID.fullmatch(chapter_id):
        raise PreviewError("Ungültige Kapitel-ID")
    chapters = [item for item in package.manifest.get("chapters") or [] if isinstance(item, dict)]
    chapter = next((item for item in chapters if item.get("id") == chapter_id), None)
    if chapter is None:
        raise PreviewError("Kapitel nicht gefunden")
    duration = _int(chapter.get("durationMs"))
    raw_cues = package.cues()["chapters"].get(chapter_id) or []
    visuals = {
        str(visual.get("id")): visual for visual in package.manifest.get("visuals") or [] if isinstance(visual, dict)
    }
    cues: list[dict[str, Any]] = []
    images: dict[str, dict[str, str]] = {}
    for cue in raw_cues:
        visual_id = str(cue.get("visualId")) if isinstance(cue, dict) else ""
        visual = visuals.get(visual_id)
        if visual is None:
            raise PreviewError("Cue verweist auf ein unbekanntes Visual")
        start, end = _int(cue.get("startMs")), _int(cue.get("endMs"))
        if not start < end <= duration:
            raise PreviewError("Cue liegt außerhalb des Kapitels")
        cues.append({"visualId": visual_id, "startMs": start, "endMs": end})
        if visual_id not in images:
            images[visual_id] = {
                "image": package.data_url(visual.get("image")),
                "title": _text(visual.get("title") or "", 500),
                "caption": _text(visual.get("caption") or "", 2000),
            }
    cues.sort(key=lambda item: item["startMs"])
    return {"id": chapter_id, "audio": package.data_url(chapter.get("audio")), "cues": cues, "visuals": images}
