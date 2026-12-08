import multiprocessing
import os
import threading
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import numpy as np
import pytest

from learnontheroad_studio import speech_pool
from learnontheroad_studio.media import VoiceAudio, voice_model
from learnontheroad_studio.speech_pool import SpeechPool


class ProcessTestVoice:
    def generate(self, text: str) -> VoiceAudio:
        return VoiceAudio(np.array([os.getpid(), len(text)], dtype=np.float32), 24_000)


def initialize_fake_voice() -> None:
    speech_pool._voice = ProcessTestVoice()


def test_orphaned_inference_worker_exits_when_its_own_parent_dies(monkeypatch: pytest.MonkeyPatch) -> None:
    parent = Mock()
    exit_process = Mock()
    monkeypatch.setattr(multiprocessing, "parent_process", lambda: parent)
    monkeypatch.setattr(os, "_exit", exit_process)
    speech_pool._exit_with_parent()
    parent.join.assert_called_once_with()
    exit_process.assert_called_once_with(1)


def test_native_worker_initializes_once_with_budget_and_observes_cancellation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    constructor = Mock(return_value=ProcessTestVoice())
    cancel = threading.Event()
    monkeypatch.setattr(speech_pool, "_voice", None)
    monkeypatch.setattr(speech_pool, "_cancel", None)
    monkeypatch.setattr(speech_pool, "PiperVoice", constructor)
    with pytest.raises(RuntimeError, match="not initialized"):
        speech_pool._generate("before initialization")
    speech_pool._initialize(tmp_path, "voice.onnx", 3, cancel)
    speech_pool._generate("first paragraph")
    speech_pool._generate("second paragraph")
    constructor.assert_called_once_with(tmp_path, "voice.onnx", num_threads=3)
    cancel.set()
    with pytest.raises(InterruptedError, match="cancelled"):
        speech_pool._generate("queued paragraph")


def test_real_spawn_workers_reuse_engines_and_keep_paragraph_order(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configurations: list[dict[str, Any]] = []
    prepare = Mock(return_value=(tmp_path, "voice.onnx"))
    monkeypatch.setattr(speech_pool, "prepare_voice", prepare)

    def executor(**kwargs: Any) -> ProcessPoolExecutor:
        configurations.append(kwargs)
        return ProcessPoolExecutor(
            max_workers=kwargs["max_workers"], mp_context=kwargs["mp_context"], initializer=initialize_fake_voice
        )

    monkeypatch.setattr(speech_pool, "ProcessPoolExecutor", executor)
    voice = voice_model("de", "female")
    pool = SpeechPool(tmp_path, "de", 2, threading.Event(), voice)
    try:
        first = list(pool.generate_many(["short", "a longer paragraph", "last"]))
        second = list(pool.generate_many(["reuse"]))
    finally:
        pool.close()
    assert [int(audio.samples[1]) for audio in first] == [5, 18, 4]
    assert all(int(audio.samples[0]) != os.getpid() for audio in [*first, *second])
    assert len({int(audio.samples[0]) for audio in [*first, *second]}) <= 2
    assert len(configurations) == 1
    assert configurations[0]["mp_context"].get_start_method() == "spawn"
    assert configurations[0]["initializer"] is speech_pool._initialize
    prepare.assert_called_once_with(tmp_path, "de", model=voice)
    assert multiprocessing.active_children() == []


def test_cancel_stops_pending_paragraphs_and_does_not_prepare_cached_models(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cancel = threading.Event()
    prepare = Mock()
    monkeypatch.setattr(speech_pool, "prepare_voice", prepare)
    pool = SpeechPool(tmp_path, "de", 2, cancel)
    cancel.set()
    with pytest.raises(InterruptedError, match="cancelled"):
        list(pool.generate_many(["unused"]))
    pool.close()
    prepare.assert_not_called()


def test_paragraph_failure_is_not_swallowed_and_workers_are_drained(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(speech_pool, "prepare_voice", lambda *_args, **_kwargs: (tmp_path, "voice.onnx"))

    def executor(**kwargs: Any) -> ThreadPoolExecutor:
        return ThreadPoolExecutor(max_workers=kwargs["max_workers"])

    def fail(_text: str) -> VoiceAudio:
        raise TimeoutError("Inference timeout")

    monkeypatch.setattr(speech_pool, "ProcessPoolExecutor", executor)
    monkeypatch.setattr(speech_pool, "_generate", fail)
    pool = SpeechPool(tmp_path, "de", 2, threading.Event())
    try:
        with pytest.raises(TimeoutError, match="Inference timeout"):
            list(pool.generate_many(["one", "two", "never queued"]))
    finally:
        pool.close()


@pytest.mark.parametrize(("cpus", "limit", "expected"), [(None, 5, 1), (2, 5, 1), (8, 5, 4), (20, 2, 2)])
def test_speech_worker_budget_respects_cpu_and_user_limit(
    monkeypatch: pytest.MonkeyPatch,
    cpus: int | None,
    limit: int,
    expected: int,
) -> None:
    monkeypatch.setattr(os, "cpu_count", lambda: cpus)
    assert speech_pool.default_speech_workers(limit) == expected
