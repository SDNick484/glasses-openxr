# SPDX-License-Identifier: GPL-2.0-or-later
"""Display backends: how the runtime gets at the glasses' output, and the way back."""

import os
import subprocess
from typing import Protocol

from .outputs import Output, output_index


class BackendError(Exception):
    """A backend could not set up or restore the display."""


class Backend(Protocol):
    name: str

    def setup(self, out: Output, xrandr_text: str) -> dict[str, str]:
        """Prepare the display; return extra environment for the runtime."""

    def restore(self) -> None:
        """Undo setup. Safe to call more than once."""


class NoBackend:
    name = "none"

    def setup(self, out, xrandr_text):
        return {}

    def restore(self):
        pass


class XorgWindow(NoBackend):
    name = "xorg-window"

    def setup(self, out, xrandr_text):
        index = output_index(xrandr_text, out.name)
        if index is None:
            raise BackendError(f"output {out.name} is not listed by xrandr")
        return {
            "XRT_COMPOSITOR_FORCE_XCB": "1",
            "XRT_COMPOSITOR_XCB_FULLSCREEN": "1",
            "XRT_COMPOSITOR_XCB_DISPLAY": str(index),
        }


class XorgDirect:
    name = "xorg-direct"

    def __init__(self, run, output=None):
        self._run = run
        self._output = output  # set while there is something to restore

    def _xrandr(self, *args) -> str | None:
        """Run xrandr. None if it worked, else what went wrong."""
        argv = ["xrandr", *args]
        try:
            # Its own session: a Ctrl-C in the terminal must not kill a restore.
            result = self._run(argv, capture_output=True, text=True, timeout=10,
                               start_new_session=True)
        except (OSError, subprocess.SubprocessError) as e:
            return f"{' '.join(argv)}: {e}"
        if result.returncode != 0:
            return f"{' '.join(argv)} exited with code {result.returncode}: {result.stderr.strip()}"
        return None

    def setup(self, out, xrandr_text):
        # Recorded first: a command that fails or times out may still have taken effect.
        self._output = out.name
        why = self._xrandr("--output", out.name, "--set", "non-desktop", "1")
        if why:
            raise BackendError(why)
        return {}

    def restore(self):
        if self._output is None:
            return
        # Both commands run even if the first fails.
        problems = [
            self._xrandr("--output", self._output, "--set", "non-desktop", "0"),
            self._xrandr("--output", self._output, "--auto"),
        ]
        if any(problems):
            raise BackendError("; ".join(p for p in problems if p))
        self._output = None


def make_backend(name: str, run=subprocess.run, *, output: str | None = None) -> Backend:
    """`output` lets restore work when setup ran in an earlier process."""
    if name == "xorg-direct":
        return XorgDirect(run, output)
    if name == "xorg-window":
        return XorgWindow()
    if name == "none":
        return NoBackend()
    raise BackendError(f"unknown display backend: {name}")


def detect_backend(env=os.environ) -> str:
    # xorg-direct is unverified on the glasses, so it is only used when asked for.
    return "xorg-window"
