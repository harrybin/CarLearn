import unittest
from pathlib import Path

from PIL import Image

DESIGN = Path(__file__).resolve().parents[2] / "docs" / "design"


class LogoTransparencyTests(unittest.TestCase):
    def test_disc_stays_opaque_with_antialiased_transparent_exterior(self) -> None:
        for name in ("play-icon-512.png", "logo-transparent-512.png"):
            with self.subTest(name=name), Image.open(DESIGN / name) as image:
                self.assertEqual(image.size, (512, 512))
                self.assertEqual(image.mode, "RGBA")
                alpha = image.getchannel("A")
                self.assertEqual(alpha.getextrema(), (0, 255))
                for point in ((0, 0), (511, 0), (0, 511), (511, 511), (256, 20)):
                    self.assertEqual(alpha.getpixel(point), 0)
                self.assertEqual(alpha.getpixel((256, 60)), 255)
                self.assertEqual(alpha.getpixel((256, 256)), 255)
                self.assertTrue(any(0 < value < 255 for value in alpha.get_flattened_data()))
                self.assertEqual(alpha.getbbox(), (51, 51, 461, 461))

    def test_windows_icon_has_no_opaque_square_background(self) -> None:
        with Image.open(DESIGN / "learnontheroad.ico") as image:
            alpha = image.convert("RGBA").getchannel("A")
            self.assertEqual(alpha.getpixel((0, 0)), 0)
            self.assertEqual(alpha.getpixel((128, 128)), 255)


if __name__ == "__main__":
    unittest.main()
