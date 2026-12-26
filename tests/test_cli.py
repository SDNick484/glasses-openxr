# SPDX-License-Identifier: GPL-2.0-or-later
import contextlib
import io
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from glasses_openxr import cli
from fake_xrandr import AUTO, AUTO_POS, OFF, ON, FakeXrandr
from test_outputs import XR

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "glasses-openxr")
FAKE = os.path.join(HERE, "fake_service.py")

FLAT_XR = XR.replace("3840x1080+1920+0", "1920x1080+1920+0")
TWO_XR = XR.replace("DisplayPort-1 connected (", "DisplayPort-1 connected 3840x1080+5760+0 (")
QUIT = [sys.executable, "-c", "pass"]


def exits(code):
    return [sys.executable, "-c", f"raise SystemExit({code})"]


# The real script, without the second of watching the runtime before the game.
QUICK_SCRIPT = [sys.executable, "-c", f"""
import runpy, sys
sys.path.insert(0, {os.path.dirname(HERE)!r})
from glasses_openxr import cli
cli.SETTLE_S = 0
sys.argv[0] = {SCRIPT!r}
runpy.run_path({SCRIPT!r}, run_name="__main__")
"""]


def write_executable(path, text):
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, 0o755)


class CliTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        os.mkdir(self.path("driver"))
        patcher = mock.patch.dict(os.environ, {
            "XDG_RUNTIME_DIR": self.dir,
            "GLASSES_OPENXR_XRDRIVER_DIR": self.path("driver"),
        })
        patcher.start()
        self.addCleanup(patcher.stop)
        self.manifest = self.path("monado.json")
        with open(self.manifest, "w") as f:
            f.write("{}")
        self.xrandr = FakeXrandr()
        self.clock = 1_000_000.0
        self.on_sleep = lambda: None
        self.err = ""
        self.out = ""

    def path(self, *names):
        return os.path.join(self.dir, *names)

    def read(self, *names):
        try:
            with open(self.path(*names)) as f:
                return f.read()
        except FileNotFoundError:
            return None

    def service(self, mode):
        path = self.path(f"service-{mode}")
        write_executable(path, f"#!/bin/sh\nexec {shlex.join([sys.executable, FAKE, mode])}\n")
        return path

    def service_record(self):
        text = self.read("fake_service.json")
        return None if text is None else json.loads(text)

    def assert_gone(self, pid):
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def state_exists(self):
        return os.path.exists(self.path("glasses-openxr", "state.json"))

    def write_driver_state(self):
        with open(self.path("driver", "xr_driver_state"), "w") as f:
            f.write(f"heartbeat={int(self.clock)}\nsbs_mode_supported=true\nsbs_mode_enabled=false\n")

    def sleep(self, seconds):
        self.clock += seconds
        self.on_sleep()

    def invoke(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli._main(argv, run=self.xrandr, prompt=lambda message: None,
                             sleep=self.sleep, now=lambda: self.clock)
        self.out, self.err = out.getvalue(), err.getvalue()
        return code

    def run_game(self, game, *options, mode="ok"):
        return self.invoke(["run", "--monado-service", self.service(mode),
                            "--runtime-json", self.manifest, *options, "--", *game])

    def long_game(self):
        """A 30 s game that writes its process id. A gated fake service waits for that."""
        marker = self.path("game.pid")
        os.environ["FAKE_SERVICE_GATE"] = marker
        with contextlib.suppress(FileNotFoundError):
            os.remove(marker)  # an earlier game's
        return [sys.executable, "-c",
                f"import os, time\n"
                f"with open({marker + '.tmp'!r}, 'w') as f:\n"
                f"    f.write(str(os.getpid()))\n"
                f"os.replace({marker + '.tmp'!r}, {marker!r})\n"
                f"time.sleep(30)\n"]

    def wait_for_log(self, text):
        """For on_sleep: the watch before the game takes as long as the log needs."""
        deadline = time.monotonic() + 10
        while text not in (self.read("glasses-openxr", "monado-service.log") or ""):
            self.assertLess(time.monotonic(), deadline, f"the log never said {text!r}")
            time.sleep(0.01)

    def test_run_passes_environment_to_game(self):
        game = [sys.executable, "-c", "import os; print(os.environ['XR_RUNTIME_JSON'])"]
        # The game inherits file descriptor 1, so capture that and not sys.stdout.
        with tempfile.TemporaryFile("w+") as captured:
            sys.stdout.flush()
            saved = os.dup(1)
            os.dup2(captured.fileno(), 1)
            try:
                code = self.run_game(game, "--fov-diag", "44.5")
            finally:
                os.dup2(saved, 1)
                os.close(saved)
            captured.seek(0)
            self.assertEqual(captured.read(), self.manifest + "\n")
        self.assertEqual(code, 0, self.err)
        env = self.service_record()["env"]
        self.assertEqual(env["SBS_GLASSES_ENABLE"], "1")
        self.assertEqual(env["SBS_GLASSES_DEVICE"], "viture-pro-xr")
        self.assertEqual(env["SBS_GLASSES_FOV_DIAG_DEG"], "44.5")
        self.assertEqual(env["XRT_COMPOSITOR_SCALE_PERCENTAGE"], "100")
        self.assertEqual(env["XRT_COMPOSITOR_XCB_DISPLAY"], "2")
        self.assert_gone(self.service_record()["pid"])
        self.assertFalse(self.state_exists())

    def test_run_writes_the_state_file(self):
        copy = self.path("state-copy")
        source = self.path("glasses-openxr", "state.json")
        game = [sys.executable, "-c", f"import shutil; shutil.copy({source!r}, {copy!r})"]
        self.assertEqual(self.run_game(game, "--display", "xorg-direct"), 0, self.err)
        self.assertEqual(json.loads(self.read("state-copy")),
                         {"backend": "xorg-direct", "output": "DisplayPort-0", "x": 1920, "y": 0,
                          "pid": os.getpid()})

    def test_run_returns_game_exit_code(self):
        self.assertEqual(self.run_game(exits(7)), 7, self.err)

    def test_run_disables_sbs_only_if_it_enabled_it(self):
        self.write_driver_state()
        self.assertEqual(self.run_game(QUIT), 0, self.err)
        self.assertIsNone(self.read("driver", "xr_driver_control"))

        def switch():
            if self.read("driver", "xr_driver_control") == "sbs_mode=enable\n":
                self.xrandr.text = XR

        self.xrandr.text = FLAT_XR
        self.on_sleep = switch
        self.assertEqual(self.run_game(QUIT), 0, self.err)
        self.assertEqual(self.read("driver", "xr_driver_control"), "sbs_mode=disable\n")

    def test_run_exits_2_without_sbs_output(self):
        self.xrandr.text = FLAT_XR
        self.assertEqual(self.run_game(QUIT, "--sbs", "skip"), 2)
        self.assertIsNone(self.service_record())
        self.assertIn("button", self.err)
        self.assertEqual(self.xrandr.calls, [])

    def test_run_exits_2_on_ambiguous_outputs(self):
        self.xrandr.text = TWO_XR
        self.assertEqual(self.run_game(QUIT), 2)
        self.assertIn("DisplayPort-0", self.err)
        self.assertIn("DisplayPort-1", self.err)
        self.assertIsNone(self.service_record())

    def test_run_exits_2_without_game_command(self):
        for argv in (["run"], ["run", "--"]):
            self.assertEqual(self.invoke(argv), 2)
            self.assertIn("game command", self.err)

    def test_run_exits_2_on_usage_error(self):
        self.assertEqual(self.invoke(["run", "--display", "wayland", "--", *QUIT]), 2)

    def test_run_exits_2_on_an_unknown_device(self):
        self.assertEqual(self.run_game(QUIT, "--device", "viture-pro"), 2)
        self.assertIn("viture-pro-xr", self.err)
        self.assertIsNone(self.service_record())
        self.assertEqual(self.run_game(QUIT, "--device", "xreal-air-2-pro"), 0, self.err)
        self.assertEqual(self.service_record()["env"]["SBS_GLASSES_DEVICE"], "xreal-air-2-pro")

    def test_run_exits_2_without_runtime_dir(self):
        del os.environ["XDG_RUNTIME_DIR"]
        self.assertEqual(self.invoke(["run", "--", *QUIT]), 2)
        self.assertIn("XDG_RUNTIME_DIR", self.err)

    def test_run_exits_2_when_the_game_cannot_start(self):
        self.assertEqual(self.run_game([self.path("no-such-game")], "--display", "xorg-direct"), 2)
        self.assertIn("no-such-game", self.err)
        self.assertEqual(self.xrandr.calls, [ON, OFF, AUTO_POS])
        self.assert_gone(self.service_record()["pid"])

    def test_run_exits_3_when_service_fails(self):
        self.assertEqual(self.run_game(QUIT, "--display", "xorg-direct", mode="exit"), 3)
        self.assertIn("vulkan init failed", self.err)
        self.assertEqual(self.xrandr.calls, [ON, OFF, AUTO_POS])
        self.assertFalse(self.state_exists())

    def test_restore_after_game_failure(self):
        self.assertEqual(self.run_game(exits(1), "--display", "xorg-direct"), 1, self.err)
        self.assertEqual(self.xrandr.calls, [ON, OFF, AUTO_POS])

    def test_signal_during_setup_restores_and_starts_nothing(self):
        def interrupt(argv):
            if argv == ON:
                signal.raise_signal(signal.SIGTERM)

        self.xrandr.on_call = interrupt
        before = signal.getsignal(signal.SIGTERM)
        self.assertEqual(self.run_game(QUIT, "--display", "xorg-direct"), 143)
        self.assertEqual(self.xrandr.calls, [ON, OFF, AUTO_POS])
        self.assertIsNone(self.service_record())
        self.assertFalse(self.state_exists())
        self.assertIs(signal.getsignal(signal.SIGTERM), before)

    def test_signal_during_the_button_wait(self):
        self.xrandr.text = FLAT_XR
        self.on_sleep = lambda: signal.raise_signal(signal.SIGINT)
        self.assertEqual(self.run_game(QUIT, "--sbs", "button"), 130)
        self.assertIsNone(self.service_record())

    def test_signal_during_cleanup_does_not_cut_it_short(self):
        def interrupt(argv):
            if argv == OFF:
                signal.raise_signal(signal.SIGHUP)

        self.xrandr.on_call = interrupt
        self.assertEqual(self.run_game(QUIT, "--display", "xorg-direct"), 129)
        self.assertEqual(self.xrandr.calls, [ON, OFF, AUTO_POS])
        self.assertFalse(self.state_exists())

    def test_failed_restore_keeps_state_and_still_disables_sbs(self):
        self.write_driver_state()
        self.xrandr.text = FLAT_XR
        self.on_sleep = lambda: setattr(self.xrandr, "text", XR)
        self.xrandr.fail = [OFF]
        self.assertEqual(self.run_game(QUIT, "--display", "xorg-direct"), 0, self.err)
        self.assertEqual(self.read("driver", "xr_driver_control"), "sbs_mode=disable\n")
        self.assertIn("glasses-openxr restore", self.err)
        self.assertTrue(self.state_exists())
        self.assert_gone(self.service_record()["pid"])

        self.assertEqual(self.invoke(["restore"]), 2)
        self.assertTrue(self.state_exists())
        self.xrandr.fail = []
        self.assertEqual(self.invoke(["restore"]), 0, self.err)
        self.assertFalse(self.state_exists())

    def leave_state(self, text):
        os.mkdir(self.path("glasses-openxr"))
        with open(self.path("glasses-openxr", "state.json"), "w") as f:
            f.write(text)

    def dead_pid(self):
        child = subprocess.Popen(QUIT)
        child.wait()
        return child.pid

    def direct_state(self, **extra):
        return json.dumps({"backend": "xorg-direct", "output": "DisplayPort-0", **extra})

    def test_run_restores_a_dead_runs_display_first(self):
        for text in (self.direct_state(pid=self.dead_pid()), self.direct_state(),
                     self.direct_state(pid="x"), self.direct_state(pid=0)):
            with self.subTest(text=text):
                self.xrandr.calls.clear()
                self.leave_state(text)
                self.assertEqual(self.run_game(QUIT), 0, self.err)
                self.assertEqual(self.xrandr.calls, [OFF, AUTO])
                self.assertFalse(self.state_exists())
                shutil.rmtree(self.path("glasses-openxr"))

    def test_run_restores_before_looking_for_the_output(self):
        self.xrandr.text = FLAT_XR
        self.xrandr.non_desktop = True
        self.leave_state(self.direct_state(pid=self.dead_pid()))
        self.assertEqual(self.run_game(QUIT, "--sbs", "skip"), 2)
        self.assertEqual(self.xrandr.calls, [OFF, AUTO])
        self.assertFalse(self.state_exists())

    def test_run_stops_when_the_dead_runs_display_cannot_be_restored(self):
        self.xrandr.fail = [OFF]
        text = self.direct_state(pid=self.dead_pid())
        self.leave_state(text)
        self.assertEqual(self.run_game(QUIT), 2)
        self.assertIn("state.json", self.err)
        self.assertEqual(self.read("glasses-openxr", "state.json"), text)
        self.assertIsNone(self.service_record())

    def test_run_stops_on_a_damaged_state_file(self):
        self.leave_state("{")
        self.assertEqual(self.run_game(QUIT), 2)
        self.assertIn("state.json", self.err)
        self.assertEqual(self.read("glasses-openxr", "state.json"), "{")
        self.assertIsNone(self.service_record())

    def test_run_refuses_while_another_run_is_alive(self):
        # PermissionError from kill (another user's process) also means alive.
        for pid, kill in ((os.getppid(), os.kill), (1, mock.Mock(side_effect=PermissionError))):
            with self.subTest(pid=pid), mock.patch("os.kill", kill):
                text = self.direct_state(pid=pid)
                self.leave_state(text)
                self.assertEqual(self.run_game(QUIT), 2)
                self.assertIn(str(pid), self.err)
                self.assertEqual(self.xrandr.calls, [])
                self.assertEqual(self.read("glasses-openxr", "state.json"), text)
                self.assertIsNone(self.service_record())
                shutil.rmtree(self.path("glasses-openxr"))

    def test_run_prints_the_log_tail_when_the_game_fails(self):
        self.assertEqual(self.run_game(exits(5)), 5)
        log = self.path("glasses-openxr", "monado-service.log")
        self.assertIn(f"monado-service log: {log}", self.err)
        self.assertIn(f"last lines of {log}", self.err)
        self.assertIn("fake service is up", self.err)

    def test_run_prints_only_the_log_path_when_the_game_succeeds(self):
        self.assertEqual(self.run_game(QUIT), 0)
        self.assertIn(self.path("glasses-openxr", "monado-service.log"), self.err)
        self.assertNotIn("fake service is up", self.err)

    def test_runtime_failure_during_the_game(self):
        for mode, reason in (("die", "exited with code 134"),
                             ("broken", 'logged "Failed to init compositor"')):
            with self.subTest(mode=mode):
                self.xrandr.calls.clear()
                started = time.monotonic()
                self.assertEqual(self.run_game(self.long_game(), "--display", "xorg-direct", mode=mode), 3)
                self.assertLess(time.monotonic() - started, 15)
                self.assertIn("the OpenXR runtime failed while the game was running: ", self.err)
                self.assertIn(reason, self.err)
                self.assertIn("fake service is up", self.err)
                self.assertNotIn("never connected", self.err)
                self.assert_gone(int(self.read("game.pid")))
                self.assert_gone(self.service_record()["pid"])
                self.assertEqual(self.xrandr.calls, [ON, OFF, AUTO_POS])
                self.assertFalse(self.state_exists())

    def test_runtime_failure_before_the_game(self):
        waits = {"die": lambda: time.sleep(0.05),
                 "broken": lambda: self.wait_for_log("Failed to init compositor")}
        for mode, on_sleep in waits.items():
            with self.subTest(mode=mode):
                self.xrandr.calls.clear()
                self.on_sleep = on_sleep
                started = self.path("game-started")
                game = [sys.executable, "-c", f"open({started!r}, 'w').close()"]
                self.assertEqual(self.run_game(game, "--display", "xorg-direct", mode=mode), 3)
                self.assertFalse(os.path.exists(started))
                self.assertIn("the OpenXR runtime failed to start: ", self.err)
                self.assertIn("fake service is up", self.err)
                self.assert_gone(self.service_record()["pid"])
                self.assertEqual(self.xrandr.calls, [ON, OFF, AUTO_POS])
                self.assertFalse(self.state_exists())

    def test_runtime_failure_is_reported_when_the_game_ends_with_it(self):
        log, marker = self.path("glasses-openxr", "monado-service.log"), self.path("game")
        os.environ["FAKE_SERVICE_GATE"] = marker
        game = [sys.executable, "-c",
                f"import time\n"
                f"open({marker!r}, 'w').close()\n"
                f"while 'Failed to init' not in open({log!r}).read():\n"
                f"    time.sleep(0.001)\n"]
        self.assertEqual(self.run_game(game, mode="broken"), 3)
        self.assertIn("Failed to init compositor", self.err)

    def test_run_watches_the_runtime_for_a_second_before_the_game(self):
        self.assertEqual(self.run_game(QUIT), 0, self.err)
        self.assertAlmostEqual(self.clock, 1_000_001.0)

    def test_run_keeps_the_log_of_the_run_before(self):
        self.on_sleep = lambda: self.wait_for_log("Client 1 connected")
        self.assertEqual(self.run_game(QUIT, mode="client"), 0)
        first = self.read("glasses-openxr", "monado-service.log")
        self.on_sleep = lambda: None
        self.assertEqual(self.run_game(QUIT), 0)
        self.assertEqual(self.read("glasses-openxr", "monado-service.log.1"), first)
        self.assertEqual(self.read("glasses-openxr", "monado-service.log"), "fake service is up\n")

    def test_run_says_when_the_game_connects(self):
        self.on_sleep = lambda: self.wait_for_log("Client 1 connected")
        self.assertEqual(self.run_game(QUIT, mode="client"), 0)
        self.assertEqual(self.err.count("the game connected to the OpenXR runtime"), 1)
        self.assertNotIn("warning", self.err)

    def test_run_warns_when_the_game_never_connected(self):
        for code in (0, 7):
            with self.subTest(code=code):
                self.assertEqual(self.run_game(exits(code)), code)
                self.assertIn("warning: the game never connected to the OpenXR runtime, "
                              "so it did not run in VR", self.err)
                self.assertNotIn("the game connected", self.err)

    def test_run_exits_2_without_the_manifest(self):
        text = self.direct_state(pid=self.dead_pid())
        self.leave_state(text)
        missing = self.path("no-such-manifest.json")
        for path in (missing, self.dir):
            with self.subTest(path=path):
                self.assertEqual(self.run_game(QUIT, "--runtime-json", path), 2)
                self.assertIn(path, self.err)
        self.assertIsNone(self.service_record())
        self.assertEqual((self.xrandr.queries, self.xrandr.calls), (0, []))
        self.assertEqual(self.read("glasses-openxr", "state.json"), text)

    def test_signal_during_the_watch_before_the_game(self):
        self.on_sleep = lambda: signal.raise_signal(signal.SIGTERM)
        started = self.path("game-started")
        game = [sys.executable, "-c", f"open({started!r}, 'w').close()"]
        self.assertEqual(self.run_game(game, "--display", "xorg-direct"), 143)
        self.assertFalse(os.path.exists(started))
        self.assert_gone(self.service_record()["pid"])
        self.assertEqual(self.xrandr.calls, [ON, OFF, AUTO_POS])
        self.assertFalse(self.state_exists())

    def test_no_log_tail_when_a_signal_ends_the_game(self):
        # As with Ctrl-C: the game gets the signal too, and fails because of it.
        game = [sys.executable, "-c",
                "import os, signal; os.kill(os.getppid(), signal.SIGINT); raise SystemExit(5)"]
        self.assertEqual(self.run_game(game), 130)
        self.assertNotIn("the game failed", self.err)
        self.assertNotIn("fake service is up", self.err)
        self.assertNotIn("warning", self.err)

    def test_restore_on_sigterm(self):
        os.mkdir(self.path("bin"))
        log, marker = self.path("xrandr.log"), self.path("game.pid")
        write_executable(self.path("bin", "xrandr"), "\n".join([
            f"#!{sys.executable}",
            "import sys",
            "if sys.argv[1:] == ['--query']:",
            f"    sys.stdout.write({XR!r})",
            "else:",
            f"    with open({log!r}, 'a') as f:",
            "        f.write(' '.join(sys.argv[1:]) + '\\n')",
            "",
        ]))
        game = self.long_game()
        launcher = subprocess.Popen(
            [*QUICK_SCRIPT, "run", "--display", "xorg-direct", "--runtime-json", self.manifest,
             "--monado-service", self.service("ok"), "--", *game],
            env=dict(os.environ, PATH=self.path("bin") + os.pathsep + os.environ["PATH"]),
            stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 10
            while not os.path.exists(marker):
                self.assertIsNone(launcher.poll(), "the launcher exited early")
                self.assertLess(time.monotonic(), deadline, "the game never started")
                time.sleep(0.02)
            launcher.send_signal(signal.SIGTERM)
            _, err = launcher.communicate(timeout=10)
        finally:
            if launcher.poll() is None:
                launcher.kill()
                launcher.communicate()
        self.assertEqual(launcher.returncode, 143, err)
        with open(log) as f:
            self.assertEqual(f.read().splitlines(), [" ".join(c[1:]) for c in (ON, OFF, AUTO_POS)])
        self.assert_gone(int(self.read("game.pid")))
        self.assert_gone(self.service_record()["pid"])
        self.assertFalse(self.state_exists())

    def test_group_wide_signal_during_cleanup_still_restores(self):
        """A second Ctrl-C reaches the whole process group, xrandr included."""
        os.mkdir(self.path("bin"))
        log, marker, restoring = self.path("xrandr.log"), self.path("game"), self.path("restoring")
        write_executable(self.path("bin", "xrandr"), "\n".join([
            f"#!{sys.executable}",
            "import sys, time",
            "if sys.argv[1:] == ['--query']:",
            f"    sys.stdout.write({XR!r})",
            "    sys.exit()",
            "if sys.argv[-2:] == ['non-desktop', '0']:",
            f"    open({restoring!r}, 'w').close()",
            "    time.sleep(0.5)",
            f"with open({log!r}, 'a') as f:",
            "    f.write(' '.join(sys.argv[1:]) + '\\n')",
            "",
        ]))
        game = f"import time; open({marker!r}, 'w').close(); time.sleep(30)"
        launcher = subprocess.Popen(
            [*QUICK_SCRIPT, "run", "--display", "xorg-direct", "--runtime-json", self.manifest,
             "--monado-service", self.service("ok"), "--", sys.executable, "-c", game],
            env=dict(os.environ, PATH=self.path("bin") + os.pathsep + os.environ["PATH"]),
            stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            for path in (marker, restoring):
                deadline = time.monotonic() + 10
                while not os.path.exists(path):
                    self.assertIsNone(launcher.poll(), "the launcher exited early")
                    self.assertLess(time.monotonic(), deadline, f"no {path}")
                    time.sleep(0.02)
                os.killpg(launcher.pid, signal.SIGINT)
            _, err = launcher.communicate(timeout=10)
        finally:
            if launcher.poll() is None:
                launcher.kill()
                launcher.communicate()
        self.assertEqual(launcher.returncode, 130, err)
        with open(log) as f:
            self.assertEqual(f.read().splitlines(), [" ".join(c[1:]) for c in (ON, OFF, AUTO_POS)])
        self.assertFalse(self.state_exists())

    def test_restore_command_uses_state_file(self):
        for extra, auto in (({"x": 1920, "y": 0}, AUTO_POS), ({}, AUTO), ({"x": "1920", "y": None}, AUTO)):
            with self.subTest(extra=extra):
                self.xrandr = FakeXrandr(non_desktop=True)
                self.leave_state(self.direct_state(pid=1, **extra))
                self.assertEqual(self.invoke(["restore"]), 0, self.err)
                self.assertEqual(self.xrandr.calls, [OFF, auto])
                self.assertFalse(self.state_exists())
                shutil.rmtree(self.path("glasses-openxr"))

    def test_restore_without_a_mode_keeps_the_state_file(self):
        self.xrandr = FakeXrandr(non_desktop=True)
        self.xrandr.autos_needed = 99
        text = self.direct_state(pid=self.dead_pid(), x=1920, y=0)
        self.leave_state(text)
        for argv in (["restore"], ["run", "--runtime-json", self.manifest, "--", *QUIT]):
            with self.subTest(argv=argv[0]):
                self.assertEqual(self.invoke(argv), 2)
                self.assertIn("DisplayPort-0 still has no mode", self.err)
                self.assertEqual(self.read("glasses-openxr", "state.json"), text)

    def test_run_without_a_mode_afterwards_says_how_to_restore(self):
        self.xrandr.on_call = lambda argv: setattr(self.xrandr, "autos_needed", 99) if argv == ON else None
        self.assertEqual(self.run_game(QUIT, "--display", "xorg-direct"), 0, self.err)
        self.assertIn("could not restore the display: ", self.err)
        self.assertIn("to try again, run: glasses-openxr restore", self.err)
        self.assertTrue(self.state_exists())

    def test_an_output_that_is_gone_does_not_block_the_next_run(self):
        self.xrandr.text = XR.replace("DisplayPort-0", "DisplayPort-7")
        self.leave_state(self.direct_state(pid=self.dead_pid(), x=1920, y=0))
        self.assertEqual(self.run_game(QUIT), 0, self.err)
        self.assertEqual(self.xrandr.calls, [])
        self.assertFalse(self.state_exists())

    def test_run_selects_the_direct_target_only_for_the_direct_backend(self):
        for name, value in (("xorg-direct", "1"), ("xorg-window", None), ("none", None)):
            with self.subTest(name=name):
                self.assertEqual(self.run_game(QUIT, "--display", name), 0, self.err)
                self.assertEqual(self.service_record()["env"].get("XRT_COMPOSITOR_FORCE_RANDR"), value)

    def test_restore_with_a_damaged_state_file(self):
        for text in ("{", "[]", "{}"):
            with self.subTest(text=text):
                self.leave_state(text)
                self.assertEqual(self.invoke(["restore"]), 2)
                self.assertIn("state.json", self.err)
                self.assertTrue(self.state_exists())
                shutil.rmtree(self.path("glasses-openxr"))

    def test_restore_with_nothing_to_do(self):
        self.assertEqual(self.invoke(["restore"]), 0)
        self.assertIn("nothing to restore", self.out)


if __name__ == "__main__":
    unittest.main()
