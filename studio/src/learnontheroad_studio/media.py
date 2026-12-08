"""Offline Piper speech, sample-based timing and local MP3 encoding."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
import tarfile
import threading
import time
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, cast
from urllib.parse import urlsplit

import httpx
import numpy as np
import yaml
from filelock import FileLock
from mutagen import id3
from mutagen import mp3 as mutagen_mp3
from numpy.typing import NDArray

from learnontheroad_studio.models import ChapterDraft

OUT_RATE = 24_000
PAUSE_MS = 450
# LAME's encoder delay plus the MPEG decoder synthesis delay, in source samples.
# lameenc emits no gapless Xing/LAME header; cues therefore include this delay.
MP3_DELAY_SAMPLES = 576 + 529
MODEL_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-de_DE-thorsten-high.tar.bz2"
# Published GitHub release asset digest, verified via the public release API on 2026-12-06.
# https://api.github.com/repos/k2-fsa/sherpa-onnx/releases/tags/tts-models
MODEL_SHA256 = "dd4ed1b0d42c30a1a4862fc2b243e8044d52b8889c9ff3d1e99e92028888bc4a"
MODEL_NAME = "vits-piper-de_DE-thorsten-high"
ENGLISH_MODEL_NAME = "vits-piper-en_US-lessac-high"
ENGLISH_MODEL_SHA256 = "8619d204c7005866fe4f420181dfa79622af6a6222389f0b0818d2af31e0db0e"
_MODEL_LIMIT = 150 * 1024 * 1024
_EXTRACT_LIMIT = 512 * 1024 * 1024
Samples = NDArray[np.float32]
PhaseProgress = Callable[[str, int, int, int], None]


@dataclass(frozen=True)
class VoiceAudio:
    samples: Samples
    sample_rate: int


@dataclass(frozen=True)
class VoiceModel:
    """Caller-configured public HTTPS archive with an independently supplied pin."""

    name: str
    filename: str
    url: str
    sha256: str

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", self.name):
            raise ValueError("Voice model name must be a safe directory identifier")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}\.onnx", self.filename):
            raise ValueError("Voice model filename must be a safe ONNX filename")
        if not re.fullmatch(r"[a-fA-F0-9]{64}", self.sha256):
            raise ValueError("Voice model requires an independently supplied pinned SHA-256")
        try:
            parsed = urlsplit(self.url)
            valid = (
                parsed.scheme == "https"
                and bool(parsed.hostname)
                and parsed.port in (None, 443)
                and parsed.username is None
                and parsed.password is None
                and not parsed.fragment
            )
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("Voice model archive requires a public HTTPS URL without credentials")
        object.__setattr__(self, "sha256", self.sha256.lower())


@dataclass(frozen=True)
class VoiceOption:
    """Selectable narrator: a pinned Piper model plus license data for attribution."""

    gender: str
    model: VoiceModel
    license: str
    attribution: str

    @property
    def id(self) -> str:
        return self.model.filename.removesuffix(".onnx")

    def as_manifest(self) -> dict[str, str]:
        return {"gender": self.gender, "id": self.id, "license": self.license, "attribution": self.attribution}


def _piper(name: str, sha256: str) -> VoiceModel:
    return VoiceModel(f"vits-piper-{name}", f"{name}.onnx", MODEL_URL.replace(MODEL_NAME, f"vits-piper-{name}"), sha256)


# Archive digests from the public sherpa-onnx `tts-models` release API (verified 2026-12-08);
# licenses from the rhasspy/piper-voices model cards. The first entry per language stays the default.
def voices() -> dict[str, tuple[VoiceOption, ...]]:
    return {
        "de": (
            VoiceOption(
                "male",
                VoiceModel(MODEL_NAME, "de_DE-thorsten-high.onnx", MODEL_URL, MODEL_SHA256),
                "CC0-1.0",
                "Piper voice Thorsten (Thorsten-Voice dataset, Thorsten Müller)",
            ),
            VoiceOption(
                "female",
                _piper("de_DE-kerstin-low", "4bfe121d5f690a3b87acecd7ae1e70b48f4589ce6ae9f45a1809e6eb19fad97b"),
                "CC0-1.0",
                "Piper voice Kerstin (rhasspy dataset-voice-kerstin)",
            ),
        ),
        "en": (
            VoiceOption(
                "female",
                _piper("en_US-lessac-high", ENGLISH_MODEL_SHA256),
                "Blizzard 2013 Lessac license",
                "Piper voice Lessac (Blizzard Challenge 2013 Lessac data, CSTR Edinburgh)",
            ),
            VoiceOption(
                "male",
                _piper("en_US-norman-medium", "1f32065d480abe9abc7c7f91442125d0b34c1cc065d1e600466cac408eabf3b8"),
                "Public domain",
                "Piper voice Norman (LibriVox public-domain recordings, Bryce Beattie)",
            ),
        ),
    }


def _voice_language(language: str) -> str:
    if language in {"de", "de-DE"}:
        return "de"
    if language in {"en", "en-US"}:
        return "en"
    raise ValueError("Supported speech languages are de and en")


def voice_option(language: str, gender: str | None = None) -> VoiceOption:
    """Narrator for a course language; `None` selects the language's original default voice."""
    options = voices()[_voice_language(language)]
    if gender is None:
        return options[0]
    for option in options:
        if option.gender == gender:
            return option
    raise ValueError("Supported voices are female and male")


def default_voice(language: str) -> str:
    return voice_option(language).gender


def _model(language: str, gender: str | None = None) -> VoiceModel:
    return voice_option(language, gender).model


class Voice(Protocol):
    def generate(self, text: str) -> VoiceAudio: ...


@dataclass(frozen=True)
class TimedSegment:
    id: str
    text: str
    start_ms: int
    end_ms: int

    def as_manifest(self) -> dict[str, str | int]:
        return {"id": self.id, "text": self.text, "startMs": self.start_ms, "endMs": self.end_ms}


@dataclass(frozen=True)
class ChapterAudio:
    mp3: bytes
    segments: list[TimedSegment]
    duration_ms: int


LEXICONS = {"de": "lexicon.de.yaml", "en": "lexicon.en.yaml"}
_PERCENT = {"de": "Prozent", "en": "percent"}


def _speech_language(language: str) -> str:
    return "de" if language in {"de", "de-DE"} else "en"


def _lexicon(language: str = "de") -> dict[str, str]:
    name = LEXICONS[_speech_language(language)]
    data: object = yaml.safe_load(Path(__file__).with_name(name).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
        raise ValueError(f"Invalid pronunciation lexicon {name}")
    return dict(data)


def lexicon_entries(language: str = "de") -> int:
    return len(_lexicon(language))


def normalize_speech(text: str, language: str) -> str:
    """Own text normalization before TTS: lexicon expansions and percent signs in the speech language."""
    language = _speech_language(language)
    for term, pronunciation in sorted(_lexicon(language).items(), key=lambda item: -len(item[0])):
        text = re.sub(r"(?<!\w)" + re.escape(term) + r"(?!\w)", pronunciation, text)
    text = re.sub(r"(\d)\s*%", r"\1 " + _PERCENT[language], text)
    return " ".join(text.split())


def normalize_german(text: str) -> str:
    return normalize_speech(text, "de")


def resample(samples: Samples, source_rate: int, target_rate: int = OUT_RATE) -> Samples:
    if source_rate <= 0 or target_rate <= 0 or samples.ndim != 1 or not len(samples):
        raise ValueError("Speech audio must be nonempty mono samples with a positive sample rate")
    if not np.isfinite(samples).all():
        raise ValueError("Speech audio contains nonfinite samples")
    if source_rate == target_rate:
        return samples.astype(np.float32)
    length = max(1, round(len(samples) * target_rate / source_rate))
    positions = np.arange(length, dtype=np.float64) * source_rate / target_rate
    return np.interp(positions, np.arange(len(samples)), samples).astype(np.float32)


def normalize_loudness(samples: Samples) -> Samples:
    """Approximate -16 LUFS using gated RMS, with a -1 dBFS peak ceiling.

    This intentionally is not a BS.1770 meter: speech-only mono output uses an
    inexpensive energy approximation and leaves pauses out of the gain estimate.
    """
    active = samples[np.abs(samples) > 0.001]
    if not len(active):
        return samples
    rms = float(np.sqrt(np.mean(active.astype(np.float64) ** 2)))
    gain = 10 ** ((-16 + 0.691) / 20) / rms
    peak = float(np.max(np.abs(samples)))
    gain = min(gain, 10 ** (-1 / 20) / peak)
    return (samples * gain).astype(np.float32)


def _encode_mp3(samples: Samples, segments: list[TimedSegment], title: str) -> bytes:
    import lameenc  # type: ignore[import-not-found]

    encoder = lameenc.Encoder()
    encoder.set_bit_rate(64)
    encoder.set_in_sample_rate(OUT_RATE)
    encoder.set_channels(1)
    encoder.set_quality(2)
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    encoded = bytes(encoder.encode(pcm) + encoder.flush())
    # mutagen's frame constructors are untyped; keep the dynamic boundary here.
    frames = cast(Any, id3)
    tags = frames.ID3()
    tags.add(frames.TIT2(encoding=3, text=[title]))
    for segment in segments:
        tags.add(
            frames.CHAP(
                element_id=segment.id,
                start_time=segment.start_ms,
                end_time=segment.end_ms,
                start_offset=0xFFFFFFFF,
                end_offset=0xFFFFFFFF,
                sub_frames=[frames.TIT2(encoding=3, text=[segment.text[:200]])],
            )
        )
    tags.add(frames.CTOC(element_id="toc", flags=3, child_element_ids=[segment.id for segment in segments]))
    output = io.BytesIO()
    tags.save(output, v2_version=3)
    output.write(encoded)
    return output.getvalue()


def synthesize_chapter(
    voice: Voice,
    chapter: ChapterDraft,
    *,
    language: str = "de",
    cancel: threading.Event | None = None,
    batch: Callable[[list[str]], Iterable[VoiceAudio]] | None = None,
    timing: PhaseProgress | None = None,
) -> ChapterAudio:
    _model(language)
    chapter = ChapterDraft.model_validate(chapter.model_dump())
    if cancel is not None and cancel.is_set():
        raise InterruptedError("Package generation cancelled")
    pieces: list[Samples] = []
    timed: list[TimedSegment] = []
    total = MP3_DELAY_SAMPLES
    pause = np.zeros(OUT_RATE * PAUSE_MS // 1000, dtype=np.float32)
    started = time.perf_counter()
    texts = [normalize_speech(segment.text, language) for segment in chapter.segments]

    def generate() -> Iterable[VoiceAudio]:
        for text in texts:
            if cancel is not None and cancel.is_set():
                raise InterruptedError("Package generation cancelled")
            yield voice.generate(text)

    generated = batch(texts) if batch is not None else generate()
    if timing is not None:
        timing("synthesis", 0, 0, len(texts))
    for index, (segment, audio) in enumerate(zip(chapter.segments, generated, strict=True), start=1):
        if cancel is not None and cancel.is_set():
            raise InterruptedError("Package generation cancelled")
        speech = resample(np.asarray(audio.samples, dtype=np.float32), audio.sample_rate)
        if len(speech) < OUT_RATE // 1000:
            raise ValueError("Synthesized speech is shorter than one millisecond")
        start = total
        pieces.extend((speech, pause))
        total += len(speech) + len(pause)
        timed.append(TimedSegment(segment.segmentId, segment.text, start * 1000 // OUT_RATE, total * 1000 // OUT_RATE))
        if timing is not None:
            timing("synthesis", round((time.perf_counter() - started) * 1000), index, len(texts))
    if cancel is not None and cancel.is_set():
        raise InterruptedError("Package generation cancelled")
    started = time.perf_counter()
    if timing is not None:
        timing("encode", 0, 0, 1)
    samples = normalize_loudness(np.concatenate(pieces))
    mp3 = _encode_mp3(samples, timed, chapter.title)
    duration = round(cast(Any, mutagen_mp3).MP3(io.BytesIO(mp3)).info.length * 1000)
    if duration < timed[-1].end_ms:
        raise ValueError("MP3 duration is shorter than the synthesized segment timeline")
    if timing is not None:
        timing("encode", round((time.perf_counter() - started) * 1000), 1, 1)
    return ChapterAudio(mp3, timed, duration)


def cached_synthesize_chapter(
    voice: Voice,
    chapter: ChapterDraft,
    cache: Path,
    *,
    language: str = "de",
    cancel: threading.Event | None = None,
    batch: Callable[[list[str]], Iterable[VoiceAudio]] | None = None,
    timing: PhaseProgress | None = None,
    gender: str | None = None,
) -> ChapterAudio:
    """Resume support: reuse finished chapter audio keyed by text, voice model and lexicon."""
    if cancel is not None and cancel.is_set():
        raise InterruptedError("Package generation cancelled")
    material = json.dumps(
        {
            "chapter": chapter.model_dump(),
            "language": language,
            "voice": _model(language, gender).sha256,
            "lexicon": _lexicon(language),
            "format": [OUT_RATE, PAUSE_MS, MP3_DELAY_SAMPLES, 1],
        },
        sort_keys=True,
    )
    key = hashlib.sha256(material.encode("utf-8")).hexdigest()
    cache.mkdir(parents=True, exist_ok=True)
    audio_path, meta_path = cache / f"{key}.mp3", cache / f"{key}.json"
    cached: ChapterAudio | None = None
    if meta_path.is_file() and audio_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            mp3 = audio_path.read_bytes()
            if hashlib.sha256(mp3).hexdigest() == meta["sha256"]:
                segments = [
                    TimedSegment(item["id"], item["text"], int(item["startMs"]), int(item["endMs"]))
                    for item in meta["segments"]
                ]
                cached = ChapterAudio(mp3, segments, int(meta["durationMs"]))
        except (ValueError, KeyError, TypeError):
            pass
    if cached is not None:
        if timing is not None:
            timing("synthesis", 0, len(cached.segments), len(cached.segments))
        return cached
    audio = synthesize_chapter(voice, chapter, language=language, cancel=cancel, batch=batch, timing=timing)
    temporary = audio_path.with_suffix(f".{uuid.uuid4().hex}.tmp")
    temporary.write_bytes(audio.mp3)
    temporary.replace(audio_path)
    meta_temporary = meta_path.with_suffix(f".{uuid.uuid4().hex}.jtmp")
    meta_temporary.write_text(
        json.dumps(
            {
                "sha256": hashlib.sha256(audio.mp3).hexdigest(),
                "durationMs": audio.duration_ms,
                "segments": [segment.as_manifest() for segment in audio.segments],
            }
        ),
        encoding="utf-8",
    )
    meta_temporary.replace(meta_path)
    return audio


def _verified_archive(cache: Path, model: VoiceModel | None = None) -> Path:
    model = model or _model("de")
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / f"{model.name}.tar.bz2"
    if archive.is_symlink():
        raise ValueError("Voice archive must not be a symbolic link")
    if archive.is_file():
        if archive.stat().st_size > _MODEL_LIMIT or hashlib.sha256(archive.read_bytes()).hexdigest() != model.sha256:
            raise ValueError("Cached voice archive failed its pinned SHA-256 check; remove it and retry")
        return archive
    partial = cache / f"{model.name}.{uuid.uuid4().hex}.download"
    try:
        digest = hashlib.sha256()
        total = 0
        # Model assets are an explicit bootstrap exception to the course URL allowlist.
        # Only the pinned, public upstream archive is fetched; redirects carry no credentials.
        with (
            httpx.Client(follow_redirects=True, timeout=120) as client,
            client.stream("GET", model.url) as response,
            partial.open("xb") as target,
        ):
            response.raise_for_status()
            for chunk in response.iter_bytes():
                total += len(chunk)
                if total > _MODEL_LIMIT:
                    raise ValueError("Voice archive exceeds the download size limit")
                digest.update(chunk)
                target.write(chunk)
        if digest.hexdigest() != model.sha256:
            raise ValueError("Downloaded voice archive failed its pinned SHA-256 check")
        partial.replace(archive)
        return archive
    finally:
        partial.unlink(missing_ok=True)


def _stamp_path(cache: Path, model: VoiceModel) -> Path:
    return cache / f"{model.name}.verified.json"


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while block := source.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _stamped_model(cache: Path, model: VoiceModel) -> Path | None:
    """Return the extracted model when every file still matches the stamp written by a full extraction.

    Re-hashing the extracted files is far cheaper than decompressing the bz2 archive again.
    Any doubt returns None so the caller falls back to the full verify-and-repair extraction.
    """
    stamp = _stamp_path(cache, model)
    destination = cache / model.name
    try:
        if stamp.is_symlink() or destination.is_symlink():
            return None
        data = json.loads(stamp.read_text(encoding="utf-8"))
        if data.get("archiveSha256") != model.sha256:
            return None
        files = data["files"]
        if not isinstance(files, dict) or not files:
            return None
        for name, expected in files.items():
            parts = name.split("/")
            if parts[0] != model.name or any(part in ("", ".", "..") or "\\" in part or ":" in part for part in parts):
                return None
            target = cache.joinpath(*parts)
            if any(path.is_symlink() for path in (target, *target.parents) if path != cache and cache in path.parents):
                return None
            if not target.is_file() or target.stat().st_size != int(expected["size"]):
                return None
            if _file_sha256(target) != expected["sha256"]:
                return None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    for required in (model.filename, "tokens.txt", "espeak-ng-data"):
        if not (destination / required).exists():
            return None
    return destination


def _verified_model(archive: Path, cache: Path, model: VoiceModel) -> Path:
    return _stamped_model(cache, model) or _extract_model(archive, cache, model)


def _extract_model(archive: Path, cache: Path, model: VoiceModel | None = None) -> Path:
    model = model or _model("de")
    destination = cache / model.name
    stamp = _stamp_path(cache, model)
    if stamp.is_symlink():
        raise ValueError("Voice cache stamp must not be a symbolic link")
    stamp.unlink(missing_ok=True)
    hashes: dict[str, dict[str, Any]] = {}
    expanded = 0
    with tarfile.open(archive, mode="r:bz2") as source:
        members = source.getmembers()
        if len(members) > 10_000:
            raise ValueError("Voice archive contains too many entries")
        for member in members:
            parts = member.name.split("/")
            if (
                parts[0] != model.name
                or any(part in ("", ".", "..") or "\\" in part or ":" in part for part in parts)
                or not (member.isfile() or member.isdir())
            ):
                raise ValueError("Unsafe voice archive entry")
            expanded += member.size
            if expanded > _EXTRACT_LIMIT:
                raise ValueError("Voice archive exceeds its extraction limit")
            target = cache.joinpath(*parts)
            if target.is_symlink() or any(parent.is_symlink() for parent in target.parents if parent != cache.parent):
                raise ValueError("Voice cache contains a symbolic link")
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            payload = source.extractfile(member)
            if payload is None:
                raise ValueError("Missing voice archive data")
            with payload:
                digest = hashlib.sha256()
                if target.is_file() and target.stat().st_size == member.size:
                    with target.open("rb") as existing:
                        matches = True
                        while block := payload.read(1024 * 1024):
                            digest.update(block)
                            if existing.read(len(block)) != block:
                                matches = False
                                break
                    if matches:
                        hashes[member.name] = {"size": member.size, "sha256": digest.hexdigest()}
                        continue
                    payload.seek(0)
                    digest = hashlib.sha256()
                # Preserve verified cache bytes; replace altered files atomically so
                # another package's loaded engine never observes a truncated file.
                partial = target.with_name(f"{target.name}.{uuid.uuid4().hex}.extract")
                try:
                    with partial.open("xb") as output:
                        while block := payload.read(1024 * 1024):
                            digest.update(block)
                            output.write(block)
                    partial.replace(target)
                finally:
                    partial.unlink(missing_ok=True)
                hashes[member.name] = {"size": member.size, "sha256": digest.hexdigest()}
    for required in (model.filename, "tokens.txt", "espeak-ng-data"):
        if not (destination / required).exists():
            raise ValueError(f"Voice archive is missing {required}")
    partial_stamp = stamp.with_name(f"{stamp.name}.{uuid.uuid4().hex}.tmp")
    try:
        partial_stamp.write_text(json.dumps({"archiveSha256": model.sha256, "files": hashes}), encoding="utf-8")
        partial_stamp.replace(stamp)
    finally:
        partial_stamp.unlink(missing_ok=True)
    return destination


def _preload_windows_runtime() -> object | None:
    if sys.platform == "win32":
        import ctypes

        import onnxruntime  # type: ignore[import-untyped]

        # The Sherpa extension otherwise resolves an older onnxruntime.dll from PATH.
        return ctypes.WinDLL(str(Path(onnxruntime.__file__).parent / "capi" / "onnxruntime.dll"))
    return None


_ESPEAK_ALIASES = {"en": "en-gb"}


def _piper_phonemizer(language: str) -> Any:
    import espeakng_loader  # type: ignore[import-untyped]
    from phonemizer.backend import EspeakBackend  # type: ignore[import-untyped]
    from phonemizer.backend.espeak.wrapper import EspeakWrapper  # type: ignore[import-untyped]

    EspeakWrapper.set_library(espeakng_loader.get_library_path())
    EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
    # espeak-ng resolves the bare "en" voice (used by e.g. Norman) to en-gb; phonemizer needs the full code.
    language = _ESPEAK_ALIASES.get(language, language)
    return EspeakBackend(language, preserve_punctuation=True, with_stress=True, language_switch="remove-flags")


class PiperVoice:
    """One loaded engine per instance; synthesis is serialized for native safety."""

    def __init__(
        self, model_dir: Path, filename: str = "de_DE-thorsten-high.onnx", *, num_threads: int | None = None
    ) -> None:
        self._runtime = _preload_windows_runtime()
        import sherpa_onnx  # type: ignore[import-untyped]

        if not hasattr(sherpa_onnx, "GenerationConfig"):
            raise RuntimeError("Piper requires sherpa-onnx 2 with GenerationConfig phoneme input")
        self._generation_config = sherpa_onnx.GenerationConfig
        config = sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(
                vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                    model=str(model_dir / filename),
                    tokens=str(model_dir / "tokens.txt"),
                    data_dir=str(model_dir / "espeak-ng-data"),
                ),
                num_threads=num_threads if num_threads is not None else max(1, min(4, os.cpu_count() or 1)),
            )
        )
        self._engine = sherpa_onnx.OfflineTts(config)
        self._phonemizer = _piper_phonemizer(self._engine.lang)
        self._lock = threading.Lock()

    def generate(self, text: str) -> VoiceAudio:
        with self._lock:
            phonemes = self._phonemizer.phonemize([text], strip=True)
            if not phonemes or not any(sentence.strip() for sentence in phonemes):
                raise RuntimeError("Piper frontend produced empty phonemes")
            config = self._generation_config()
            config.sid = 0
            config.speed = 1.0
            config.phoneme_codepoints = [[ord(phoneme) for phoneme in sentence] for sentence in phonemes]
            audio = self._engine.generate("", config)
        samples = np.asarray(audio.samples, dtype=np.float32)
        rate = int(audio.sample_rate)
        if samples.ndim != 1 or not len(samples) or rate <= 0 or not np.isfinite(samples).all():
            raise RuntimeError("Piper produced invalid or empty audio; check the voice model and eSpeak frontend")
        return VoiceAudio(samples, rate)


def prepare_voice(
    cache_dir: Path, language: str = "de", *, model: VoiceModel | None = None, gender: str | None = None
) -> tuple[Path, str]:
    """Verify shared files once before launching independent inference processes."""
    model = model or _model(language, gender)
    cache = cache_dir.resolve()
    cache.mkdir(parents=True, exist_ok=True)
    lock_path = cache / f"{model.name}.lock"
    if lock_path.is_symlink():
        raise ValueError("Voice cache lock must not be a symbolic link")
    with FileLock(lock_path, timeout=600):
        archive = _verified_archive(cache, model)
        return _verified_model(archive, cache, model), model.filename


def load_voice(
    cache_dir: Path, language: str = "de", *, model: VoiceModel | None = None, gender: str | None = None
) -> Voice:
    """Create one worker-owned engine while sharing only verified files on disk.

    The filesystem lock serializes download, verification, extraction and native
    loading across threads and processes. The caller reuses the returned engine
    for its own chapters; no engine or lock lives in global state.
    """
    model = model or _model(language, gender)
    cache = cache_dir.resolve()
    cache.mkdir(parents=True, exist_ok=True)
    lock_path = cache / f"{model.name}.lock"
    if lock_path.is_symlink():
        raise ValueError("Voice cache lock must not be a symbolic link")
    with FileLock(lock_path, timeout=600):
        archive = _verified_archive(cache, model)
        return PiperVoice(_verified_model(archive, cache, model), model.filename)
