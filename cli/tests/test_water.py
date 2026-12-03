"""Open water laid over a redraw where the model drew land on it."""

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
SIDE = 1536
# Google's water in Stora Värtan, and the blue the model draws water in.
GREY_GREEN = (65, 85, 81)
DRAWN_BLUE = (12, 84, 118)


def _plane(colour: tuple[int, int, int], grain: int, seed: int) -> "object":
    import numpy as np

    rng = np.random.default_rng(seed)
    noise = rng.integers(-grain, grain + 1, (SIDE, SIDE, 3))
    return np.clip(np.full((SIDE, SIDE, 3), colour) + noise, 0, 255).astype(np.int16)


def _image(array: "object") -> "object":
    import numpy as np
    from PIL import Image

    return Image.fromarray(np.asarray(array).astype(np.uint8))


def _town(array: "object", top: int, left: int, size: int, seed: int = 4) -> None:
    """Blocks of green trees, orange roofs and grey streets, as the model invents them."""
    import numpy as np

    rng = np.random.default_rng(seed)
    palette = np.array([(70, 140, 60), (200, 110, 70), (150, 150, 150), (60, 120, 50)])
    blocks = rng.integers(0, len(palette), (-(-size // 16), -(-size // 16)))
    patch = palette[blocks].repeat(16, axis=0).repeat(16, axis=1)
    array[top : top + size, left : left + size] = patch[:size, :size]


@unittest.skipUnless(AVAILABLE, "pillow and numpy are not installed")
class WaterTests(unittest.TestCase):
    def lay(self, source: "object", redrawn: "object") -> tuple["object", "object"]:
        from rutor.water import lay

        return lay(_image(source), _image(redrawn))

    def test_a_town_invented_on_open_water_is_painted_over(self) -> None:
        import numpy as np

        from rutor import water

        source = _plane(GREY_GREEN, 2, 1)
        redrawn = _plane(DRAWN_BLUE, 3, 2)
        _town(redrawn, 300, 400, 900)
        out, laid = self.lay(source, redrawn)
        self.assertTrue(laid.laid)
        self.assertGreater(laid.open, 0.95)
        self.assertGreater(laid.drawn_wrong, 0.3)
        drawn_water = water.drawn_as_water(water.small(out))
        self.assertGreater(float(drawn_water.mean()), 0.99)
        self.assertEqual(out.size, (SIDE, SIDE))

    def test_open_water_drawn_as_water_is_left_as_drawn(self) -> None:
        from rutor.water import lay

        source = _image(_plane(GREY_GREEN, 2, 1))
        redrawn = _image(_plane(DRAWN_BLUE, 3, 2))
        out, laid = lay(source, redrawn)
        self.assertIs(out, redrawn)
        self.assertFalse(laid.laid)
        self.assertGreater(laid.open, 0.95)
        self.assertLessEqual(laid.drawn_wrong, 0.001)

    def test_water_drawn_dark_teal_is_left_as_drawn(self) -> None:
        from rutor.water import lay

        source = _image(_plane(GREY_GREEN, 2, 1))
        redrawn = _image(_plane((32, 91, 87), 3, 2))
        out, laid = lay(source, redrawn)
        self.assertIs(out, redrawn)
        self.assertFalse(laid.laid)

    def test_land_and_its_shore_keep_the_model_s_drawing(self) -> None:
        import numpy as np

        source = _plane(GREY_GREEN, 2, 1)
        rng = np.random.default_rng(3)
        source[:, :500] = rng.integers(40, 160, (SIDE, 500, 3))
        redrawn = _plane(DRAWN_BLUE, 3, 2)
        redrawn[:, :500] = rng.integers(60, 200, (SIDE, 500, 3))
        _town(redrawn, 600, 900, 400)
        out, laid = self.lay(source, redrawn)
        self.assertTrue(laid.laid)
        after = np.asarray(out).astype(np.int16)
        # The land, up to its shore, is the model's drawing to the pixel.
        self.assertTrue(np.array_equal(after[:, :490], redrawn[:, :490]))
        # The invented island is gone.
        island = after[650:950, 950:1250]
        self.assertTrue(((island[..., 2] - island[..., 0]) >= 40).all())

    def test_a_pier_in_the_water_keeps_the_model_s_drawing(self) -> None:
        import numpy as np

        source = _plane(GREY_GREEN, 2, 1)
        source[700:724, 200:1300] = (190, 180, 160)
        redrawn = _plane(DRAWN_BLUE, 3, 2)
        redrawn[700:724, 200:1300] = (200, 170, 130)
        _town(redrawn, 1000, 300, 400)
        out, laid = self.lay(source, redrawn)
        self.assertTrue(laid.laid)
        # The feather's tail may reach a level or two into the pier's edge, never more.
        pier = np.asarray(out).astype(np.int16)[704:720, 260:1240]
        self.assertLessEqual(int(abs(pier - redrawn[704:720, 260:1240]).max()), 4)

    def test_a_greener_speck_in_the_water_leaves_no_spot(self) -> None:
        import numpy as np

        # 84_4: a speck of Google's water a shade greener than the rest, blue only 2 above red, kept
        # the model's own darker water in a disc around it, a dark spot in the laid water.
        source = _plane(GREY_GREEN, 2, 1)
        source[1000:1012, 1100:1112] = (70, 90, 72)
        redrawn = _plane(DRAWN_BLUE, 3, 2)
        redrawn[960:1052, 1060:1152] = (2, 60, 170)
        _town(redrawn, 200, 200, 600)
        out, laid = self.lay(source, redrawn)
        self.assertTrue(laid.laid)
        after = np.asarray(out).astype(np.float64)
        spot = after[990:1022, 1090:1122].reshape(-1, 3).mean(axis=0)
        around = after[1150:1250, 1100:1200].reshape(-1, 3).mean(axis=0)
        self.assertLess(abs(spot - around).max(), 3.0, (spot, around))

    def test_a_boat_in_the_water_keeps_the_model_s_drawing(self) -> None:
        import numpy as np

        source = _plane(GREY_GREEN, 2, 1)
        source[1000:1012, 1100:1140] = (225, 225, 220)
        redrawn = _plane(DRAWN_BLUE, 3, 2)
        redrawn[1000:1012, 1100:1140] = (240, 240, 235)
        _town(redrawn, 200, 200, 600)
        out, laid = self.lay(source, redrawn)
        self.assertTrue(laid.laid)
        boat = np.asarray(out).astype(np.int16)[1000:1012, 1100:1140]
        self.assertLessEqual(int(abs(boat - redrawn[1000:1012, 1100:1140]).max()), 4)

    def test_no_open_water_leaves_the_redraw_alone(self) -> None:
        import numpy as np
        from rutor.water import lay

        rng = np.random.default_rng(5)
        source = _image(rng.integers(40, 200, (SIDE, SIDE, 3)))
        redrawn = _image(rng.integers(40, 200, (SIDE, SIDE, 3)))
        out, laid = lay(source, redrawn)
        self.assertIs(out, redrawn)
        self.assertEqual((laid.open, laid.laid), (0.0, False))

    def test_a_smooth_green_field_is_not_water(self) -> None:
        from rutor import water

        # Sports turf and grass are as smooth as water, and green above blue, but saturated.
        for colour in ((63, 118, 97), (75, 121, 99), (89, 124, 89)):
            source = water.small(_image(_plane(colour, 2, 1)))
            self.assertFalse(water.open_water(source).any(), colour)

    def test_laid_water_follows_the_source_s_brightness(self) -> None:
        import numpy as np

        def laid_colour(source_colour: tuple[int, int, int]) -> "object":
            redrawn = _plane(DRAWN_BLUE, 3, 2)
            _town(redrawn, 0, 0, SIDE)
            out, laid = self.lay(_plane(source_colour, 2, 1), redrawn)
            self.assertTrue(laid.laid)
            return np.asarray(out)[600:900, 600:900].reshape(-1, 3).mean(axis=0)

        dark = laid_colour((40, 54, 80))
        light = laid_colour((82, 105, 93))
        # As the model draws it: Lidingö's dark water darker, Stora Värtan's lighter.
        self.assertLess(dark[1] + 15, light[1])
        # LAY_BASE + LAY_SLOPE * brightness: 58 for the dark water, 93 for the light.
        self.assertTrue(abs(dark - (9, 62, 117)).max() < 4, dark)
        self.assertTrue(abs(light - (22, 109, 133)).max() < 4, light)

    def test_neighbouring_cells_laid_from_one_sea_meet_without_a_step(self) -> None:
        import numpy as np

        # One sea, a little lighter to the east, cut into two cells side by side.
        rng = np.random.default_rng(6)
        ramp = np.linspace(-6, 6, 2 * SIDE)[None, :, None]
        sea = np.clip(np.array(GREY_GREEN)[None, None, :] + ramp + rng.integers(-2, 3, (SIDE, 2 * SIDE, 3)), 0, 255)
        west, east = sea[:, :SIDE], sea[:, SIDE:]
        drawn = _plane(DRAWN_BLUE, 3, 2)
        _town(drawn, 0, 0, SIDE)
        out_west, _ = self.lay(west, drawn)
        out_east, _ = self.lay(east, drawn)
        edge_west = np.asarray(out_west).astype(np.float64)[:, -8:].mean(axis=(0, 1))
        edge_east = np.asarray(out_east).astype(np.float64)[:, :8].mean(axis=(0, 1))
        self.assertLess(abs(edge_west - edge_east).max(), 2.0)

    def test_the_same_cell_is_laid_the_same_every_time(self) -> None:
        source = _plane(GREY_GREEN, 2, 1)
        redrawn = _plane(DRAWN_BLUE, 3, 2)
        _town(redrawn, 300, 300, 600)
        first, _ = self.lay(source, redrawn)
        second, _ = self.lay(source, redrawn)
        self.assertEqual(first.tobytes(), second.tobytes())

    def test_a_laid_open_sea_passes_the_check(self) -> None:
        from rutor.check import problems

        source = _plane(GREY_GREEN, 2, 1)
        redrawn = _plane(DRAWN_BLUE, 3, 2)
        _town(redrawn, 0, 0, SIDE)
        out, laid = self.lay(source, redrawn)
        self.assertTrue(laid.laid)
        self.assertEqual(problems(_image(source), out), [])


if __name__ == "__main__":
    unittest.main()
