# SPDX-License-Identifier: GPL-2.0-or-later
import os
import tempfile
import unittest
from unittest import mock

from glasses_openxr.outputs import Output
from glasses_openxr.xrdriver import ensure_sbs, parse_state, request, sbs_problem

SBS = Output("DP-1", 3840, 1080, 1920, 0)
FLAT = Output("DP-1", 1920, 1080, 1920, 0)
START = 1_000_000


class EnsureSbsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        patcher = mock.patch.dict(os.environ, {"GLASSES_OPENXR_XRDRIVER_DIR": self.dir})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.clock = float(START)
        self.sbs_at = None  # fake time from which the 3840x1080 mode is listed
        self.prompts = []

    def path(self, name):
        return os.path.join(self.dir, name)

    def write_state(self, age=0, supported="true", enabled="false"):
        with open(self.path("xr_driver_state"), "w") as f:
            f.write(f"heartbeat={START - age}\nsbs_mode_supported={supported}\nsbs_mode_enabled={enabled}\n")

    def control(self):
        try:
            with open(self.path("xr_driver_control")) as f:
                return f.read()
        except FileNotFoundError:
            return None

    def list_outputs(self):
        ready = self.sbs_at is not None and self.clock >= self.sbs_at
        return [SBS if ready else FLAT], ""

    def sleep(self, seconds):
        self.clock += seconds

    def ensure(self, mode, *, prompt=None, sleep=None, name=None):
        return ensure_sbs(mode, name, list_outputs=self.list_outputs, prompt=prompt or self.prompts.append,
                          sleep=sleep or self.sleep, now=lambda: self.clock)

    def test_already_sbs_does_nothing(self):
        self.write_state()
        self.sbs_at = START
        self.assertEqual(self.ensure("auto"), (SBS, False, None))
        self.assertIsNone(self.control())
        self.assertEqual(self.prompts, [])

    def test_auto_requests_and_finds(self):
        self.write_state()

        def sleep(seconds):
            self.sleep(seconds)
            if self.control() == "sbs_mode=enable\n":
                self.sbs_at = self.clock

        self.assertEqual(self.ensure("auto", sleep=sleep), (SBS, True, None))
        self.assertEqual(self.control(), "sbs_mode=enable\n")
        self.assertEqual(self.prompts, [])

    def test_auto_falls_back_to_button_when_driver_absent(self):
        def prompt(message):
            self.prompts.append(message)
            self.sbs_at = self.clock + 1.0

        self.assertEqual(self.ensure("auto", prompt=prompt), (SBS, False, None))
        self.assertEqual(len(self.prompts), 1)
        self.assertIn("button", self.prompts[0])
        self.assertIsNone(self.control())

    def test_auto_falls_back_to_button_when_request_times_out(self):
        self.write_state()
        prompted_at = []

        def prompt(message):
            prompted_at.append(self.clock)
            self.sbs_at = self.clock + 1.0

        self.assertEqual(self.ensure("auto", prompt=prompt), (SBS, False, None))
        self.assertEqual(self.control(), "sbs_mode=enable\n")
        self.assertEqual(len(prompted_at), 1)
        self.assertAlmostEqual(prompted_at[0] - START, 8.0, delta=0.3)

    def test_no_sbs_output_reports_and_does_not_request_when_button_mode(self):
        self.write_state()
        out, switched, reason = self.ensure("button")
        self.assertEqual((out, switched), (None, False))
        self.assertIn("button", reason)
        self.assertIsNone(self.control())
        self.assertEqual(len(self.prompts), 1)
        self.assertAlmostEqual(self.clock - START, 60.0, delta=0.3)

    def test_skip_never_prompts(self):
        self.write_state()
        out, switched, reason = self.ensure("skip")
        self.assertEqual((out, switched), (None, False))
        self.assertIn("button", reason)
        self.assertEqual(self.prompts, [])
        self.assertIsNone(self.control())
        self.assertEqual(self.clock, START)

    def test_stale_heartbeat_is_not_running(self):
        self.write_state(age=6)
        with open(self.path("xr_driver_state")) as f:
            state = parse_state(f.read())
        self.assertIn("not running", sbs_problem(state, START))

    def test_request_refuses_symlink(self):
        target = self.path("target")
        with open(target, "w") as f:
            f.write("keep me\n")
        os.symlink(target, self.path("xr_driver_control"))
        with self.assertRaises(OSError):
            request("sbs_mode=enable\n")
        with open(target) as f:
            self.assertEqual(f.read(), "keep me\n")


if __name__ == "__main__":
    unittest.main()
