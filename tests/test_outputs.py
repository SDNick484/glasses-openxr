# SPDX-License-Identifier: GPL-2.0-or-later
import subprocess
import unittest

from glasses_openxr.outputs import (
    AmbiguousOutput,
    Output,
    list_outputs,
    output_index,
    output_status,
    parse_xrandr,
    pick_sbs_output,
)

XR = """Screen 0: minimum 320 x 200, current 5760 x 1080, maximum 16384 x 16384
eDP connected primary 1920x1080+0+0 (normal left inverted right x axis y axis) 309mm x 174mm
HDMI-A-0 disconnected (normal left inverted right x axis y axis)
DisplayPort-0 connected 3840x1080+1920+0 (normal left inverted right x axis y axis) 120mm x 70mm
DisplayPort-1 connected (normal left inverted right x axis y axis)
"""


class OutputsTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_xrandr(XR), [Output("eDP", 1920, 1080, 0, 0), Output("DisplayPort-0", 3840, 1080, 1920, 0)])

    def test_index_counts_disconnected(self):
        self.assertEqual(output_index(XR, "DisplayPort-0"), 2)
        self.assertIsNone(output_index(XR, "DP-9"))

    def test_status(self):
        self.assertEqual(output_status(XR, "DisplayPort-0"), "connected")
        self.assertEqual(output_status(XR, "HDMI-A-0"), "disconnected")
        self.assertIsNone(output_status(XR, "DP-9"))

    def test_pick(self):
        outs = parse_xrandr(XR)
        self.assertEqual(pick_sbs_output(outs, None).name, "DisplayPort-0")
        self.assertIsNone(pick_sbs_output(outs, "eDP"))
        self.assertIsNone(pick_sbs_output([outs[0]], None))

    def test_two_sbs_outputs_need_a_name(self):
        two = [Output("A", 3840, 1080, 0, 0), Output("B", 3840, 1080, 3840, 0)]
        with self.assertRaises(AmbiguousOutput):
            pick_sbs_output(two, None)
        self.assertEqual(pick_sbs_output(two, "B").name, "B")

    def test_list_outputs_returns_outputs_and_raw_text(self):
        def run(argv, **kwargs):
            self.assertEqual(argv, ["xrandr", "--query"])
            return subprocess.CompletedProcess(argv, 0, stdout=XR, stderr="")

        self.assertEqual(list_outputs(run), (parse_xrandr(XR), XR))

    def test_list_outputs_is_empty_when_xrandr_fails(self):
        def exits_nonzero(argv, **kwargs):
            return subprocess.CompletedProcess(argv, 1, stdout=XR, stderr="")

        def missing(argv, **kwargs):
            raise FileNotFoundError("xrandr")

        def hangs(argv, **kwargs):
            raise subprocess.TimeoutExpired(argv, 10)

        for run in (exits_nonzero, missing, hangs):
            with self.subTest(run=run.__name__):
                self.assertEqual(list_outputs(run), ([], ""))


if __name__ == "__main__":
    unittest.main()
