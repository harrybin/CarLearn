import hashlib
import io
import os
import subprocess
import sys
import tarfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import httpx
import numpy as np
import pytest
from filelock import FileLock
from mutagen import id3, mp3

from learnontheroad_studio import media
from learnontheroad_studio.media import (
    VoiceAudio,
    normalize_german,
    normalize_loudness,
    normalize_speech,
    resample,
    synthesize_chapter,
)
from learnontheroad_studio.models import ChapterDraft


class FakeVoice:
    def __init__(self) -> None:
        self.texts: list[str] = []

    def generate(self, text: str) -> VoiceAudio:
        self.texts.append(text)
        samples = (0.1 * np.sin(2 * np.pi * 220 * np.arange(22_050) / 22_050)).astype(np.float32)
        return VoiceAudio(samples, 22_050)


def chapter() -> ChapterDraft:
    return ChapterDraft.model_validate(
        {
            "title": "Grundlagen",
            "segments": [
                {"segmentId": "s1", "text": "KI hilft."},
                {"segmentId": "s2", "text": "API prüfen."},
            ],
            "keyTakeaways": ["Prüfen.", "Verstehen.", "Lernen."],
            "visuals": [
                {
                    "id": "v1",
                    "kind": "takeaway",
                    "title": "Prüfen",
                    "caption": "Immer prüfen.",
                    "drivingText": "Immer prüfen",
                    "segmentIds": ["s1", "s2"],
                }
            ],
        }
    )


def test_cached_chapter_audio_is_reused_and_rebuilt_when_corrupt(tmp_path: Path) -> None:
    voice = FakeVoice()
    first = media.cached_synthesize_chapter(voice, chapter(), tmp_path)
    second = media.cached_synthesize_chapter(voice, chapter(), tmp_path)
    assert len(voice.texts) == 2
    assert second == first
    next(tmp_path.glob("*.mp3")).write_bytes(b"broken")
    third = media.cached_synthesize_chapter(voice, chapter(), tmp_path)
    assert len(voice.texts) == 4
    assert third.mp3 == first.mp3


def test_bare_english_espeak_voice_is_accepted() -> None:
    assert media._piper_phonemizer("en").language == "en-gb"


def test_voice_catalog_keeps_defaults_and_pins_alternatives() -> None:
    assert media.voice_option("de").model == media.voice_option("de-DE", "male").model
    assert media.voice_option("de").model.sha256 == media.MODEL_SHA256
    assert media.voice_option("en").id == "en_US-lessac-high"
    assert media.default_voice("de") == "male"
    assert media.default_voice("en-US") == "female"
    female_de, male_en = media.voice_option("de", "female"), media.voice_option("en", "male")
    assert female_de.id == "de_DE-kerstin-low"
    assert female_de.model.url.endswith("/tts-models/vits-piper-de_DE-kerstin-low.tar.bz2")
    assert male_en.model.url.endswith("/tts-models/vits-piper-en_US-norman-medium.tar.bz2")
    assert len({option.model.sha256 for options in media.voices().values() for option in options}) == 4
    assert female_de.as_manifest() == {
        "gender": "female",
        "id": "de_DE-kerstin-low",
        "license": "CC0-1.0",
        "attribution": female_de.attribution,
    }
    with pytest.raises(ValueError, match="female and male"):
        media.voice_option("de", "child")


def test_cached_chapter_audio_is_keyed_by_selected_voice(tmp_path: Path) -> None:
    voice = FakeVoice()
    media.cached_synthesize_chapter(voice, chapter(), tmp_path)
    media.cached_synthesize_chapter(voice, chapter(), tmp_path, gender="male")
    assert len(voice.texts) == 2
    media.cached_synthesize_chapter(voice, chapter(), tmp_path, gender="female")
    assert len(voice.texts) == 4


def test_selected_voice_reuses_pinned_verification(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    verified: list[media.VoiceModel] = []

    def archive(cache: Path, model: media.VoiceModel) -> Path:
        verified.append(model)
        return cache / "a"

    monkeypatch.setattr(media, "_verified_archive", archive)
    monkeypatch.setattr(media, "_verified_model", lambda archive, cache, model: cache)
    assert media.prepare_voice(tmp_path, "en", gender="male") == (tmp_path.resolve(), "en_US-norman-medium.onnx")
    assert verified == [media.voice_option("en", "male").model]


def test_local_mp3_sample_timing_and_chapter_tags() -> None:
    voice = FakeVoice()
    result = synthesize_chapter(voice, chapter())
    assert voice.texts == ["künstliche Intelligenz hilft.", "Programmierschnittstelle prüfen."]
    assert result.segments[0].start_ms == media.MP3_DELAY_SAMPLES * 1000 // 24_000
    assert result.segments[0].end_ms - result.segments[0].start_ms == 1450
    assert result.segments[1].start_ms == result.segments[0].end_ms
    assert result.duration_ms >= result.segments[-1].end_ms
    info = cast(Any, mp3).MP3(io.BytesIO(result.mp3)).info
    assert info.sample_rate == 24_000
    assert info.channels == 1
    assert info.bitrate == 64_000
    tags = cast(Any, id3).ID3(io.BytesIO(result.mp3))
    assert tags["CHAP:s1"].start_time == result.segments[0].start_ms
    assert tags["CHAP:s2"].end_time == result.segments[1].end_ms
    assert tags["CTOC:toc"].child_element_ids == ["s1", "s2"]


def test_parallel_paragraphs_preserve_pcm_pauses_and_sample_timestamps(monkeypatch: pytest.MonkeyPatch) -> None:
    second_done = threading.Event()
    finished: list[str] = []
    encoded: list[media.Samples] = []
    original_encode = media._encode_mp3

    class DifferentDurations:
        def generate(self, text: str) -> VoiceAudio:
            rate = 22_050 if text.startswith("künstliche") else 24_000
            length = rate + (137 if rate == 22_050 else 113)
            samples = (np.sin(np.arange(length) * 0.1) * 0.1).astype(np.float32)
            return VoiceAudio(samples, rate)

    def encode(samples: media.Samples, segments: list[media.TimedSegment], title: str) -> bytes:
        encoded.append(samples.copy())
        return original_encode(samples, segments, title)

    monkeypatch.setattr(media, "_encode_mp3", encode)
    voice = DifferentDurations()
    sequential = synthesize_chapter(voice, chapter())

    def batch(texts: list[str]) -> list[VoiceAudio]:
        def generate(index: int, text: str) -> VoiceAudio:
            if index == 0:
                assert second_done.wait(timeout=3)
            result = voice.generate(text)
            finished.append(text)
            if index == 1:
                second_done.set()
            return result

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(generate, index, text) for index, text in enumerate(texts)]
            return [future.result() for future in futures]

    phases: list[tuple[str, int, int, int]] = []
    parallel = synthesize_chapter(voice, chapter(), batch=batch, timing=lambda *values: phases.append(values))
    assert finished[0].startswith("Programmierschnittstelle")
    assert parallel.segments == sequential.segments
    assert parallel.duration_ms == sequential.duration_ms
    assert np.array_equal(encoded[0], encoded[1])
    assert parallel.segments[0].end_ms == parallel.segments[1].start_ms
    assert [(phase, done, total) for phase, _, done, total in phases] == [
        ("synthesis", 0, 2),
        ("synthesis", 1, 2),
        ("synthesis", 2, 2),
        ("encode", 0, 1),
        ("encode", 1, 1),
    ]


def test_pronunciation_boundaries_and_loudness() -> None:
    assert normalize_german("KI, API und 20% z. B. SKI") == (
        "künstliche Intelligenz, Programmierschnittstelle und 20 Prozent zum Beispiel SKI"
    )
    wave = np.full(24_000, 0.01, dtype=np.float32)
    normalized = normalize_loudness(wave)
    assert float(np.sqrt(np.mean(normalized**2))) == pytest.approx(10 ** ((-16 + 0.691) / 20))
    assert np.max(np.abs(normalize_loudness(np.array([0.01, 1.0], dtype=np.float32)))) <= 0.892
    assert not normalize_loudness(np.zeros(100, dtype=np.float32)).any()


@pytest.mark.parametrize("rate", [0, -1])
def test_invalid_sample_rate(rate: int) -> None:
    with pytest.raises(ValueError, match="positive"):
        resample(np.ones(100, dtype=np.float32), rate)


def test_invalid_audio_and_resampling() -> None:
    assert len(resample(np.ones(44_100, dtype=np.float32), 44_100)) == 24_000
    with pytest.raises(ValueError, match="nonempty"):
        resample(np.zeros(0, dtype=np.float32), 24_000)
    with pytest.raises(ValueError, match="nonfinite"):
        resample(np.array([np.nan], dtype=np.float32), 24_000)
    with pytest.raises(ValueError, match="mono"):
        resample(np.ones((2, 3), dtype=np.float32), 24_000)


def test_rejects_cached_archive_tampering(tmp_path: Path) -> None:
    archive = tmp_path / f"{media.MODEL_NAME}.tar.bz2"
    archive.write_bytes(b"untrusted")
    with pytest.raises(ValueError, match="pinned SHA"):
        media._verified_archive(tmp_path)


def archive_bytes(
    *, unsafe: bool = False, name: str = media.MODEL_NAME, filename: str = "de_DE-thorsten-high.onnx"
) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:bz2") as archive:
        for relative in [filename, "tokens.txt", "espeak-ng-data/voice"]:
            member = tarfile.TarInfo(f"{name}/{relative}")
            member.size = 5
            archive.addfile(member, io.BytesIO(b"model"))
        if unsafe:
            member = tarfile.TarInfo(f"{name}/../escape")
            member.size = 1
            archive.addfile(member, io.BytesIO(b"x"))
    return output.getvalue()


def test_model_bootstrap_checks_digest_and_restores_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = archive_bytes()
    monkeypatch.setattr(media, "MODEL_SHA256", hashlib.sha256(payload).hexdigest())
    transport = httpx.MockTransport(lambda _: httpx.Response(200, content=payload))
    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: real_client(transport=transport, **kwargs))
    archive = media._verified_archive(tmp_path)
    assert archive.read_bytes() == payload
    assert media._verified_archive(tmp_path) == archive
    model_dir = media._extract_model(archive, tmp_path)
    (model_dir / "tokens.txt").write_text("tampered", encoding="utf-8")
    media._extract_model(archive, tmp_path)
    assert (model_dir / "tokens.txt").read_bytes() == b"model"


def test_verified_model_skips_decompression_until_cache_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = archive_bytes()
    monkeypatch.setattr(media, "MODEL_SHA256", hashlib.sha256(payload).hexdigest())
    archive = tmp_path / f"{media.MODEL_NAME}.tar.bz2"
    archive.write_bytes(payload)
    model = media._model("de")
    real_extract = media._extract_model
    extractions: list[Path] = []

    def counting_extract(source: Path, cache: Path, voice: media.VoiceModel | None = None) -> Path:
        extractions.append(source)
        return real_extract(source, cache, voice)

    monkeypatch.setattr(media, "_extract_model", counting_extract)
    model_dir, _ = media.prepare_voice(tmp_path)
    assert media.prepare_voice(tmp_path)[0] == model_dir
    assert len(extractions) == 1
    (model_dir / "tokens.txt").write_bytes(b"MODEL")
    media.prepare_voice(tmp_path)
    assert len(extractions) == 2
    assert (model_dir / "tokens.txt").read_bytes() == b"model"
    media._stamp_path(tmp_path, model).write_text('{"archiveSha256": "other", "files": {}}', encoding="utf-8")
    media.prepare_voice(tmp_path)
    assert len(extractions) == 3
    archive.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="pinned SHA"):
        media.prepare_voice(tmp_path)


def test_model_download_mismatch_and_zip_slip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(200, content=b"wrong"))
    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: real_client(transport=transport, **kwargs))
    with pytest.raises(ValueError, match="pinned SHA"):
        media._verified_archive(tmp_path)
    assert not list(tmp_path.glob("*.download"))
    archive = tmp_path / "unsafe.tar.bz2"
    archive.write_bytes(archive_bytes(unsafe=True))
    with pytest.raises(ValueError, match="Unsafe"):
        media._extract_model(archive, tmp_path)


def test_load_voice_returns_package_owned_engines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[Path] = []
    monkeypatch.setattr(media, "_verified_archive", lambda path, _model: path / "archive")
    monkeypatch.setattr(media, "_extract_model", lambda _archive, path, _model: path)

    def fake_engine(path: Path, _filename: str) -> FakeVoice:
        calls.append(path)
        return FakeVoice()

    monkeypatch.setattr(media, "PiperVoice", fake_engine)
    assert media.load_voice(tmp_path) is not media.load_voice(tmp_path)
    assert calls == [tmp_path.resolve(), tmp_path.resolve()]


def test_english_keeps_technical_abbreviations() -> None:
    voice = FakeVoice()
    synthesize_chapter(voice, chapter(), language="en")
    assert voice.texts == ["KI hilft.", "API prüfen."]
    english = media._model("en")
    assert english.filename == "en_US-lessac-high.onnx"
    assert english.sha256 == media.ENGLISH_MODEL_SHA256
    assert english.url.endswith(f"{media.ENGLISH_MODEL_NAME}.tar.bz2")
    with pytest.raises(ValueError, match="languages"):
        synthesize_chapter(voice, chapter(), language="fr")


def test_cancellation_stops_between_segments() -> None:
    cancel = threading.Event()
    cancel.set()
    voice = FakeVoice()
    with pytest.raises(InterruptedError, match="cancelled"):
        synthesize_chapter(voice, chapter(), cancel=cancel)
    assert not voice.texts


@pytest.mark.parametrize("language", ["de", "en"])
def test_public_model_override_and_unique_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, language: str
) -> None:
    payload = archive_bytes(name="custom-pinned", filename="custom.onnx")
    model = media.VoiceModel(
        "custom-pinned", "custom.onnx", "https://models.example/custom.tar.bz2", hashlib.sha256(payload).hexdigest()
    )
    requests: list[str] = []
    calls: list[tuple[Path, str]] = []

    def response(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        return httpx.Response(200, content=payload)

    transport = httpx.MockTransport(response)
    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: real_client(transport=transport, **kwargs))

    def fake_engine(path: Path, filename: str) -> FakeVoice:
        calls.append((path, filename))
        return FakeVoice()

    monkeypatch.setattr(media, "PiperVoice", fake_engine)
    stale = tmp_path / f"{model.name}.{os.getpid()}.download"
    stale.write_bytes(b"orphaned previous process download")
    first = media.load_voice(tmp_path, language, model=model)
    second = media.load_voice(tmp_path, language, model=model)
    assert first is not second
    assert requests == [model.url]
    assert calls == [(tmp_path / model.name, model.filename)] * 2
    assert stale.read_bytes() == b"orphaned previous process download"
    assert list(tmp_path.glob("*.download")) == [stale]
    stale.unlink()


@pytest.mark.parametrize(
    "change",
    [
        {"sha256": ""},
        {"sha256": "0" * 63},
        {"sha256": "g" * 64},
        {"name": "../escape"},
        {"filename": "../model.onnx"},
        {"url": "http://models.example/model"},
        {"url": "file:///model"},
        {"url": "https://user:password@models.example/model"},
        {"url": "https://models.example:bad/model"},
    ],
)
def test_model_override_requires_safe_names_url_and_explicit_pin(change: dict[str, str]) -> None:
    fields = {
        "name": "custom",
        "filename": "custom.onnx",
        "url": "https://models.example/model.tar.bz2",
        "sha256": "a" * 64,
    }
    fields.update(change)
    with pytest.raises(ValueError, match="Voice model"):
        media.VoiceModel(**fields)


def test_concurrent_loads_share_archive_not_engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = archive_bytes()
    model = media.VoiceModel(
        media.MODEL_NAME, "de_DE-thorsten-high.onnx", media.MODEL_URL, hashlib.sha256(payload).hexdigest()
    )
    requests: list[str] = []

    def response(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        return httpx.Response(200, content=payload)

    real_client = httpx.Client
    transport = httpx.MockTransport(response)
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: real_client(transport=transport, **kwargs))
    monkeypatch.setattr(media, "PiperVoice", lambda _path, _filename: FakeVoice())
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: media.load_voice(tmp_path, model=model), range(2)))
    assert results[0] is not results[1]
    assert requests == [model.url]
    assert not list(tmp_path.glob("*.download"))
    assert not list(tmp_path.rglob("*.extract"))


def test_voice_cache_lock_blocks_other_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lock_path = tmp_path / f"{media.MODEL_NAME}.lock"
    checks: list[str] = []
    monkeypatch.setattr(media, "_verified_archive", lambda path, _model: path / "archive")
    monkeypatch.setattr(media, "_extract_model", lambda _archive, path, _model: path)
    code = (
        "import sys\nfrom filelock import FileLock, Timeout\n"
        "try:\n"
        " with FileLock(sys.argv[1], timeout=0):\n  print('acquired')\n"
        "except Timeout:\n print('blocked')\n"
    )

    def fake_engine(_path: Path, _filename: str) -> FakeVoice:
        probe = subprocess.run(  # noqa: S603 - fixed interpreter, no shell, only owned lock path
            [sys.executable, "-c", code, str(lock_path)], check=True, capture_output=True, text=True, timeout=10
        )
        checks.append(probe.stdout.strip())
        return FakeVoice()

    monkeypatch.setattr(media, "PiperVoice", fake_engine)
    media.load_voice(tmp_path)
    assert checks == ["blocked"]
    with FileLock(lock_path, timeout=0):
        assert lock_path.exists()


def test_piper_rejects_runtime_without_phoneme_input(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(media, "_preload_windows_runtime", lambda: None)
    monkeypatch.setitem(sys.modules, "sherpa_onnx", SimpleNamespace(__version__="2.0.3"))
    with pytest.raises(RuntimeError, match="GenerationConfig"):
        media.PiperVoice(tmp_path)


@pytest.mark.parametrize("empty", [False, True])
def test_piper_frontend_configuration_and_empty_audio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, empty: bool
) -> None:
    monkeypatch.setattr(media, "_preload_windows_runtime", lambda: None)
    configurations: list[dict[str, Any]] = []

    def config(**kwargs: Any) -> SimpleNamespace:
        configurations.append(kwargs)
        return SimpleNamespace(**kwargs)

    inputs: list[tuple[str, SimpleNamespace]] = []
    phonemizer = SimpleNamespace(phonemize=lambda _texts, **_kwargs: ["h\u0259l\u02c8o\u028a."])
    monkeypatch.setattr(media, "_piper_phonemizer", lambda language: phonemizer)

    def generate(text: str, generation: SimpleNamespace) -> SimpleNamespace:
        inputs.append((text, generation))
        return SimpleNamespace(
            samples=np.zeros(0 if empty else 100, dtype=np.float32),
            sample_rate=22_050,
        )

    module = SimpleNamespace(
        __version__="2.0.3",
        GenerationConfig=SimpleNamespace,
        OfflineTtsVitsModelConfig=config,
        OfflineTtsModelConfig=config,
        OfflineTtsConfig=config,
        OfflineTts=lambda _config: SimpleNamespace(generate=generate, lang="en-us"),
    )
    monkeypatch.setitem(sys.modules, "sherpa_onnx", module)
    voice = media.PiperVoice(tmp_path, "en_US-lessac-high.onnx")
    assert configurations[0]["model"] == str(tmp_path / "en_US-lessac-high.onnx")
    assert configurations[0]["data_dir"] == str(tmp_path / "espeak-ng-data")
    if empty:
        with pytest.raises(RuntimeError, match="empty audio"):
            voice.generate("Hello")
    else:
        assert len(voice.generate("Hello").samples) == 100
    assert inputs[0][0] == ""
    assert inputs[0][1].phoneme_codepoints == [[ord(c) for c in "h\u0259l\u02c8o\u028a."]]
    assert inputs[0][1].sid == 0
    assert inputs[0][1].speed == 1.0
    phonemizer.phonemize = lambda _texts, **_kwargs: [""]
    with pytest.raises(RuntimeError, match="empty phonemes"):
        voice.generate("Hello")
    assert len(inputs) == 1


def test_external_frontend_uses_bundled_espeak_and_model_language(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import Mock

    backend = Mock()
    wrapper = Mock()
    monkeypatch.setitem(
        sys.modules,
        "espeakng_loader",
        SimpleNamespace(get_library_path=lambda: "bundled-library", get_data_path=lambda: "bundled-data"),
    )
    monkeypatch.setitem(sys.modules, "phonemizer.backend", SimpleNamespace(EspeakBackend=backend))
    monkeypatch.setitem(sys.modules, "phonemizer.backend.espeak.wrapper", SimpleNamespace(EspeakWrapper=wrapper))
    assert media._piper_phonemizer("en-us") is backend.return_value
    wrapper.set_library.assert_called_once_with("bundled-library")
    wrapper.set_data_path.assert_called_once_with("bundled-data")
    backend.assert_called_once_with(
        "en-us", preserve_punctuation=True, with_stress=True, language_switch="remove-flags"
    )


def test_non_windows_runtime_does_not_import_windows_only_onnxruntime(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setitem(sys.modules, "onnxruntime", None)
    assert media._preload_windows_runtime() is None


def test_windows_runtime_preloads_packaged_dll_not_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import ctypes

    loads: list[str] = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("PATH", str(tmp_path / "old-runtime"))
    monkeypatch.setitem(
        sys.modules, "onnxruntime", SimpleNamespace(__file__=str(tmp_path / "onnxruntime" / "__init__.py"))
    )
    monkeypatch.setattr(ctypes, "WinDLL", lambda path: loads.append(path), raising=False)
    media._preload_windows_runtime()
    assert loads == [str(tmp_path / "onnxruntime" / "capi" / "onnxruntime.dll")]


def test_english_normalization_uses_english_lexicon() -> None:
    assert normalize_speech("AI, e.g. 20% via API", "en") == "AI, for example 20 percent via API"
    assert normalize_speech("KI 20%", "de") == normalize_german("KI 20%")
