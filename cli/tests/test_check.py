"""The quality check that every redrawn cell passes before upload."""

from __future__ import annotations

import unittest


def _available() -> bool:
    try:
        import numpy
        from PIL import Image
    except ImportError:
        return False
    del numpy, Image
    return True


AVAILABLE = _available()


def _scene(seed: int = 3) -> "object":
    """A 1536 px source with blocks, streets and texture, like a city render."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(seed)
    image = np.full((1536, 1536, 3), 120, dtype=np.int16)
    for _ in range(140):
        x, y = rng.integers(0, 1440, 2)
        w, h = rng.integers(30, 160, 2)
        image[y : y + h, x : x + w] = rng.integers(40, 230, 3)
    image += rng.integers(-12, 13, image.shape)
    return Image.fromarray(np.clip(image, 0, 255).astype(np.uint8))


def _redrawn(source: "object") -> "object":
    import numpy as np
    from PIL import Image, ImageFilter

    shifted = np.asarray(source).astype(np.int16) + np.array((25, -15, 20), dtype=np.int16)
    image = Image.fromarray(np.clip(shifted, 0, 255).astype(np.uint8))
    return image.filter(ImageFilter.GaussianBlur(1.2))


@unittest.skipUnless(AVAILABLE, "pillow and numpy are not installed")
class CheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.source = _scene()
        self.good = _redrawn(self.source)

    def problems(self, redrawn: "object") -> list[str]:
        from rutor.check import problems

        return problems(self.source, redrawn)

    def test_good_redraw_passes(self) -> None:
        self.assertEqual(self.problems(self.good), [])

    def test_black_redraw_fails_blank_and_black(self) -> None:
        from PIL import Image

        found = " ".join(self.problems(Image.new("RGB", (1536, 1536), (0, 0, 0))))
        self.assertIn("blank", found)
        self.assertIn("near black", found)

    def test_flat_grey_fails_blank(self) -> None:
        from PIL import Image

        found = " ".join(self.problems(Image.new("RGB", (1536, 1536), (128, 128, 128))))
        self.assertIn("blank", found)

    def test_shifted_redraw_fails_alignment(self) -> None:
        import numpy as np
        from PIL import Image

        rolled = Image.fromarray(np.roll(np.asarray(self.good), 20, axis=1))
        found = " ".join(self.problems(rolled))
        self.assertIn("shifted", found)
        self.assertIn("20", found)

    def test_source_passed_through_fails(self) -> None:
        found = " ".join(self.problems(self.source))
        self.assertIn("not redrawn", found)

    def test_wrong_size_fails(self) -> None:
        found = " ".join(self.problems(self.good.resize((1024, 1024))))
        self.assertIn("size", found)

    def test_redraw_of_another_cell_fails_match(self) -> None:
        found = " ".join(self.problems(_redrawn(_scene(seed=11))))
        self.assertIn("no match", found)

    def test_open_water_without_structure_skips_the_alignment_test(self) -> None:
        import numpy as np
        from PIL import Image

        from rutor.check import problems

        rng = np.random.default_rng(5)
        water = np.clip(np.full((1536, 1536, 3), (30, 45, 35)) + rng.integers(-3, 4, (1536, 1536, 3)), 0, 255)
        source = Image.fromarray(water.astype(np.uint8))
        blue = np.clip(np.full((1536, 1536, 3), (20, 90, 140)) + rng.integers(-30, 31, (1536, 1536, 3)), 0, 255)
        self.assertEqual(problems(source, Image.fromarray(blue.astype(np.uint8))), [])

    def _bay(self) -> tuple["object", "object"]:
        """A source that is a calm blue bay with textured land along the left, and a clean redraw."""
        import numpy as np
        from PIL import Image

        rng = np.random.default_rng(7)
        source = np.clip(np.full((1536, 1536, 3), (40, 50, 75)) + rng.integers(-2, 3, (1536, 1536, 3)), 0, 255)
        source[:, :400] = rng.integers(40, 160, (1536, 400, 3))
        redrawn = np.clip(np.full((1536, 1536, 3), (15, 55, 140)) + rng.integers(-30, 31, (1536, 1536, 3)), 0, 255)
        redrawn[:, :400] = rng.integers(60, 200, (1536, 400, 3))
        return Image.fromarray(source.astype(np.uint8)), redrawn.astype(np.uint8)

    def test_open_water_kept_as_water_passes(self) -> None:
        from PIL import Image

        from rutor.check import problems

        source, redrawn = self._bay()
        self.assertNotIn("land in the water", " ".join(problems(source, Image.fromarray(redrawn))))

    def test_an_island_invented_in_open_water_fails(self) -> None:
        from PIL import Image

        from rutor.check import problems

        source, redrawn = self._bay()
        redrawn[900:1200, 700:1000] = (60, 140, 50)
        found = " ".join(problems(source, Image.fromarray(redrawn)))
        self.assertIn("land in the water", found)

    def _open_sea(self, source_colour: tuple[int, int, int], redrawn_colour: tuple[int, int, int]) -> tuple["object", "object"]:
        """A source that is smooth open water from edge to edge, as Google renders a wide bay, and
        a redraw of one colour with the model's grain."""
        import numpy as np
        from PIL import Image

        rng = np.random.default_rng(9)
        source = np.clip(np.full((1536, 1536, 3), source_colour) + rng.integers(-2, 3, (1536, 1536, 3)), 0, 255)
        redrawn = np.clip(np.full((1536, 1536, 3), redrawn_colour) + rng.integers(-3, 4, (1536, 1536, 3)), 0, 255)
        return Image.fromarray(source.astype(np.uint8)), redrawn.astype(np.uint8)

    def test_a_town_invented_in_grey_green_water_fails(self) -> None:
        from PIL import Image

        from rutor.check import problems

        # Stora Värtan as Google renders it: green a little above blue, no shore in the cell.
        source, redrawn = self._open_sea((65, 85, 81), (20, 90, 150))
        redrawn[300:1300, 500:1400] = (70, 140, 60)
        found = " ".join(problems(source, Image.fromarray(redrawn)))
        self.assertIn("land in the water", found)

    def test_grey_green_water_drawn_as_water_passes(self) -> None:
        from PIL import Image

        from rutor.check import problems

        source, redrawn = self._open_sea((82, 105, 93), (20, 90, 150))
        # Open water is rightly even: the blank and colour tests leave a sea cell alone.
        self.assertEqual(problems(source, Image.fromarray(redrawn)), [])

    def test_an_even_redraw_of_a_land_cell_is_still_blank(self) -> None:
        import numpy as np
        from PIL import Image

        from rutor.check import problems

        rng = np.random.default_rng(9)
        even = np.clip(np.full((1536, 1536, 3), (20, 90, 150)) + rng.integers(-3, 4, (1536, 1536, 3)), 0, 255)
        found = " ".join(problems(self.source, Image.fromarray(even.astype(np.uint8))))
        self.assertIn("blank", found)
        self.assertIn("too few colours", found)

    def test_water_drawn_dark_teal_is_not_land(self) -> None:
        from PIL import Image

        from rutor.check import problems

        source, redrawn = self._open_sea((40, 54, 80), (32, 91, 85))
        self.assertNotIn("land in the water", " ".join(problems(source, Image.fromarray(redrawn))))

    def test_a_smooth_green_field_is_not_water(self) -> None:
        from PIL import Image

        from rutor.check import measure

        # Sports turf and grass are as smooth as water, and green above blue, but saturated.
        source, redrawn = self._open_sea((63, 118, 97), (70, 150, 60))
        self.assertLess(measure(source, Image.fromarray(redrawn))["water"], 0.01)

    def test_posterised_redraw_fails(self) -> None:
        found = " ".join(self.problems(self.good.quantize(16).convert("RGB")))
        self.assertIn("colours", found)


if __name__ == "__main__":
    unittest.main()
