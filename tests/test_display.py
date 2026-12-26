# SPDX-License-Identifier: GPL-2.0-or-later
import subprocess
import unittest

from glasses_openxr.display import BackendError, detect_backend, make_backend
from glasses_openxr.outputs import Output
from test_outputs import XR

OUT = Output("DisplayPort-0", 3840, 1080, 1920, 0)
ON = ["xrandr", "--output", "DisplayPort-0", "--set", "non-desktop", "1"]
OFF = ["xrandr", "--output", "DisplayPort-0", "--set", "non-desktop", "0"]
AUTO = ["xrandr", "--output", "DisplayPort-0", "--auto"]


class FakeRun:
    def __init__(self, fail=()):
        self.calls = []
        self.fail = list(fail)  # argument lists that exit nonzero

    def __call__(self, argv, **kwargs):
        self.calls.append(list(argv))
        code = 1 if list(argv) in self.fail else 0
        return subprocess.CompletedProcess(argv, code, stdout=XR, stderr="boom" if code else "")


class DisplayTest(unittest.TestCase):
    def test_direct_sets_and_restores_non_desktop(self):
        run = FakeRun()
        backend = make_backend("xorg-direct", run)
        self.assertEqual(backend.setup(OUT, XR), {})
        backend.restore()
        backend.restore()
        self.assertEqual(run.calls, [ON, OFF, AUTO])

    def test_direct_restores_from_an_output_name_alone(self):
        run = FakeRun()
        make_backend("xorg-direct", run, output="DisplayPort-0").restore()
        self.assertEqual(run.calls, [OFF, AUTO])

    def test_direct_failed_restore_still_runs_auto_and_can_be_retried(self):
        run = FakeRun(fail=[OFF])
        backend = make_backend("xorg-direct", run, output="DisplayPort-0")
        with self.assertRaises(BackendError):
            backend.restore()
        self.assertEqual(run.calls, [OFF, AUTO])
        run.fail = []
        backend.restore()
        self.assertEqual(run.calls, [OFF, AUTO, OFF, AUTO])

    def test_direct_failed_setup_is_still_restored(self):
        run = FakeRun(fail=[ON])
        backend = make_backend("xorg-direct", run)
        with self.assertRaises(BackendError):
            backend.setup(OUT, XR)
        backend.restore()
        self.assertEqual(run.calls, [ON, OFF, AUTO])

    def test_window_env_uses_raw_index(self):
        run = FakeRun()
        backend = make_backend("xorg-window", run)
        self.assertEqual(backend.setup(OUT, XR), {
            "XRT_COMPOSITOR_FORCE_XCB": "1",
            "XRT_COMPOSITOR_XCB_FULLSCREEN": "1",
            "XRT_COMPOSITOR_XCB_DISPLAY": "2",
        })
        backend.restore()
        self.assertEqual(run.calls, [])

    def test_none_does_nothing(self):
        run = FakeRun()
        backend = make_backend("none", run)
        self.assertEqual(backend.setup(OUT, XR), {})
        backend.restore()
        self.assertEqual(run.calls, [])

    def test_detect_is_the_window_backend(self):
        self.assertEqual(detect_backend({}), "xorg-window")


if __name__ == "__main__":
    unittest.main()
