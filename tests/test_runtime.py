# SPDX-License-Identifier: GPL-2.0-or-later
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from glasses_openxr.runtime import (
    CONNECTED,
    FAILED,
    LogFollower,
    ServiceFailed,
    socket_path,
    start_service,
    stop_service,
)

FAKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_service.py")


class RuntimeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.env = dict(os.environ, XDG_RUNTIME_DIR=tmp.name)
        self.log = os.path.join(tmp.name, "service.log")
        self.procs = []
        real = subprocess.Popen

        def record(*args, **kwargs):
            self.procs.append(real(*args, **kwargs))
            return self.procs[-1]

        patcher = mock.patch("subprocess.Popen", record)
        patcher.start()
        self.addCleanup(patcher.stop)

    def start(self, mode, **kwargs):
        return start_service([sys.executable, FAKE, mode], self.env, self.log, **kwargs)

    def test_socket_path(self):
        self.assertEqual(socket_path({"XDG_RUNTIME_DIR": "/x"}), "/x/monado_comp_ipc")

    def test_service_ok(self):
        proc = self.start("ok")
        self.addCleanup(stop_service, proc)
        self.assertIsNone(proc.poll())
        stop_service(proc)
        self.assertIsNotNone(proc.returncode)

    def test_service_exit_before_socket(self):
        with self.assertRaises(ServiceFailed) as caught:
            self.start("exit")
        self.assertIn("vulkan init failed", caught.exception.log_tail)
        self.assertIn(f"before creating {socket_path(self.env)}", caught.exception.reason)

    def test_service_exit_just_after_its_socket(self):
        with self.assertRaises(ServiceFailed) as caught:
            self.start("die", poll=1.0)
        self.assertTrue(caught.exception.reason.endswith("exited with code 134"), caught.exception.reason)

    def test_service_socket_timeout(self):
        with self.assertRaises(ServiceFailed) as caught:
            self.start("hang", timeout=0.5)
        self.assertIn(socket_path(self.env), caught.exception.reason)
        self.assertIsNotNone(self.procs[0].returncode)

    def test_stale_socket_is_neither_trusted_nor_removed(self):
        with open(socket_path(self.env), "w"):
            pass
        with self.assertRaises(ServiceFailed):
            self.start("hang", timeout=0.3)
        self.assertTrue(os.path.exists(socket_path(self.env)))

    def test_missing_program(self):
        with self.assertRaises(ServiceFailed) as caught:
            start_service([os.path.join(self.env["XDG_RUNTIME_DIR"], "nope")], self.env, self.log)
        self.assertIn("nope", caught.exception.reason)

    def test_check_that_raises_stops_the_service(self):
        def check():
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.start("hang", check=check)
        self.assertIsNotNone(self.procs[0].returncode)

    def test_stop_kills_a_service_that_ignores_sigterm(self):
        code = ("import signal, sys, time\n"
                "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                "print('ready', flush=True)\n"
                "time.sleep(30)\n")
        proc = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
        with proc.stdout:
            proc.stdout.readline()
        stop_service(proc, grace=0.1)
        self.assertEqual(proc.returncode, -9)

    def test_the_last_five_logs_are_kept(self):
        directory = os.path.dirname(self.log)
        for name in ("service.log.6", "service.log.old", "other.log"):
            with open(os.path.join(directory, name), "w") as f:
                f.write("not ours")
        for n in range(7):
            self.add_to_log(b"run %d\n" % n)
            with self.assertRaises(ServiceFailed):
                self.start("exit")
            with open(self.log, "wb") as f:  # only the text above, for the next round
                f.write(b"")
        found = {}
        for name in os.listdir(directory):
            if name.startswith("service.log") or name == "other.log":
                with open(os.path.join(directory, name)) as f:
                    found[name] = f.read()
        self.assertEqual(found, {
            "service.log": "",
            "service.log.1": "run 6\n",
            "service.log.2": "run 5\n",
            "service.log.3": "run 4\n",
            "service.log.4": "run 3\n",
            "service.log.5": "run 2\n",
            "service.log.6": "not ours",
            "service.log.old": "not ours",
            "other.log": "not ours",
        })

    def add_to_log(self, data):
        with open(self.log, "ab") as f:
            f.write(data)

    def test_follower_returns_new_text(self):
        follower = LogFollower(self.log)
        self.assertEqual(follower.read(), "")  # there is no log yet
        self.add_to_log(b"one\n")
        self.assertEqual(follower.read(), "one\n")
        self.assertEqual(follower.read(), "")
        self.add_to_log(b"two \xff\n")
        self.assertEqual(follower.read(), "two \ufffd\n")

    def test_follower_finds_a_marker_split_across_reads(self):
        for line, found in ((b"ERROR [f] Failed to init compositor 0x1\n", lambda text: FAILED in text),
                            (b" INFO [client_connected] Client 12 connected\n", CONNECTED.search)):
            for cut in range(1, len(line)):
                with self.subTest(line=line, cut=cut):
                    follower = LogFollower(self.log)
                    follower.read()
                    self.add_to_log(line[:cut])
                    follower.read()
                    self.add_to_log(line[cut:])
                    self.assertTrue(found(follower.read()))
                    self.assertFalse(found(follower.read()))
                    os.remove(self.log)

    def test_connected_does_not_match_a_disconnect(self):
        self.assertIsNone(CONNECTED.search(" INFO [client_disconnected] Client 1 disconnected"))


if __name__ == "__main__":
    unittest.main()
