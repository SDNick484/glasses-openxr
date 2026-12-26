# SPDX-License-Identifier: GPL-2.0-or-later
"""Start and stop monado-service."""

import os
import subprocess
import time

TAIL_LINES = 20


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


def read_tail(path: str) -> str:
    try:
        with open(path, errors="replace") as f:
            return "".join(f.readlines()[-TAIL_LINES:])
    except OSError:
        return ""


def start_service(argv: list[str], env: dict, log_path: str, *, timeout=20.0, poll=0.1,
                  check=lambda: None) -> subprocess.Popen:
    """Start the service and wait for its socket.

    `check` is called while waiting and may raise to give up. The service is
    stopped before any exception leaves here.
    """
    path = socket_path(env)
    stale = _identity(path)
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
            if code is not None:
                raise ServiceFailed(f"{argv[0]} exited with code {code} before creating {path}",
                                    read_tail(log_path))
            found = _identity(path)
            if found and found != stale:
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
