# SPDX-License-Identifier: GPL-2.0-or-later
import unittest

from fake_xrandr import AUTO, AUTO_POS, OFF, ON, FakeXrandr
from glasses_openxr.display import BackendError, detect_backend, make_backend
from glasses_openxr.outputs import Output
from test_outputs import XR

OUT = Output("DisplayPort-0", 3840, 1080, 1920, 0)
QUERY = ["xrandr", "--query"]


class DisplayTest(unittest.TestCase):
    def setUp(self):
        self.xrandr = FakeXrandr()
        self.naps = []
        self.on_nap = lambda: None

    def sleep(self, seconds):
        self.naps.append(seconds)
        self.on_nap()

    def left_by_another_process(self, position=(1920, 0)):
        self.xrandr.non_desktop = True
        return make_backend("xorg-direct", self.xrandr, output="DisplayPort-0", position=position,
                            sleep=self.sleep)

    def test_direct_sets_and_restores_non_desktop(self):
        backend = make_backend("xorg-direct", self.xrandr, sleep=self.sleep)
        self.assertEqual(backend.setup(OUT, XR), {"XRT_COMPOSITOR_FORCE_RANDR": "1"})
        # As the X server does. The output must be restored although it looks unplugged.
        self.assertIn("DisplayPort-0 disconnected", self.xrandr.listing())
        backend.restore()
        backend.restore()
        self.assertEqual(self.xrandr.calls, [ON, OFF, AUTO_POS])
        self.assertEqual(self.naps, [])

    def test_direct_restores_in_another_process(self):
        self.left_by_another_process().restore()
        self.assertEqual(self.xrandr.calls, [OFF, AUTO_POS])

    def test_direct_restores_from_an_output_name_alone(self):
        self.left_by_another_process(position=None).restore()
        self.assertEqual(self.xrandr.calls, [OFF, AUTO])

    def test_direct_failed_restore_still_runs_auto_and_can_be_retried(self):
        backend = self.left_by_another_process()
        self.xrandr.fail = [OFF]
        with self.assertRaises(BackendError):
            backend.restore()
        self.assertEqual(self.xrandr.calls, [OFF, AUTO_POS])
        self.xrandr.fail = []
        backend.restore()
        self.assertEqual(self.xrandr.calls, [OFF, AUTO_POS, OFF, AUTO_POS])

    def test_direct_failed_setup_is_still_restored(self):
        self.xrandr.fail = [ON]
        backend = make_backend("xorg-direct", self.xrandr, sleep=self.sleep)
        with self.assertRaises(BackendError):
            backend.setup(OUT, XR)
        backend.restore()
        self.assertEqual(self.xrandr.calls, [ON, OFF, AUTO_POS])

    def test_direct_restore_repeats_auto_until_the_output_has_a_mode(self):
        self.xrandr.autos_needed = 3
        self.left_by_another_process().restore()
        self.assertEqual(self.xrandr.calls, [OFF, AUTO_POS, AUTO_POS, AUTO_POS])
        self.assertEqual(self.naps, [1.0, 1.0])

    def test_direct_restore_fails_when_the_output_never_gets_a_mode(self):
        self.xrandr.autos_needed = 99
        backend = self.left_by_another_process()
        with self.assertRaisesRegex(BackendError, "DisplayPort-0 still has no mode"):
            backend.restore()
        self.assertEqual(self.xrandr.calls, [OFF] + [AUTO_POS] * 6)
        self.assertEqual(self.naps, [1.0] * 5)
        self.xrandr.autos_needed = 0
        backend.restore()  # still has something to restore

    def test_direct_restore_waits_for_the_end_of_the_lease(self):
        self.xrandr.leased = True
        self.on_nap = lambda: setattr(self.xrandr, "leased", len(self.naps) < 2)
        self.left_by_another_process().restore()
        self.assertEqual(self.xrandr.calls, [OFF, AUTO_POS, AUTO_POS, AUTO_POS])

    def test_direct_restore_has_nothing_to_do_for_a_missing_output(self):
        self.xrandr.text = XR.replace("DisplayPort-0", "DisplayPort-7")
        self.left_by_another_process().restore()
        self.assertEqual(self.xrandr.calls, [])

    def test_direct_restore_accepts_an_output_that_stays_disconnected(self):
        self.xrandr.text = XR.replace("DisplayPort-0 connected 3840x1080+1920+0", "DisplayPort-0 disconnected")
        backend = self.left_by_another_process()
        backend.restore()
        self.assertFalse(self.xrandr.non_desktop)
        calls = len(self.xrandr.calls)
        backend.restore()
        self.assertEqual(len(self.xrandr.calls), calls)

    def test_direct_restore_is_not_assumed_when_xrandr_cannot_be_asked(self):
        self.xrandr.fail = [QUERY]
        with self.assertRaisesRegex(BackendError, "DisplayPort-0"):
            self.left_by_another_process().restore()
        self.assertEqual(self.xrandr.calls[:2], [OFF, AUTO_POS])

    def test_window_env_uses_raw_index(self):
        backend = make_backend("xorg-window", self.xrandr)
        self.assertEqual(backend.setup(OUT, XR), {
            "XRT_COMPOSITOR_FORCE_XCB": "1",
            "XRT_COMPOSITOR_XCB_FULLSCREEN": "1",
            "XRT_COMPOSITOR_XCB_DISPLAY": "2",
        })
        backend.restore()
        self.assertEqual((self.xrandr.queries, self.xrandr.calls), (0, []))

    def test_none_does_nothing(self):
        backend = make_backend("none", self.xrandr)
        self.assertEqual(backend.setup(OUT, XR), {})
        backend.restore()
        self.assertEqual((self.xrandr.queries, self.xrandr.calls), (0, []))

    def test_detect_is_the_window_backend(self):
        self.assertEqual(detect_backend({}), "xorg-window")


if __name__ == "__main__":
    unittest.main()
