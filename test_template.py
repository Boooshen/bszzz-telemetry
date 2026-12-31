"""Offline tests and synthetic preview. No source video or location data required."""
import struct
import unittest
from pathlib import Path

import numpy as np
from PIL import Image
import gpmf
import hud
from render import layout, seconds
from signals import compute, Signals, smooth


def demo():
    t = np.arange(-6, 3, .01)
    turn = 1.27 * np.tanh(4 * (t + .42))
    accel = .2 * np.sin(2.4 * t + .4)
    avg = smooth(np.hypot(turn, accel), .23)
    speed = 67 + 7 * np.sin(t + .65)
    return Signals(t, speed, turn, accel, avg)


def preview(filename):
    mask = hud.panel_mask()
    panel = hud.draw(0, demo()).resize(mask.size, Image.Resampling.LANCZOS)
    panel.putalpha(mask)
    # Swatches below the synthetic preview are a key for the README only.
    key = Image.new("RGB", hud.xy(372, 42), hud.body)
    for i, (g, _) in enumerate(hud.G_STOPS):
        hud.number(key, 31 + 62 * i, 9, f"{g:.2f}", 14, hud.g_color(g))
    for x in range(18 * hud.S, 354 * hud.S):
        g = (x - 18 * hud.S) * 1.5 / (336 * hud.S - 1)
        key.paste(hud.g_color(g), (x, 30 * hud.S, x + 1, 33 * hud.S))
    height = round(panel.height * 42 / 128)
    sheet = Image.new("RGBA", (panel.width, panel.height + 12 + height))
    sheet.paste(panel, (0, 0))
    sheet.paste(key.resize((panel.width, height), Image.Resampling.LANCZOS), (0, panel.height + 12))
    sheet.save(filename)


class Tests(unittest.TestCase):
    def test_time(self):
        self.assertEqual(seconds("00:40") - seconds("00:10"), 30)
        self.assertAlmostEqual(seconds("1:02:03.5"), 3723.5)
        with self.assertRaises(ValueError):
            seconds("4:65")

    def test_layout(self):
        self.assertEqual(layout(2704, 2028), ((698, 240), 1724, 1698))
        self.assertEqual(layout(1440, 1080), ((372, 128), 918, 904))

    def test_gpmf_record(self):
        record = struct.pack(">4scBHh", b"SCAL", b"s", 2, 1, 417) + bytes(2)
        self.assertEqual(gpmf.numbers(dict(gpmf.records(record))[b"SCAL"]).item(), 417)
        with self.assertRaises(ValueError):
            list(gpmf.records(record[:9]))

    def test_circle(self):
        # Synthetic 20 m/s on a 40 m radius.
        t = np.arange(0, 30, .1)
        x, y = 40 * np.cos(.5 * t), 40 * np.sin(.5 * t)
        gps = np.column_stack((t, y / 110574, x / 111319, t * 0, t * 0 + 20))
        data = compute(gps, None, 8, 22)
        self.assertAlmostEqual(data.sample("kmh", 12), 72, places=2)
        self.assertAlmostEqual(data.sample("lateral", 12), -10 / 9.80665, places=2)
        self.assertAlmostEqual(data.sample("average", 12), 10 / 9.80665, places=2)

    def test_identity_and_corners(self):
        data = demo()
        plain = np.asarray(hud.draw(0, data))
        marked = np.asarray(hud.draw(0, data, "bszzz"))
        self.assertFalse(np.array_equal(plain, marked))
        self.assertTrue(np.array_equal(plain[:, :124 * hud.S], marked[:, :124 * hud.S]))
        for size in [(372, 128), (698, 240)]:
            mask = np.asarray(hud.panel_mask(size))
            self.assertEqual(mask[0, 0], 0)
            self.assertEqual(mask[size[1] // 2, size[0] // 2], 255)
            self.assertTrue(np.array_equal(mask, mask[:, ::-1]))
            self.assertTrue(np.array_equal(mask, mask[::-1, :]))

    def test_g_color(self):
        self.assertEqual(hud.g_color(.8), (112, 214, 255))
        self.assertEqual(hud.g_color(-.1), hud.g_color(0))
        self.assertEqual(hud.g_color(2), hud.g_color(1.5))
        colors = np.array([hud.g_color(g) for g in np.linspace(0, 1.5, 1501)])
        self.assertLessEqual(np.abs(np.diff(colors, axis=0)).max(), 1)
        self.assertTrue(np.all(np.diff(colors[:, 0]) <= 0))
        self.assertTrue(np.all(np.diff(colors[:, 2]) >= 0))
        self.assertTrue(np.all(colors[:, 0] < colors[:, 1]))
        self.assertTrue(np.all(colors[:, 1] < colors[:, 2]))

    def test_panel(self):
        self.assertEqual(hud.panel_mask().getpixel((0, 0)), 0)
        pic = hud.draw(0, demo())
        pixels = np.asarray(pic)
        ice = np.all(pixels == (112, 214, 255), axis=2)
        data = demo()
        for level in (.15, .5, .8, 1., 1.3, 1.5, 1.75):
            data.average[:] = level
            current = np.asarray(hud.draw(0, data))
            digits = current[51*hud.S:83*hud.S, 250*hud.S:]
            self.assertGreater(np.all(digits == hud.g_color(level), axis=2).sum(), 100)
            self.assertTrue(np.array_equal(current[:, :124*hud.S], pixels[:, :124*hud.S]))
        self.assertGreater(ice[90*hud.S:, 139*hud.S:].sum(), 100)
        self.assertFalse(ice[:, :247*hud.S][:90*hud.S].any())
        self.assertGreater(np.all(np.asarray(pic) == (234, 255, 38), axis=2).sum(), 100)


if __name__ == "__main__":
    unittest.main()
