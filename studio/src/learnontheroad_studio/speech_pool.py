"""Job-owned CPU speech processes; only verified model paths and PCM cross the boundary."""

from __future__ import annotations

import multiprocessing
import os
import threading
from collections import deque
from collections.abc import Iterator
from concurrent.futures import Future, ProcessPoolExecutor
from multiprocessing.synchronize import Event as ProcessEvent
from pathlib import Path
from typing import Protocol

from learnontheroad_studio.media import PiperVoice, Voice, VoiceAudio, VoiceModel, prepare_voice


class Cancellation(Protocol):
    def is_set(self) -> bool: ...


_voice: Voice | None = None
_cancel: Cancellation | None = None


def _exit_with_parent() -> None:
    parent = multiprocessing.parent_process()
    if parent is not None:
        parent.join()
        # A hard-killed desktop/CLI cannot drain its executor. Never leave orphaned inference workers.
        os._exit(1)


def _initialize(model_dir: Path, filename: str, threads: int, cancel: Cancellation) -> None:
    global _voice, _cancel
    threading.Thread(target=_exit_with_parent, daemon=True).start()
    _cancel = cancel
    _voice = PiperVoice(model_dir, filename, num_threads=threads)


def _generate(text: str) -> VoiceAudio:
    if _cancel is not None and _cancel.is_set():
        raise InterruptedError("Package generation cancelled")
    if _voice is None:
        raise RuntimeError("Speech worker was not initialized")
    return _voice.generate(text)


def default_speech_workers(chapter_parallelism: int) -> int:
    return min(chapter_parallelism, max(1, (os.cpu_count() or 1) // 2))


class SpeechPool:
    """Bounded paragraph prefetch; preserve each original paragraph's complete waveform."""

    def __init__(
        self, cache: Path, language: str, workers: int, cancel: Cancellation, model: VoiceModel | None = None
    ) -> None:
        self.cache = cache
        self.language = language
        self.model = model
        self.workers = workers
        self.cancel = cancel
        self._pool: ProcessPoolExecutor | None = None
        self._process_stop: ProcessEvent | None = None
        self._lock = threading.Lock()

    def _executor(self) -> ProcessPoolExecutor:
        with self._lock:
            if self.cancel.is_set():
                raise InterruptedError("Package generation cancelled")
            if self._pool is None:
                model_dir, filename = prepare_voice(self.cache, self.language, model=self.model)
                context = multiprocessing.get_context("spawn")
                self._process_stop = context.Event()
                self._pool = ProcessPoolExecutor(
                    max_workers=self.workers,
                    mp_context=context,
                    initializer=_initialize,
                    initargs=(
                        model_dir,
                        filename,
                        max(1, min(4, (os.cpu_count() or 1) // (2 * self.workers))),
                        self._process_stop,
                    ),
                )
            return self._pool

    def generate(self, text: str) -> VoiceAudio:
        return next(self.generate_many([text]))

    def generate_many(self, texts: list[str]) -> Iterator[VoiceAudio]:
        pending: deque[Future[VoiceAudio]] = deque()
        remaining = iter(texts)

        def submit() -> None:
            if self.cancel.is_set():
                raise InterruptedError("Package generation cancelled")
            text = next(remaining, None)
            if text is not None:
                pending.append(self._executor().submit(_generate, text))

        try:
            for _ in range(min(self.workers, len(texts))):
                submit()
            while pending:
                future = pending[0]
                while True:
                    if self.cancel.is_set():
                        raise InterruptedError("Package generation cancelled")
                    try:
                        audio = future.result(timeout=0.1)
                        break
                    except TimeoutError:
                        if future.done():
                            raise
                        continue
                pending.popleft()
                yield audio
                submit()
        finally:
            for future in pending:
                future.cancel()

    def close(self) -> None:
        if self._process_stop is not None:
            self._process_stop.set()
        if self._pool is not None:
            self._pool.shutdown(wait=True, cancel_futures=True)
