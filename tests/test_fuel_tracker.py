import argparse
import os
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from tools.acmock import data_provider, mock_ac, run


def _load_fuel_tracker(scenario="driving", csv_path=None):
    args = argparse.Namespace(
        csv=csv_path,
        loop=False,
        strict=False,
        scenario=scenario,
    )
    rt = run.build_runtime(args)
    run.install_mocks(rt)
    orig_cwd = os.getcwd()
    try:
        mod = run.load_app(os.path.join(REPO_ROOT, "python", "fuel_tracker", "fuel_tracker.py"))
    finally:
        os.chdir(orig_cwd)
    return rt, mod


def _label_map(scene):
    """Map control id -> label dict via runtime controls, and also return list."""
    return scene["labels"]


class TestFuelTrackerIssue35(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._orig_cwd = os.getcwd()

    def tearDown(self):
        os.chdir(self._orig_cwd)
        self._tmpdir.cleanup()

    def _init_with_temp_options(self, initial_scale_text=None):
        rt, mod = _load_fuel_tracker()
        opt_path = os.path.join(self._tmpdir.name, "options.dat")
        if initial_scale_text is not None:
            with open(opt_path, "w") as fh:
                fh.write(initial_scale_text)
        mod.OPTIONS_FILE = opt_path
        mod.acMain("1.0")
        return rt, mod, opt_path

    def _feed_lap(self, rt, mod, fuel_start, fuel_end, lap_count, session=2,
                  session_time_ms=600000.0, best_time="1:30:000"):
        # Frame 1: start moving so last_fuel is latched if needed
        rt.data.values.update({
            "SpeedKMH": 80.0,
            "LapCount": lap_count,
            "inPit": 0,
            "graphics.isInPit": 0,
            "graphics.session": session,
            "graphics.sessionTimeLeft": session_time_ms,
            "graphics.bestTime": best_time,
            "physics.fuel": fuel_start,
        })
        rt.reset_frame()
        mod.acUpdate(0.1)

        # Frame 2: cross finish line (LapCount increments) with fuel_end
        rt.data.values.update({
            "SpeedKMH": 120.0,
            "LapCount": lap_count + 1,
            "inPit": 0,
            "graphics.isInPit": 0,
            "graphics.session": session,
            "graphics.sessionTimeLeft": session_time_ms - 90000.0,
            "graphics.bestTime": best_time,
            "physics.fuel": fuel_end,
        })
        rt.reset_frame()
        mod.acUpdate(0.1)
        mod.onFormRender(0.1)
        return rt.scene()

    def test_ui_scalability_controls_and_geometry(self):
        rt, mod, opt_path = self._init_with_temp_options()
        scene = run.drive_once(rt, mod, 0.1, 0.1)

        self.assertEqual(scene["window"]["w"], 300.0)
        self.assertEqual(scene["window"]["h"], 225.0)

        buttons = {w["text"]: w for w in scene["widgets"] if w["type"] == "button"}
        self.assertIn("+", buttons)
        self.assertIn("-", buttons)

        title_sizes_1x = [l["size"] for l in scene["labels"] if l["text"] == "Lap 1"][0]
        box_widths_1x = [r["w"] for r in scene["rects"] if r["h"] == 1.0][0]

        # Click "+" twice -> 1.2x scale
        rt.dispatch_event({"id": buttons["+"]["id"], "kind": "click"})
        rt.dispatch_event({"id": buttons["+"]["id"], "kind": "click"})
        scene_scaled = run.drive_once(rt, mod, 0.1, 0.2)

        self.assertAlmostEqual(scene_scaled["window"]["w"], 360.0, places=3)
        self.assertAlmostEqual(scene_scaled["window"]["h"], 265.0, places=3)  # 200*1.2 + 25

        title_sizes_scaled = [l["size"] for l in scene_scaled["labels"] if l["text"] == "Lap 1"][0]
        box_widths_scaled = [r["w"] for r in scene_scaled["rects"] if r["h"] == 1.0][0]
        self.assertGreater(title_sizes_scaled, title_sizes_1x)
        self.assertGreater(box_widths_scaled, box_widths_1x)

        # Persisted to options.dat and restored on reload
        self.assertTrue(os.path.exists(opt_path))
        rt2, mod2, _ = self._init_with_temp_options("1.5")
        scene_reloaded = run.drive_once(rt2, mod2, 0.1, 0.3)
        self.assertAlmostEqual(mod2.window_scale, 1.5, places=3)
        self.assertAlmostEqual(scene_reloaded["window"]["w"], 450.0, places=3)
        self.assertAlmostEqual(scene_reloaded["window"]["h"], 325.0, places=3)

        # Invalid options.dat falls back gracefully to default 1.0
        rt3, mod3, _ = self._init_with_temp_options("not-a-number")
        scene_fallback = run.drive_once(rt3, mod3, 0.1, 0.4)
        self.assertAlmostEqual(mod3.window_scale, 1.0, places=3)
        self.assertAlmostEqual(scene_fallback["window"]["w"], 300.0, places=3)

    def test_ui_scale_clamping(self):
        rt, mod, _ = self._init_with_temp_options()
        scene = run.drive_once(rt, mod, 0.1, 0.1)
        buttons = {w["text"]: w for w in scene["widgets"] if w["type"] == "button"}

        for _ in range(30):
            rt.dispatch_event({"id": buttons["-"]["id"], "kind": "click"})
        self.assertGreaterEqual(mod.window_scale, 0.5)
        self.assertLessEqual(mod.window_scale, 1.0)
        min_w = rt.scene()["window"]["w"]
        self.assertGreater(min_w, 0.0)

        for _ in range(40):
            rt.dispatch_event({"id": buttons["+"]["id"], "kind": "click"})
        self.assertLessEqual(mod.window_scale, 3.0)
        self.assertGreater(mod.window_scale, 1.5)

    def test_color_coding_and_delta_from_average(self):
        rt, mod, _ = self._init_with_temp_options()

        # Feed 3 laps: 2.40 L (under avg), 2.50 L (at avg), 2.60 L (over avg)
        # mean = 2.50, std_dev = ~0.0816 -> Wait: 2.40 and 2.60 are > 1 std_dev,
        # so true_avg = 2.50!
        self._feed_lap(rt, mod, 50.00, 47.60, lap_count=0)
        self._feed_lap(rt, mod, 47.60, 45.10, lap_count=1)
        scene = self._feed_lap(rt, mod, 45.10, 42.50, lap_count=2)

        self.assertAlmostEqual(mod.true_avg, 2.50, places=2)

        # Verify value labels and delta labels by control id
        lap1_val = rt.controls[mod.label_fuel_lap1]
        lap2_val = rt.controls[mod.label_fuel_lap2]
        lap3_val = rt.controls[mod.label_fuel_lap3]

        lap1_delta = rt.controls[mod.label_fuel_lap1_delta]
        lap2_delta = rt.controls[mod.label_fuel_lap2_delta]
        lap3_delta = rt.controls[mod.label_fuel_lap3_delta]

        # Lap 1 (most recent) = 2.60 L -> over avg -> red, +0.10 L
        self.assertEqual(lap1_val["text"], "2.60 L")
        self.assertEqual(lap1_delta["text"], "+0.10 L")
        self.assertGreater(lap1_val["color"][0], lap1_val["color"][1])
        self.assertGreater(lap1_delta["color"][0], lap1_delta["color"][1])

        # Lap 2 = 2.50 L -> equal to avg -> white, 0.00 L
        self.assertEqual(lap2_val["text"], "2.50 L")
        self.assertEqual(lap2_delta["text"], "0.00 L")
        self.assertEqual(lap2_val["color"], (1.0, 1.0, 1.0, 1.0))

        # Lap 3 = 2.40 L -> under avg -> green, -0.10 L
        self.assertEqual(lap3_val["text"], "2.40 L")
        self.assertEqual(lap3_delta["text"], "-0.10 L")
        self.assertGreater(lap3_val["color"][1], lap3_val["color"][0])
        self.assertGreater(lap3_delta["color"][1], lap3_delta["color"][0])

        # Labels also appear in rendered scene with matching hex colors
        texts = [l["text"] for l in scene["labels"]]
        self.assertIn("+0.10 L", texts)
        self.assertIn("-0.10 L", texts)
        self.assertIn("0.00 L", texts)

    def test_single_lap_true_avg_and_session_reset(self):
        rt, mod, _ = self._init_with_temp_options()

        # 1 lap of 2.40 L should yield true_avg = 2.40 and 0.00 L delta
        self._feed_lap(rt, mod, 50.00, 47.60, lap_count=0, session=2)
        self.assertAlmostEqual(mod.true_avg, 2.40, places=2)
        self.assertEqual(rt.controls[mod.label_fuel_lap1_delta]["text"], "0.00 L")

        # Change session (race 2 -> practice 0): labels & deltas reset cleanly
        rt.data.values.update({"graphics.session": 0, "LapCount": 0, "physics.fuel": 50.0})
        rt.reset_frame()
        mod.acUpdate(0.1)
        mod.onFormRender(0.1)

        self.assertEqual(mod.lap_fuel_usage, [])
        self.assertEqual(mod.true_avg, 0)
        self.assertEqual(rt.controls[mod.label_fuel_lap1]["text"], "--")
        self.assertEqual(rt.controls[mod.label_fuel_lap1_delta]["text"], "")
        self.assertEqual(rt.controls[mod.label_fuel_lap1]["color"], (1.0, 1.0, 1.0, 1.0))

    def test_csv_playback_end_to_end(self):
        csv_path = os.path.join(REPO_ROOT, "tools", "acmock", "sample_data", "lap.csv")
        rt, mod = _load_fuel_tracker(csv_path=csv_path)
        mod.OPTIONS_FILE = os.path.join(self._tmpdir.name, "options.dat")
        mod.acMain("1.0")
        scene = None
        for t in range(0, 181, 1):
            scene = run.drive_once(rt, mod, 1.0, float(t))
        self.assertGreater(mod.true_avg, 0.0)
        self.assertGreater(mod.estimated_laps, 0.0)
        for line in scene["console"]:
            self.assertNotIn("raised:", line)


if __name__ == "__main__":
    unittest.main()
