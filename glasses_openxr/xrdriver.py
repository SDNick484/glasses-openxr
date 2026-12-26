# SPDX-License-Identifier: GPL-2.0-or-later
"""Ask for side by side mode through XRLinuxDriver's state and control files.

The driver is a separate daemon. It writes key=value lines to xr_driver_state
and reads requests from xr_driver_control.
"""

import os

from .outputs import SBS_H, SBS_W, Output, pick_sbs_output

FRESH_S = 5
_STATE_KEYS = ("heartbeat", "sbs_mode_supported", "sbs_mode_enabled")


def driver_dir(env=os.environ) -> str:
    return env.get("GLASSES_OPENXR_XRDRIVER_DIR") or "/dev/shm"


def parse_state(text: str) -> dict[str, str]:
    state = {}
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep and key in _STATE_KEYS:
            state[key] = value.strip()
    return state


def sbs_problem(state: dict, now: int) -> str | None:
    """None when the driver can be asked to enable side by side, else why not."""
    try:
        age = abs(now - int(state["heartbeat"]))
    except (KeyError, ValueError):
        return "XRLinuxDriver is not running (no heartbeat in its state file)"
    if age > FRESH_S:
        return f"XRLinuxDriver is not running (its heartbeat is {age} s old)"
    if "sbs_mode_supported" not in state:
        return "XRLinuxDriver reports no glasses connected"
    if state["sbs_mode_supported"] != "true":
        return "XRLinuxDriver reports that these glasses cannot switch to side by side mode"
    if state.get("sbs_mode_enabled") == "true":
        return "XRLinuxDriver reports the glasses already in side by side mode"
    return None


def request(text: str, env=os.environ) -> None:
    """Write `text` to the control file in place, never through a symlink."""
    path = os.path.join(driver_dir(env), "xr_driver_control")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, "w") as f:
        f.write(text)


def _ask_driver(now: int) -> str | None:
    """Request side by side mode. None if the request was sent, else why not."""
    try:
        with open(os.path.join(driver_dir(), "xr_driver_state"), errors="replace") as f:
            state = parse_state(f.read())
    except OSError:
        return "XRLinuxDriver is not running (cannot read its state file)"
    why = sbs_problem(state, now)
    if why:
        return why
    try:
        request("sbs_mode=enable\n")
    except OSError as e:
        return f"cannot write XRLinuxDriver's control file: {e}"
    return None


def ensure_sbs(mode: str, name: str | None, *, list_outputs, prompt, sleep, now,
               request_wait=8.0, button_wait=60.0, poll=0.2) -> tuple[Output | None, bool, str | None]:
    """Get a 3840x1080 output, returning (output, switched_by_us, reason_if_none).

    mode "skip" only looks. "button" looks, then prompts and waits for the person.
    "auto" looks, then asks XRLinuxDriver, then falls back to "button".
    `list_outputs` is called like outputs.list_outputs, `prompt` gets the message
    to show, and `now` returns seconds since the epoch, as time.time does.
    AmbiguousOutput is passed on to the caller.
    """
    def look():
        return pick_sbs_output(list_outputs()[0], name)

    def wait(seconds):
        start = now()
        while now() - start < seconds:
            sleep(poll)
            out = look()
            if out:
                return out
        return None

    out = look()
    if out:
        return out, False, None

    wanted = f"{SBS_W}x{SBS_H} output" + (f" named {name}" if name else "")
    how = "switch the glasses to side by side mode with their button"
    if mode == "skip":
        return None, False, f"no {wanted}; {how}"

    why = None
    if mode == "auto":
        why = _ask_driver(int(now()))
        if why is None:
            out = wait(request_wait)
            if out:
                return out, True, None
            why = f"XRLinuxDriver was asked to switch, but no {wanted} appeared within {request_wait:.0f} s"

    prefix = f"{why}. " if why else ""
    prompt(f"{prefix}Please {how}. Waiting up to {button_wait:.0f} s.")
    out = wait(button_wait)
    if out:
        return out, False, None
    return None, False, f"{prefix}No {wanted} appeared within {button_wait:.0f} s; {how}"
