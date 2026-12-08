import unittest
import zipfile
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

import generate


class CoverTests(unittest.TestCase):
    def test_build_and_restyle_preserve_transparent_logo_exterior(self) -> None:
        with (
            TemporaryDirectory() as directory,
            patch.object(generate, "make_tts"),
            patch.object(generate, "CHAPTERS", []),
        ):
            out = Path(directory) / "sample.clpkg"
            generate.build(Path(directory), out)
            for operation in ("build", "restyle"):
                with self.subTest(operation=operation):
                    if operation == "restyle":
                        generate.restyle(out)
                    with zipfile.ZipFile(out) as package:
                        cover = Image.open(BytesIO(package.read("cover.png")))
                        self.assertEqual(cover.mode, "RGBA")
                        self.assertEqual(cover.getpixel((0, 0))[3], 0)
                        self.assertEqual(cover.getpixel((256, 256))[3], 255)


class PiperGenerationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.chapter = generate.ChapterSpec("c1", "Test", [("s1", "Hallo.")], [], [])
        self.frontend = Mock()
        self.frontend.phonemize.return_value = ["h\u02c8alo\u02d0."]
        self.engine = Mock(lang="de")
        self.engine.generate.return_value = SimpleNamespace(
            samples=np.full(22_050, 0.1, dtype=np.float32), sample_rate=22_050
        )

    def test_sherpa2_receives_phonemes_and_returns_timed_mp3(self) -> None:
        with patch.object(generate, "_piper_phonemizer", return_value=self.frontend) as factory:
            mp3, segments, duration = generate.synthesize(self.engine, self.chapter)
        factory.assert_called_once_with("de")
        self.frontend.phonemize.assert_called_once_with(["Hallo."], strip=True)
        text, config = self.engine.generate.call_args.args
        self.assertEqual(text, "")
        self.assertEqual(config.phoneme_codepoints, [[ord(c) for c in "h\u02c8alo\u02d0."]])
        self.assertGreater(len(mp3), 100)
        self.assertEqual(duration, 1450)
        self.assertEqual(segments[0]["endMs"], duration)

    def test_empty_phonemes_fail_before_native_generation(self) -> None:
        self.frontend.phonemize.return_value = [""]
        with (
            patch.object(generate, "_piper_phonemizer", return_value=self.frontend),
            self.assertRaisesRegex(RuntimeError, "empty phonemes"),
        ):
            generate.synthesize(self.engine, self.chapter)
        self.engine.generate.assert_not_called()

    def test_invalid_native_audio_never_becomes_a_silent_sample_package(self) -> None:
        for samples, rate in [
            (np.zeros(0), 22_050),
            (np.ones(100), 0),
            (np.array([np.nan]), 22_050),
            (np.ones((2, 100)), 22_050),
        ]:
            with self.subTest(rate=rate, shape=samples.shape):
                self.engine.generate.return_value = SimpleNamespace(samples=samples, sample_rate=rate)
                with (
                    patch.object(generate, "_piper_phonemizer", return_value=self.frontend),
                    self.assertRaisesRegex(RuntimeError, "invalid or empty audio"),
                ):
                    generate.synthesize(self.engine, self.chapter)


if __name__ == "__main__":
    unittest.main()
