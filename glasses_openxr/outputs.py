# SPDX-License-Identifier: GPL-2.0-or-later
"""Find the glasses' output in the text of `xrandr --query`."""

import re
import subprocess
from typing import NamedTuple

SBS_W, SBS_H = 3840, 1080

# Output lines start in column one; mode lines are indented.
_OUTPUT_LINE_RE = re.compile(r"^(\S+) (connected|disconnected|unknown connection)\b")
_ACTIVE_RE = re.compile(r"^(\S+) connected (?:primary )?(\d+)x(\d+)\+(-?\d+)\+(-?\d+)")


class Output(NamedTuple):
    name: str
    w: int
    h: int
    x: int
    y: int


class AmbiguousOutput(ValueError):
    """More than one output is 3840x1080 and none was named."""


def parse_xrandr(text: str) -> list[Output]:
    """Every connected output that has a mode set."""
    matches = (_ACTIVE_RE.match(line) for line in text.splitlines())
    return [Output(m[1], *map(int, m.group(2, 3, 4, 5))) for m in matches if m]


def output_index(text: str, name: str) -> int | None:
    """Zero-based position of `name` among all output lines, connected or not.

    Monado's X11 window target indexes the raw RandR output array, and xrandr
    prints outputs in that order.
    """
    matches = (_OUTPUT_LINE_RE.match(line) for line in text.splitlines())
    names = [m[1] for m in matches if m]
    return names.index(name) if name in names else None


def output_status(text: str, name: str) -> str | None:
    """"connected", "disconnected", or "unknown connection". None if `name` is not listed."""
    for line in text.splitlines():
        m = _OUTPUT_LINE_RE.match(line)
        if m and m[1] == name:
            return m[2]
    return None


def list_outputs(run=subprocess.run) -> tuple[list[Output], str]:
    """(outputs, raw xrandr text), or ([], "") if xrandr fails."""
    try:
        # Its own session: a Ctrl-C in the terminal must not cut a restore short.
        result = run(["xrandr", "--query"], capture_output=True, text=True, timeout=10,
                     start_new_session=True)
    except (OSError, subprocess.SubprocessError):
        return [], ""
    if result.returncode != 0:
        return [], ""
    return parse_xrandr(result.stdout), result.stdout


def pick_sbs_output(outs: list[Output], name: str | None) -> Output | None:
    """The 3840x1080 output: the one called `name`, or else the only one."""
    sbs = [o for o in outs if (o.w, o.h) == (SBS_W, SBS_H) and (not name or o.name == name)]
    if len(sbs) > 1:
        raise AmbiguousOutput(
            f"more than one {SBS_W}x{SBS_H} output, name one of: {', '.join(o.name for o in sbs)}"
        )
    return sbs[0] if sbs else None
