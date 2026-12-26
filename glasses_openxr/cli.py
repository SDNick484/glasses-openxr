# SPDX-License-Identifier: GPL-2.0-or-later
"""The glasses-openxr command line: `run` a game on the glasses, or `restore` the display."""

import argparse
import json
import os
import signal
import subprocess
import sys
import time

from . import outputs, xrdriver
from .display import BackendError, detect_backend, make_backend
from .runtime import ServiceFailed, ServiceWatch, read_tail, shell_code, start_service, stop_service

EXIT_USAGE = 2  # usage or environment problem
EXIT_RUNTIME = 3  # the OpenXR runtime failed to start, or failed during the game
DEVICES = ["viture-pro-xr", "xreal-air-2-pro"]  # Monado's sbs_glasses presets
RUNTIME_JSON = "/usr/share/openxr/1/openxr_monado.json"
SETTLE_S = 1.0  # how long to watch the runtime, once it has a socket, before starting the game
POLL_S = 0.1


class _Interrupted(BaseException):
    pass


class _Signals:
    """Note the first signal, and act on it only where the code asks.

    Nothing is raised from the handler, so a signal can neither lose track of a
    child process that is being started nor cut the cleanup short.
    """

    def __init__(self):
        self.signum = None
        self._old = {}

    def __enter__(self):
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            # Leave SIGHUP alone under nohup.
            if signum == signal.SIGHUP and signal.getsignal(signum) == signal.SIG_IGN:
                continue
            self._old[signum] = signal.signal(signum, self._note)
        return self

    def __exit__(self, *exc):
        for signum, handler in self._old.items():
            signal.signal(signum, handler)

    def _note(self, signum, frame):
        if self.signum is None:
            self.signum = signum

    def check(self):
        if self.signum is not None:
            raise _Interrupted


def _say(message: str) -> None:
    # The terminal may be gone (SIGHUP), and that must not stop the cleanup.
    try:
        print(f"glasses-openxr: {message}", file=sys.stderr, flush=True)
    except OSError:
        pass


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="glasses-openxr")
    commands = parser.add_subparsers(dest="subcommand", required=True)
    run = commands.add_parser("run", help="run a game on the glasses",
                              usage="%(prog)s [options] -- <game command...>")
    run.add_argument("--display", default="auto", choices=["auto", "xorg-direct", "xorg-window", "none"])
    run.add_argument("--sbs", default="auto", choices=["auto", "button", "skip"])
    run.add_argument("--output", metavar="NAME")
    run.add_argument("--device", default=DEVICES[0], choices=DEVICES)
    run.add_argument("--fov-diag", type=float, metavar="DEG")
    run.add_argument("--monado-service", default="monado-service", metavar="PATH")
    run.add_argument("--runtime-json", default=RUNTIME_JSON, metavar="PATH")
    commands.add_parser("restore", help="restore the display after a launcher that was killed")
    return parser


def _state_dir() -> str:
    return os.path.join(os.environ["XDG_RUNTIME_DIR"], "glasses-openxr")


def _state_path() -> str:
    return os.path.join(_state_dir(), "state.json")


def _write_state(backend: str, out: outputs.Output) -> None:
    os.makedirs(_state_dir(), mode=0o700, exist_ok=True)
    with open(_state_path() + ".tmp", "w") as f:
        json.dump({"backend": backend, "output": out.name, "x": out.x, "y": out.y, "pid": os.getpid()}, f)
    os.replace(_state_path() + ".tmp", _state_path())


def _attempt(what: str, step) -> bool:
    """One cleanup step. A failure is reported and does not stop the others."""
    try:
        step()
        return True
    except Exception as e:
        _say(f"could not {what}: {e}")
        return False


def _session(args, command, signals, *, run, list_outputs, prompt, sleep, now) -> int:
    backend = service = game = None
    switched = False
    xrandr_text = ""

    def look():
        nonlocal xrandr_text
        found, xrandr_text = list_outputs()
        return found, xrandr_text

    def nap(seconds):
        sleep(seconds)
        signals.check()

    code = _recover(run, sleep)
    if code:
        return code
    signals.check()

    try:
        out, switched, reason = xrdriver.ensure_sbs(
            args.sbs, args.output, list_outputs=look, prompt=prompt, sleep=nap, now=now)
        signals.check()
        if out is None:
            _say(reason)
            return EXIT_USAGE

        name = detect_backend() if args.display == "auto" else args.display
        backend = make_backend(name, run, sleep=sleep)
        # Written before setup, so there is no moment at which a killed launcher
        # leaves a changed display with no record of it.
        _write_state(backend.name, out)
        extra = backend.setup(out, xrandr_text)
        signals.check()

        env = dict(os.environ, SBS_GLASSES_ENABLE="1", SBS_GLASSES_DEVICE=args.device,
                   XRT_COMPOSITOR_SCALE_PERCENTAGE="100", **extra)
        if args.fov_diag is not None:
            env["SBS_GLASSES_FOV_DIAG_DEG"] = f"{args.fov_diag:g}"
        log_path = os.path.join(_state_dir(), "monado-service.log")
        service = start_service([args.monado_service], env, log_path, check=signals.check)
        _say(f"monado-service log: {log_path}")
        signals.check()

        # The socket comes before the compositor, so a runtime that cannot start
        # fails just after it. Without this wait, the game would start anyway.
        watch = ServiceWatch(service, log_path)
        for _ in range(round(SETTLE_S / POLL_S)):
            watch.check()
            nap(POLL_S)
        watch.check()

        game = subprocess.Popen(command, env=dict(os.environ, XR_RUNTIME_JSON=args.runtime_json))
        announced = finished = False
        while not finished:
            # Asked before the runtime is checked, so that a runtime failure that
            # ended the game is reported as one.
            finished = game.poll() is not None
            signals.check()
            watch.check()
            if watch.connected and not announced:
                _say("the game connected to the OpenXR runtime")
                announced = True
            if not finished:
                try:
                    game.wait(POLL_S)
                except subprocess.TimeoutExpired:
                    pass
        if game.returncode:
            _say(f"the game failed; last lines of {log_path}:\n{read_tail(log_path).rstrip()}")
        if not watch.connected:
            _say("warning: the game never connected to the OpenXR runtime, so it did not run in VR")
        return shell_code(game.returncode)
    except ServiceFailed as e:
        when = "failed while the game was running" if game else "failed to start"
        _say(f"the OpenXR runtime {when}: {e.reason}")
        if e.log_tail:
            _say(f"end of {log_path}:\n{e.log_tail.rstrip()}")
        return EXIT_RUNTIME
    except (outputs.AmbiguousOutput, BackendError, OSError) as e:
        _say(str(e))
        return EXIT_USAGE
    finally:
        if game:
            _attempt("stop the game", lambda: stop_service(game))
        if service:
            _attempt("stop monado-service", lambda: stop_service(service))
        restored = backend is None or _attempt("restore the display", backend.restore)
        if switched:
            _attempt("switch the glasses back", lambda: xrdriver.request("sbs_mode=disable\n"))
        if not restored:
            _say("to try again, run: glasses-openxr restore")
        elif backend:
            _attempt("remove the state file", lambda: _remove_if_present(_state_path()))


def _remove_if_present(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def _alive(pid) -> bool:
    # Zero and negative numbers name process groups, not a launcher.
    if type(pid) is not int or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except (OSError, OverflowError):
        return False
    return True


def _recover(run, sleep) -> int:
    """Before a new run: deal with the state file an earlier one left behind.

    0 to carry on, else the exit code to stop with.
    """
    path = _state_path()
    try:
        with open(path, errors="replace") as f:
            state = json.load(f)
    except FileNotFoundError:
        return 0
    except (OSError, ValueError):
        state = None  # _restore reports it
    pid = state.get("pid") if isinstance(state, dict) else None
    if _alive(pid):
        _say(f"another run (process {pid}) is using the display. "
             "If it is not running, run: glasses-openxr restore")
        return EXIT_USAGE
    _say("restoring the display left by an earlier run")
    code = _restore(run, sleep)
    if code:
        _say(f"not starting. Fix the display, then run glasses-openxr restore, or delete {path}")
    return code


def _restore(run, sleep) -> int:
    path = _state_path()
    try:
        with open(path) as f:
            state = json.load(f)
        # The position is a nicety: without a usable one, the output is only turned on.
        position = (state.get("x"), state.get("y"))
        if not all(type(n) is int for n in position):
            position = None
        backend = make_backend(state["backend"], run, output=state["output"], position=position, sleep=sleep)
        backend.restore()
        os.remove(path)
    except FileNotFoundError:
        print("nothing to restore")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, BackendError) as e:
        _say(f"cannot restore from {path}: {e}")
        return EXIT_USAGE
    return 0


def _main(argv=None, *, run=subprocess.run, list_outputs=None, prompt=_say, sleep=time.sleep,
          now=time.time) -> int:
    """main(), with the outside world replaceable for tests."""
    argv = list(sys.argv[1:] if argv is None else argv)
    # Everything after the first "--" is the game's, options included.
    split = argv.index("--") if "--" in argv else len(argv)
    argv, command = argv[:split], argv[split + 1:]
    try:
        args = _parser().parse_args(argv)
    except SystemExit as e:
        return e.code
    if not os.environ.get("XDG_RUNTIME_DIR"):
        _say("XDG_RUNTIME_DIR is not set")
        return EXIT_USAGE
    if args.subcommand == "restore":
        return _restore(run, sleep)
    if not command:
        _say("missing game command: glasses-openxr run [options] -- <game command...>")
        return EXIT_USAGE
    if not os.path.isfile(args.runtime_json):
        # A game that cannot find its runtime carries on flat, and says nothing.
        _say(f"no OpenXR runtime manifest at {args.runtime_json}. "
             "Install Monado, or name its manifest with --runtime-json")
        return EXIT_USAGE

    with _Signals() as signals:
        try:
            code = _session(args, command, signals, run=run,
                            list_outputs=list_outputs or (lambda: outputs.list_outputs(run)),
                            prompt=prompt, sleep=sleep, now=now)
        except _Interrupted:
            code = EXIT_USAGE  # replaced below
    return code if signals.signum is None else 128 + signals.signum


def main(argv=None) -> int:
    return _main(argv)
