# SPDX-License-Identifier: GPL-2.0-or-later
"""Display backends: how the runtime gets at the glasses' output, and the way back."""

import os
import subprocess
import time
from typing import Protocol

from .outputs import Output, list_outputs, output_index, output_status

RETRIES = 5  # how often to ask again for a mode for the output
RETRY_S = 1.0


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

    def __init__(self, run, output=None, position=None, sleep=time.sleep):
        self._run = run
        self._output = output  # set while there is something to restore
        self._position = position  # (x, y) on the desktop, or None if unknown
        self._sleep = sleep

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
        self._output, self._position = out.name, (out.x, out.y)
        why = self._xrandr("--output", out.name, "--set", "non-desktop", "1")
        if why:
            raise BackendError(why)
        # Without this, Monado tries its other targets too, and may open a window instead.
        return {"XRT_COMPOSITOR_FORCE_RANDR": "1"}

    def restore(self):
        if self._output is None:
            return
        # Only an output that is not listed at all has nothing to restore. The X
        # server lists one that is marked non-desktop, or that is leased to Monado,
        # as "disconnected", so that word means nothing until the mark is off.
        if self._state() != "missing":
            problem = self._xrandr("--output", self._output, "--set", "non-desktop", "0")
            # Asked for even if that failed.
            mode_problem = self._turn_on(retries=0 if problem else RETRIES)
            if problem or mode_problem:
                raise BackendError("; ".join(p for p in (problem, mode_problem) if p))
        self._output = None

    def _state(self) -> str:
        """"on" (it has a mode), "missing" (not listed), "unknown", or what xrandr calls it."""
        outs, text = list_outputs(self._run)
        if not text:
            return "unknown"
        if any(o.name == self._output for o in outs):
            return "on"
        return output_status(text, self._output) or "missing"

    def _turn_on(self, retries) -> str | None:
        """Put the output back on the desktop, and look whether it is. None if so, else why not.

        xrandr exits with 0 even if --auto left the output off, and the server
        may not have taken the output back from Monado yet, so this tries again.
        """
        args = ["--output", self._output, "--auto"]
        if self._position:
            args += ["--pos", "{}x{}".format(*self._position)]
        for attempt in range(retries + 1):
            if attempt:
                self._sleep(RETRY_S)
            problem = self._xrandr(*args)
            state = self._state()
            if state == "missing" or (state == "on" and not problem):
                return None
        if state == "disconnected":
            return None  # by now it is unplugged, and there is nothing to put back
        if state == "unknown":
            return problem or f"cannot tell whether output {self._output} is back: xrandr --query failed"
        return problem or f"output {self._output} still has no mode"


def make_backend(name: str, run=subprocess.run, *, output: str | None = None,
                 position: tuple[int, int] | None = None, sleep=time.sleep) -> Backend:
    """`output` and `position` let restore work when setup ran in an earlier process."""
    if name == "xorg-direct":
        return XorgDirect(run, output, position, sleep)
    if name == "xorg-window":
        return XorgWindow()
    if name == "none":
        return NoBackend()
    raise BackendError(f"unknown display backend: {name}")


def detect_backend(env=os.environ) -> str:
    # xorg-direct is unverified on the glasses, so it is only used when asked for.
    return "xorg-window"
