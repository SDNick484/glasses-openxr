# SPDX-License-Identifier: GPL-2.0-or-later
"""Stand-in for running xrandr, with the X server's view of the glasses' output.

The server lists an output as disconnected while it is marked non-desktop, and
while it is leased to a program such as Monado (xserver, randr/rroutput.c).
"""

import subprocess

from test_outputs import XR

NAME = "DisplayPort-0"
ON = ["xrandr", "--output", NAME, "--set", "non-desktop", "1"]
OFF = ["xrandr", "--output", NAME, "--set", "non-desktop", "0"]
AUTO = ["xrandr", "--output", NAME, "--auto"]
AUTO_POS = [*AUTO, "--pos", "1920x0"]


class FakeXrandr:
    def __init__(self, text=XR, *, non_desktop=False):
        self.text = text
        self.non_desktop = non_desktop
        self.leased = False
        self.autos_needed = 0  # --auto calls before the output has a mode
        self.calls = []  # every call that is not a query
        self.queries = 0
        self.on_call = None
        self.fail = []  # argument lists that exit nonzero

    def listing(self):
        if self.non_desktop or self.leased:
            return self.text.replace(f"{NAME} connected", f"{NAME} disconnected")
        if self.autos_needed > 0:
            return self.text.replace(f"{NAME} connected 3840x1080+1920+0", f"{NAME} connected")
        return self.text

    def __call__(self, argv, **kwargs):
        argv = list(argv)
        if argv[1] == "--query":
            self.queries += 1
        else:
            self.calls.append(argv)
            if self.on_call:
                self.on_call(argv)
        if argv in self.fail:
            return subprocess.CompletedProcess(argv, 1, stdout="", stderr="boom")
        if argv in (ON, OFF):
            self.non_desktop = argv == ON
        if "--auto" in argv:
            self.autos_needed -= 1
        return subprocess.CompletedProcess(argv, 0, stdout=self.listing(), stderr="")
