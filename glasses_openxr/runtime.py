# SPDX-License-Identifier: GPL-2.0-or-later
"""Start, watch, and stop monado-service."""

import os
import re
import subprocess
import time

TAIL_LINES = 20
OLD_LOGS = 5

# What Monado logs. It creates its socket before its compositor, and it can stay
# up without one, so neither the socket nor a live process means that it works.
FAILED = "Failed to init compositor"
CONNECTED = re.compile(r"Client \d+ connected")


class ServiceFailed(Exception):
    def __init__(self, reason: str, log_tail: str):
        super().__init__(reason)
        self.reason = reason
        self.log_tail = log_tail


def socket_path(env=os.environ) -> str:
    return os.path.join(env["XDG_RUNTIME_DIR"], "monado_comp_ipc")


def _identity(path: str) -> tuple[int, int] | None:
    """Tells a newly created socket from a stale one left at the same path."""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return None
    return st.st_ino, st.st_ctime_ns


def _keep_old_logs(path: str) -> None:
    """Move the last run's log to `path`.1, that one to .2, and so on. The oldest is dropped."""
    names = [path] + [f"{path}.{n}" for n in range(1, OLD_LOGS + 1)]
    for older, newer in zip(names[:0:-1], names[-2::-1]):
        try:
            os.replace(newer, older)
        except FileNotFoundError:
            pass


def read_tail(path: str) -> str:
    try:
        with open(path, errors="replace") as f:
            return "".join(f.readlines()[-TAIL_LINES:])
    except OSError:
        return ""


def shell_code(returncode: int) -> int:
    """A process killed by a signal, reported as the shell would."""
    return returncode if returncode >= 0 else 128 - returncode


class LogFollower:
    """Returns what was added to a log since the last read.

    An unfinished last line is returned again, in front of its rest, so a marker
    that was only half written at one read is whole at the next.
    """

    def __init__(self, path: str):
        self._path = path
        self._offset = 0
        self._unfinished = b""

    def read(self) -> str:
        try:
            with open(self._path, "rb") as f:
                f.seek(self._offset)
                new = f.read()
        except OSError:
            return ""
        if not new:
            return ""
        self._offset += len(new)
        text = self._unfinished + new
        self._unfinished = text[text.rfind(b"\n") + 1:]
        return text.decode(errors="replace")


class ServiceWatch:
    """Is a service that has created its socket working, and has a client connected?"""

    def __init__(self, service: subprocess.Popen, log_path: str):
        self._service = service
        self._log_path = log_path
        self._log = LogFollower(log_path)
        self.connected = False

    def check(self) -> None:
        """Raise ServiceFailed if the service has exited or its compositor failed."""
        # Asked before the log is read, so that a dead service's last words are in it.
        code = self._service.poll()
        text = self._log.read()
        if CONNECTED.search(text):
            self.connected = True
        name = self._service.args[0]
        if code is not None:
            raise ServiceFailed(f"{name} exited with code {shell_code(code)}", read_tail(self._log_path))
        if FAILED in text:
            raise ServiceFailed(f'{name} logged "{FAILED}"', read_tail(self._log_path))


def start_service(argv: list[str], env: dict, log_path: str, *, timeout=20.0, poll=0.1,
                  check=lambda: None) -> subprocess.Popen:
    """Start the service and wait for its socket. ServiceWatch tells whether it works.

    `check` is called while waiting and may raise to give up. The service is
    stopped before any exception leaves here.
    """
    path = socket_path(env)
    stale = _identity(path)
    _keep_old_logs(log_path)
    with open(log_path, "wb") as log:
        try:
            # monado-service quits when its stdin is readable and fails to start
            # if stdin is /dev/null, so it gets a pipe that stays open. The pipe
            # also closes if the launcher is killed, which stops the service.
            # Its own session keeps a Ctrl-C in the terminal from reaching it
            # before the game has stopped.
            proc = subprocess.Popen(argv, env=env, stdin=subprocess.PIPE, stdout=log,
                                    stderr=subprocess.STDOUT, start_new_session=True)
        except OSError as e:
            raise ServiceFailed(f"cannot start {argv[0]}: {e}", "") from e

    try:
        deadline = time.monotonic() + timeout
        while True:
            check()
            code = proc.poll()
            found = _identity(path)
            created = found and found != stale
            if code is not None:
                where = "" if created else f" before creating {path}"
                raise ServiceFailed(f"{argv[0]} exited with code {shell_code(code)}{where}", read_tail(log_path))
            if created:
                return proc
            if time.monotonic() >= deadline:
                raise ServiceFailed(f"{argv[0]} did not create {path} within {timeout:g} s",
                                    read_tail(log_path))
            time.sleep(poll)
    except BaseException:
        stop_service(proc)
        raise


def stop_service(proc: subprocess.Popen, *, grace=5.0) -> None:
    """SIGTERM, then SIGKILL after `grace` seconds. Also reaps the process."""
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(grace)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    if proc.stdin:
        proc.stdin.close()
