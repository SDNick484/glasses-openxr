# Phase 0: FreeSpace Open in stereo on the glasses, fixed pose: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** FreeSpace Open 26.2.0 with `-vr` shows correct stereo on the Viture Pro XR through a new Monado driver with a fixed head pose, started and cleaned up by one launcher command.

**Architecture:** A Monado driver (`sbs_glasses`) declares a 3840x1080 side by side screen with no distortion and a per-eye field of view computed from a diagonal preset. A builder enables it by environment variable. A Python launcher finds the glasses' output, sets up the display path, starts `monado-service`, runs the game, and restores everything. Tracking, tuning, and the Steam Deck are later phases (see the roadmap).

**Tech Stack:** C11 inside Monado (CMake, Catch2 tests), Python 3.11 or later with the standard library only (`unittest`), a Gentoo live ebuild, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-25-glasses-openxr-design.md`. Roadmap for Phases 1 to 7: `docs/superpowers/plans/2026-12-25-roadmap.md`.

## Global Constraints

- Three repositories. `SDNick484/monado` (BSL-1.0, SPDX header on every new file), `SDNick484/glasses-openxr` (GPL-2.0-or-later), and the owner's overlay `SDNick484/gentoo-nick`.
- Pinned sources. Monado `7016022`. FreeSpace Open tag `release_26_2_0` (`2b57379`). XRLinuxDriver `v2.12.2` (`0ce9512`). If a scratch clone is gone, clone these again; do not work from memory of them.
- Commit identity: `Nick Andrade <SDNick484@users.noreply.github.com>`.
- One branch and one pull request per task. Pull requests are opened and never merged by the worker. A pull request that depends on an unmerged one is based on that branch and says so in its first line. Every pull request targets the owner's repository, never Monado upstream.
- Never push to `main`, force-push, or rewrite history, except the two initial pushes the owner approves in Task 0.
- Text written under the owner's name (pull request bodies, docs, commit messages) uses the Oxford comma and no en or em dashes.
- Privacy, before every commit: grep the staged diff for the owner's private-name list, private LAN address prefixes, and the LAN domain, as the owner's global instructions describe. No hostnames, LAN addresses, family names, employer, or personal email in any tracked file. Use `example.com` and RFC 5737 ranges in examples.
- No game data in any repository, including shareware and FreeSpace `.vp` files.
- Python: 3.11 or later, standard library only. Editor named in any doc: `vim`.
- No systemd in any instruction. No X11-only assumption inside the driver.
- Display constants: screen 3840x1080, eye 1920x1080, 60 Hz. Presets: `viture-pro-xr` 43.0 degrees diagonal, `xreal-air-2-pro` 45.0.
- Do not build on, or copy source from, XRLinuxDriver or xrdome into the Monado driver.

## Review Focus

1. **The launcher dies or the game crashes while the glasses' output is marked non-desktop.** The output must come back to the desktop. Pinned in Task 5 (`test_restore_after_game_failure`, `test_restore_on_sigterm`, `test_restore_command_uses_state_file`).
2. **The glasses are in 1920x1080 at start** (the Viture after every reconnect). Nothing is started, the message says how to switch, exit code 2. Pinned in Task 4 (`test_no_sbs_output_reports_and_does_not_request_when_button_mode`) and Task 5 (`test_run_exits_2_without_sbs_output`).
3. **XRLinuxDriver is not running.** Phase 0 does not need it for pose. The launcher must fall back to asking for the glasses' button, not fail. Pinned in Task 4 (`test_auto_falls_back_to_button_when_driver_absent`).
4. **Bad driver settings in the environment** (width 0, a field of view of 0 or 200, an unknown device name). The driver warns and uses the preset, and never creates a zero-size view. Pinned in Task 2 (`"bad settings fall back to the preset"`).
5. **`monado-service` exits at once or never creates its socket.** The launcher stops waiting after its timeout, prints the end of the service log, restores the display, and exits 3. Pinned in Task 5 (`test_service_exit_before_socket`, `test_service_socket_timeout`).

---

### Task 0: Repositories (needs the owner's go-ahead at the time)

**Files:** none in a working tree yet.

**Interfaces:**
- Produces: `SDNick484/monado` with `main` equal to upstream `7016022`; `SDNick484/glasses-openxr` with one initial commit on `main` (`LICENSE` with the GPL-2.0 text, and a five-line `README.md`).

- [ ] **Step 1: Ask the owner, in one message, to approve exactly these actions:** create public `SDNick484/monado`; push upstream Monado `main` at `7016022` to it unchanged; create public `SDNick484/glasses-openxr`; push one initial commit to its `main`. Do nothing until the answer is yes.
- [ ] **Step 2: Create and push.** `gh repo create SDNick484/monado --public`, then push the pinned commit as `main`. `gh repo create SDNick484/glasses-openxr --public`, add `LICENSE` and `README.md` in `~/src/glasses-openxr`, commit by path, push `main`.
- [ ] **Step 3: Verify.** Run `gh repo view SDNick484/monado --json defaultBranchRef,visibility` and the same for `glasses-openxr`. Expected: `main`, `PUBLIC`, for both.
- [ ] **Step 4: Open the docs pull request.** Branch `design-docs` in `glasses-openxr`, commit `docs/superpowers/` by path, push, and open a pull request titled "Design and Phase 0 plan".

### Task 1: GitHub CI for the Monado copy

**Files:**
- Create: `.github/workflows/sbs-glasses.yml` (in `SDNick484/monado`, branch `ci-github`, based on `main`)

**Interfaces:**
- Produces: a workflow named `sbs-glasses` with one job `build-test` that later tasks extend. It configures with `-G Ninja -DXRT_BUILD_DRIVER_SBS_GLASSES=ON -DXRT_HAVE_SYSTEM_CJSON=ON`, builds, and runs `ctest --output-on-failure -R 'tests_(pose|relation_history)'`.

This stays its own commit and pull request so the driver commits remain clean for a later merge request to Monado, which has no `.github/` directory.

- [ ] **Step 1: Write the workflow.** Trigger on `pull_request` and on pushes to branches matching `ci-github` and `sbs-glasses-*`. Run in an `archlinux:latest` container. Install the build dependencies Monado's `CMakeLists.txt` asks for (Eigen, cJSON, glslang, Vulkan headers and loader, libusb, libbsd, udev, libxcb, libXrandr, Mesa, SDL2). The unknown CMake option is ignored with a warning until Task 2 defines it.
- [ ] **Step 2: Push and watch.** Run `gh run watch` on the branch's run. Expected: `build-test` succeeds and the log shows both tests passing.
- [ ] **Step 3: Commit and open the pull request** titled "CI: build and test on GitHub".

### Task 2: The `sbs_glasses` device (display, field of view, fixed pose)

**Files** (branch `sbs-glasses-device`, based on `ci-github`):
- Create: `src/xrt/drivers/sbs_glasses/sbs_glasses_interface.h`
- Create: `src/xrt/drivers/sbs_glasses/sbs_glasses_config.c`
- Create: `src/xrt/drivers/sbs_glasses/sbs_glasses_hmd.c`
- Modify: `CMakeLists.txt` (option `XRT_BUILD_DRIVER_SBS_GLASSES`, default ON on Linux; add `"SBS_GLASSES"` to `AVAILABLE_DRIVERS`; add a status line beside `DRIVER_SIMULATED`)
- Modify: `src/xrt/drivers/CMakeLists.txt` (static library `drv_sbs_glasses`, linking `xrt-interfaces aux_util aux_math`, appended to `ENABLED_HEADSET_DRIVERS`)
- Modify: `tests/CMakeLists.txt` (add `tests_sbs_glasses` when the option is on; link `drv_sbs_glasses xrt-interfaces aux_math`)
- Modify: `.github/workflows/sbs-glasses.yml` (the `ctest -R` pattern gains `sbs_glasses`)
- Test: `tests/tests_sbs_glasses.cpp`

**Interfaces:**
- Consumes: Monado's `u_device.h` (`U_DEVICE_ALLOCATE`, `u_device_get_view_poses`), `u_distortion_mesh.h` (`u_distortion_mesh_set_none`), `m_relation_history.h`, `u_debug.h` (`DEBUG_GET_ONCE_*`). Follow `src/xrt/drivers/sample/sample_hmd.c` for the shape.
- Produces, all declared in `sbs_glasses_interface.h`:

```c
struct sbs_glasses_config
{
	char device[32];      // preset name as given
	uint32_t width;       // whole screen, pixels
	uint32_t height;
	float refresh_hz;
	float fov_diag_deg;   // per eye, diagonal
};

// Fills out from a preset name. Returns false and leaves out untouched for an unknown name.
bool sbs_glasses_preset(const char *name, struct sbs_glasses_config *out);

// Preset from SBS_GLASSES_DEVICE (default "viture-pro-xr"), then SBS_GLASSES_FOV_DIAG_DEG,
// SBS_GLASSES_WIDTH, SBS_GLASSES_HEIGHT, and SBS_GLASSES_REFRESH_HZ where set and valid.
void sbs_glasses_config_from_env(struct sbs_glasses_config *out);

// Applies the same validity rules to a config built by hand. Returns how many fields were replaced.
int sbs_glasses_config_sanitize(struct sbs_glasses_config *cfg);

// Symmetric field of view for one eye of eye_w by eye_h pixels.
void sbs_glasses_fov_from_diag(float diag_deg, uint32_t eye_w, uint32_t eye_h, struct xrt_fov *out);

struct xrt_device *sbs_glasses_hmd_create(const struct sbs_glasses_config *cfg);
```

Validity rules: `width` even and at least 2, `height` at least 1, `refresh_hz` in [24, 240], `fov_diag_deg` in [5, 170]. An invalid field is replaced by the `viture-pro-xr` preset's value (or the named preset's, when the name is known) and logged at warning level. An unknown device name selects `viture-pro-xr` and is logged.

- [ ] **Step 1: Write the failing tests** in `tests/tests_sbs_glasses.cpp`:

```cpp
#include "catch_amalgamated.hpp"
#include "sbs_glasses/sbs_glasses_interface.h"
#include "xrt/xrt_device.h"
#include "os/os_time.h"
#include <cmath>

TEST_CASE("presets")
{
	struct sbs_glasses_config c = {};
	REQUIRE(sbs_glasses_preset("viture-pro-xr", &c));
	CHECK(c.width == 3840);
	CHECK(c.height == 1080);
	CHECK(c.refresh_hz == Catch::Approx(60.0f));
	CHECK(c.fov_diag_deg == Catch::Approx(43.0f));
	REQUIRE(sbs_glasses_preset("xreal-air-2-pro", &c));
	CHECK(c.fov_diag_deg == Catch::Approx(45.0f));
	CHECK_FALSE(sbs_glasses_preset("no-such-glasses", &c));
}

TEST_CASE("field of view from the diagonal")
{
	struct xrt_fov f = {};
	sbs_glasses_fov_from_diag(43.0f, 1920, 1080, &f);
	CHECK(std::tan(f.angle_right) == Catch::Approx(0.34332f).margin(1e-4));
	CHECK(std::tan(f.angle_up) == Catch::Approx(0.19312f).margin(1e-4));
	CHECK(f.angle_left == Catch::Approx(-f.angle_right));
	CHECK(f.angle_down == Catch::Approx(-f.angle_up));
	sbs_glasses_fov_from_diag(45.0f, 1920, 1080, &f);
	CHECK(std::tan(f.angle_right) == Catch::Approx(0.36102f).margin(1e-4));
	CHECK(std::tan(f.angle_up) == Catch::Approx(0.20307f).margin(1e-4));
}

TEST_CASE("bad settings fall back to the preset")
{
	struct sbs_glasses_config c = {};
	REQUIRE(sbs_glasses_preset("viture-pro-xr", &c));
	c.width = 0;
	c.fov_diag_deg = 200.0f;
	c.refresh_hz = 0.0f;
	CHECK(sbs_glasses_config_sanitize(&c) == 3);
	CHECK(c.width == 3840);
	CHECK(c.fov_diag_deg == Catch::Approx(43.0f));
	CHECK(c.refresh_hz == Catch::Approx(60.0f));
	c.width = 3841; // odd: cannot split into two eyes
	CHECK(sbs_glasses_config_sanitize(&c) == 1);
	CHECK(c.width == 3840);
}

TEST_CASE("device layout and fixed pose")
{
	struct sbs_glasses_config c = {};
	REQUIRE(sbs_glasses_preset("viture-pro-xr", &c));
	struct xrt_device *xdev = sbs_glasses_hmd_create(&c);
	REQUIRE(xdev != nullptr);
	REQUIRE(xdev->hmd != nullptr);
	CHECK(xdev->device_type == XRT_DEVICE_TYPE_HMD);
	CHECK(xdev->hmd->screens[0].w_pixels == 3840);
	CHECK(xdev->hmd->screens[0].h_pixels == 1080);
	CHECK(std::llabs(xdev->hmd->screens[0].nominal_frame_interval_ns - 16666666LL) < 1000);
	CHECK(xdev->hmd->views[0].viewport.x_pixels == 0);
	CHECK(xdev->hmd->views[1].viewport.x_pixels == 1920);
	for (int eye = 0; eye < 2; eye++) {
		CHECK(xdev->hmd->views[eye].viewport.y_pixels == 0);
		CHECK(xdev->hmd->views[eye].viewport.w_pixels == 1920);
		CHECK(xdev->hmd->views[eye].viewport.h_pixels == 1080);
		CHECK(xdev->hmd->views[eye].display.w_pixels == 1920);
		CHECK(xdev->hmd->views[eye].display.h_pixels == 1080);
		CHECK(std::tan(xdev->hmd->distortion.fov[eye].angle_right) == Catch::Approx(0.34332f).margin(1e-4));
	}
	CHECK(xdev->hmd->blend_mode_count == 1);
	CHECK(xdev->hmd->blend_modes[0] == XRT_BLEND_MODE_OPAQUE);
	CHECK(xdev->supported.orientation_tracking);
	CHECK_FALSE(xdev->supported.position_tracking);

	struct xrt_space_relation rel = {};
	REQUIRE(xrt_device_get_tracked_pose(xdev, XRT_INPUT_GENERIC_HEAD_POSE, os_monotonic_get_ns(), &rel) == XRT_SUCCESS);
	CHECK((rel.relation_flags & XRT_SPACE_RELATION_ORIENTATION_VALID_BIT) != 0);
	CHECK(rel.pose.orientation.w == Catch::Approx(1.0f));
	CHECK(rel.pose.position.x == 0.0f);
	CHECK(rel.pose.position.y == 0.0f);
	CHECK(rel.pose.position.z == 0.0f);
	CHECK(xrt_device_get_tracked_pose(xdev, XRT_INPUT_GENERIC_HAND_TRACKING_LEFT, 0, &rel) != XRT_SUCCESS);
	xrt_device_destroy(&xdev);
}
```

- [ ] **Step 2: Run to verify it fails.** `cmake --build build --target tests_sbs_glasses`. Expected: the build fails because `sbs_glasses_interface.h` does not exist.
- [ ] **Step 3: Add the CMake wiring** listed under Files.
- [ ] **Step 4: Implement `sbs_glasses_config.c`:** the preset table, `sbs_glasses_preset`, `sbs_glasses_config_sanitize`, `sbs_glasses_config_from_env`, and `sbs_glasses_fov_from_diag`. The formula, with `a = eye_w / eye_h` and `t = tan(diag / 2)`: `tan_h = t * a / sqrt(a * a + 1)`, `tan_v = t / sqrt(a * a + 1)`; the four angles are `atan` of those with left and down negative.
- [ ] **Step 5: Implement `sbs_glasses_hmd.c`:** `sbs_glasses_hmd_create` following `sample_hmd.c`. Device string `"SBS Glasses (<device>)"`, serial `"sbs-glasses"`, name `XRT_DEVICE_GENERIC_HMD`. Eye size is `width / 2` by `height`. One identity relation, flagged orientation valid and tracked, pushed to the relation history at creation. Position stays zero and is never flagged tracked.
- [ ] **Step 6: Run the tests.** `ctest --test-dir build --output-on-failure -R tests_sbs_glasses`. Expected: 4 test cases pass.
- [ ] **Step 7: Commit, push, and open the pull request** titled "d/sbs_glasses: device with fixed pose". Wait for the `sbs-glasses` workflow to pass.

### Task 3: The builder, and the device visible to `monado-cli`

**Files** (branch `sbs-glasses-builder`, based on `sbs-glasses-device`):
- Create: `src/xrt/targets/common/target_builder_sbs_glasses.c`
- Modify: `src/xrt/targets/common/target_builder_interface.h` (define `T_BUILDER_SBS_GLASSES` when `XRT_BUILD_DRIVER_SBS_GLASSES` is defined, beside the simulated one near line 63; declare the create function near line 161)
- Modify: `src/xrt/targets/common/target_lists.c` (include the interface header under the driver guard; add the builder to `target_builder_list` directly after the simulated entry)
- Modify: `src/xrt/targets/common/CMakeLists.txt` (add the source and link `drv_sbs_glasses`, as lines 59 and 113 do for simulated)
- Modify: `.github/workflows/sbs-glasses.yml` (add the smoke step below)

**Interfaces:**
- Consumes: `sbs_glasses_config_from_env`, `sbs_glasses_hmd_create` (Task 2).
- Produces: `struct xrt_builder *t_builder_sbs_glasses_create(void);` with identifier `"sbs_glasses"`, name `"Side by side glasses (external pose)"`, driver list `{"sbs_glasses"}`. Enabled by `SBS_GLASSES_ENABLE` (boolean, default false), which later phases and the launcher rely on.

Follow `target_builder_simulated.c`. `exclude_from_automatic_discovery` is the negation of `SBS_GLASSES_ENABLE`. `estimate_system` sets `certain.head = true` and priority 50, so that when the owner enables it, it wins over any USB-detected headset builder (the others in this file use -20 to -50). `open_system` goes through `t_builder_open_system_static_roles`; the implementation creates the head from the environment config, sets its tracking origin type to `XRT_TRACKING_TYPE_OTHER`, adds it to `static_xdevs`, and assigns `tbo->head`. No controllers.

- [ ] **Step 1: Write the smoke check as a CI step:**

```sh
out_on=$(SBS_GLASSES_ENABLE=1 build/src/xrt/targets/cli/monado-cli test 2>&1)
out_off=$(build/src/xrt/targets/cli/monado-cli test 2>&1 || true)   # with no headset it reports "No HMD found"
echo "$out_on" | grep -F 'SBS Glasses (viture-pro-xr)'
! echo "$out_off" | grep -F 'SBS Glasses'
SBS_GLASSES_ENABLE=1 SBS_GLASSES_DEVICE=xreal-air-2-pro build/src/xrt/targets/cli/monado-cli test 2>&1 \
  | grep -F 'SBS Glasses (xreal-air-2-pro)'
```

`monado-cli test` creates the system devices and lists each by its device string (read: `cli_cmd_test.c:102-109`, `"\t%2u: %s\n"`). `monado-cli probe` does not print device strings.

- [ ] **Step 2: Run it locally to verify it fails.** Expected: the first `grep` finds nothing.
- [ ] **Step 3: Implement the builder and the wiring.**
- [ ] **Step 4: Run the smoke check and the Task 2 tests.** Expected: all three `grep` lines succeed and `tests_sbs_glasses` still passes.
- [ ] **Step 5: Commit, push, and open the pull request** titled "t/common: sbs_glasses builder". Wait for the workflow to pass.

### Task 4: Launcher: outputs, XRLinuxDriver state, and getting into side by side mode

**Files** (repository `glasses-openxr`, branch `launcher-outputs-driver`, based on `main`):
- Create: `glasses_openxr/__init__.py` (empty)
- Create: `glasses_openxr/outputs.py`
- Create: `glasses_openxr/xrdriver.py`
- Create: `.github/workflows/ci.yml` (runs `python -m unittest discover -s tests -v` on Python 3.11 and 3.13)
- Test: `tests/test_outputs.py`, `tests/test_xrdriver.py`

**Interfaces:**
- Produces:

```python
# outputs.py
SBS_W, SBS_H = 3840, 1080
class Output(NamedTuple): name: str; w: int; h: int; x: int; y: int
def parse_xrandr(text: str) -> list[Output]            # connected outputs that have a mode set
def output_index(text: str, name: str) -> int | None   # zero-based position among ALL output lines, connected or not
def list_outputs(run=subprocess.run) -> tuple[list[Output], str]   # (outputs, raw text); ([], "") if xrandr fails
def pick_sbs_output(outs: list[Output], name: str | None) -> Output | None
    # name given: that output only if it is 3840x1080. No name: the single 3840x1080 output.
    # Raises AmbiguousOutput (a ValueError) listing the names when more than one matches.

# xrdriver.py
def driver_dir(env=os.environ) -> str                  # $GLASSES_OPENXR_XRDRIVER_DIR or "/dev/shm"
def parse_state(text: str) -> dict[str, str]           # heartbeat, sbs_mode_supported, sbs_mode_enabled
def sbs_problem(state: dict, now: int) -> str | None   # None when the driver can be asked
def request(text: str, env=os.environ) -> None         # truncate-in-place write to xr_driver_control, O_NOFOLLOW
def ensure_sbs(mode: str, name: str | None, *, list_outputs, prompt, sleep, now,
               request_wait=8.0, button_wait=60.0, poll=0.2) -> tuple[Output | None, bool, str | None]
    # mode "skip": only look. "button": look, else prompt and poll for button_wait.
    # "auto": look, else ask the driver and poll request_wait, else fall back to "button".
    # Returns (output, switched_by_us, reason_if_none).
```

`output_index` exists because Monado's X11 window target indexes the raw RandR output array, including disconnected outputs (read: `comp_window_xcb.c:334-372`), and `xrandr --query` prints outputs in that order. The driver protocol is the one azahar-xr uses (`~/src/azahar-xr/azahar-xr`, lines 95 to 168); a heartbeat older than 5 seconds means not running.

- [ ] **Step 1: Write the failing tests.** `tests/test_outputs.py` uses this fixture and asserts:

```python
XR = """Screen 0: minimum 320 x 200, current 5760 x 1080, maximum 16384 x 16384
eDP connected primary 1920x1080+0+0 (normal left inverted right x axis y axis) 309mm x 174mm
HDMI-A-0 disconnected (normal left inverted right x axis y axis)
DisplayPort-0 connected 3840x1080+1920+0 (normal left inverted right x axis y axis) 120mm x 70mm
DisplayPort-1 connected (normal left inverted right x axis y axis)
"""
def test_parse(self):
    self.assertEqual(parse_xrandr(XR), [Output("eDP", 1920, 1080, 0, 0), Output("DisplayPort-0", 3840, 1080, 1920, 0)])
def test_index_counts_disconnected(self):
    self.assertEqual(output_index(XR, "DisplayPort-0"), 2)
    self.assertIsNone(output_index(XR, "DP-9"))
def test_pick(self):
    outs = parse_xrandr(XR)
    self.assertEqual(pick_sbs_output(outs, None).name, "DisplayPort-0")
    self.assertIsNone(pick_sbs_output(outs, "eDP"))
    self.assertIsNone(pick_sbs_output([outs[0]], None))
def test_two_sbs_outputs_need_a_name(self):
    two = [Output("A", 3840, 1080, 0, 0), Output("B", 3840, 1080, 3840, 0)]
    with self.assertRaises(AmbiguousOutput): pick_sbs_output(two, None)
    self.assertEqual(pick_sbs_output(two, "B").name, "B")
```

`tests/test_xrdriver.py` uses a temporary directory as the driver directory and injected `list_outputs`, `prompt`, `sleep`, and `now`:

```python
def test_already_sbs_does_nothing(self):          # output present: returns (out, False, None), no control file written
def test_auto_requests_and_finds(self):           # fresh heartbeat, supported: control file holds "sbs_mode=enable\n", returns (out, True, None)
def test_auto_falls_back_to_button_when_driver_absent(self):   # no state file: prompt called once, output appears, (out, False, None)
def test_auto_falls_back_to_button_when_request_times_out(self):
def test_no_sbs_output_reports_and_does_not_request_when_button_mode(self):  # never appears: (None, False, reason), no control file, reason mentions the button
def test_skip_never_prompts(self):
def test_stale_heartbeat_is_not_running(self):    # heartbeat 6 s old -> sbs_problem mentions "not running"
def test_request_refuses_symlink(self):           # control path is a symlink -> OSError, target untouched
```

- [ ] **Step 2: Run to verify they fail.** `python -m unittest discover -s tests -v`. Expected: import errors.
- [ ] **Step 3: Implement `outputs.py` and `xrdriver.py`** to the signatures above.
- [ ] **Step 4: Run the tests.** Expected: all pass.
- [ ] **Step 5: Commit, push, and open the pull request** titled "Launcher: outputs and side by side mode". Wait for `ci` to pass.

### Task 5: Launcher: display backends, the runtime, and `run` / `restore`

**Files** (branch `launcher-run`, based on `launcher-outputs-driver`):
- Create: `glasses_openxr/display.py`
- Create: `glasses_openxr/runtime.py`
- Create: `glasses_openxr/cli.py`
- Create: `glasses-openxr` (executable; puts its own directory on `sys.path` and calls `cli.main()`)
- Test: `tests/test_display.py`, `tests/test_runtime.py`, `tests/test_cli.py`, `tests/fake_service.py`

**Interfaces:**
- Consumes: Task 4's functions. The driver's `SBS_GLASSES_ENABLE` and `SBS_GLASSES_DEVICE` (Tasks 2 and 3).
- Produces:

```python
# display.py
class Backend(Protocol):
    name: str
    def setup(self, out: Output, xrandr_text: str) -> dict[str, str]   # extra environment for the runtime
    def restore(self) -> None                                           # idempotent
def make_backend(name: str, run=subprocess.run) -> Backend              # "xorg-direct" | "xorg-window" | "none"
def detect_backend(env=os.environ) -> str                               # "xorg-window" unless told otherwise in Phase 0

# runtime.py
def socket_path(env=os.environ) -> str                                  # $XDG_RUNTIME_DIR/monado_comp_ipc
def start_service(argv: list[str], env: dict, log_path: str, *, timeout=20.0, poll=0.1) -> subprocess.Popen
    # Raises ServiceFailed(reason, log_tail) if the process exits first or the socket does not appear in time.
def stop_service(proc: subprocess.Popen, *, grace=5.0) -> None          # SIGTERM, then SIGKILL after grace

# cli.py
def main(argv=None) -> int
```

Backends:

| Name | `setup` runs | `setup` returns | `restore` runs |
|---|---|---|---|
| `xorg-direct` | `xrandr --output <name> --set non-desktop 1` | `{}` | `xrandr --output <name> --set non-desktop 0`, then `xrandr --output <name> --auto` |
| `xorg-window` | nothing | `XRT_COMPOSITOR_FORCE_XCB=1`, `XRT_COMPOSITOR_XCB_FULLSCREEN=1`, `XRT_COMPOSITOR_XCB_DISPLAY=<output_index>` | nothing |
| `none` | nothing | `{}` | nothing |

`detect_backend` returns `xorg-window` in Phase 0. `xorg-direct` is chosen only by `--display xorg-direct`, because it is unverified on the glasses; checklist 0 compares the two.

Command line:

```
glasses-openxr run [--display {auto,xorg-direct,xorg-window,none}] [--sbs {auto,button,skip}]
                   [--output NAME] [--device NAME] [--fov-diag DEG]
                   [--monado-service PATH] [--runtime-json PATH] -- <game command...>
glasses-openxr restore
```

Defaults: `--display auto`, `--sbs auto`, `--device viture-pro-xr`, `--monado-service monado-service`, `--runtime-json /usr/share/openxr/1/openxr_monado.json`.

`run`, in order: `ensure_sbs`; `backend.setup`; write `$XDG_RUNTIME_DIR/glasses-openxr/state.json` (`{"backend": ..., "output": ..., "pid": ...}`); `start_service` with the caller's environment plus `SBS_GLASSES_ENABLE=1`, `SBS_GLASSES_DEVICE`, `SBS_GLASSES_FOV_DIAG_DEG` when `--fov-diag` is given, `XRT_COMPOSITOR_SCALE_PERCENTAGE=100`, and the backend's variables, logging to `$XDG_RUNTIME_DIR/glasses-openxr/monado-service.log`; run the game with `XR_RUNTIME_JSON` set; then, in a `finally` and on SIGINT or SIGTERM, stop the service, call `backend.restore`, and delete the state file. If, and only if, the launcher itself switched the glasses to side by side mode, it writes `sbs_mode=disable` to the driver's control file as the last cleanup step.

Exit codes: the game's own code on a normal run; 2 for a usage or environment problem (no 3840x1080 output, ambiguous outputs, missing game command); 3 when the runtime fails to start. `restore` reads the state file and runs that backend's `restore`; with no state file it prints "nothing to restore" and exits 0.

- [ ] **Step 1: Write the failing tests.** A recording fake stands in for `xrandr` (`run` appends its argument list to a list and returns the fixture text). `tests/fake_service.py` takes a mode argument: `ok` (creates the socket path it is given, then sleeps), `exit` (exits 1 at once after printing "vulkan init failed"), and `hang` (sleeps without creating the socket).

```python
# test_display.py
def test_direct_sets_and_restores_non_desktop(self)   # recorded calls equal the table's, in order; restore twice records once
def test_window_env_uses_raw_index(self)              # XRT_COMPOSITOR_XCB_DISPLAY == "2" for the Task 4 fixture
# test_runtime.py
def test_service_ok(self)                             # returns a live Popen; stop_service ends it
def test_service_exit_before_socket(self)             # ServiceFailed; log_tail contains "vulkan init failed"
def test_service_socket_timeout(self)                 # mode hang, timeout=0.5: ServiceFailed mentions the socket path; process is gone afterwards
# test_cli.py  (main() with injected fakes, game command = [sys.executable, "-c", "..."])
def test_run_passes_environment_to_game(self)         # game prints XR_RUNTIME_JSON; service env has SBS_GLASSES_ENABLE=1 and XRT_COMPOSITOR_SCALE_PERCENTAGE=100
def test_run_returns_game_exit_code(self)             # game exits 7 -> main returns 7
def test_run_disables_sbs_only_if_it_enabled_it(self)  # switched by the launcher: control file ends as "sbs_mode=disable\n"; already in SBS: control file never written
def test_run_exits_2_without_sbs_output(self)         # --sbs skip, no 3840x1080: returns 2, service never started, message names the glasses' button
def test_run_exits_2_on_ambiguous_outputs(self)       # two 3840x1080 outputs, no --output: returns 2 and lists both names
def test_run_exits_3_when_service_fails(self)         # returns 3; backend restored; state file gone
def test_restore_after_game_failure(self)             # xorg-direct, game exits 1: recorded calls end with non-desktop 0
def test_restore_on_sigterm(self)                     # launcher subprocess gets SIGTERM mid-game: fake xrandr log ends with non-desktop 0; exit code 143
def test_restore_command_uses_state_file(self)        # state file left behind by a killed run: `restore` records non-desktop 0 and removes the file
def test_restore_with_nothing_to_do(self)             # prints "nothing to restore", returns 0
```

- [ ] **Step 2: Run to verify they fail.** Expected: import errors.
- [ ] **Step 3: Implement `display.py`, `runtime.py`, `cli.py`, and the `glasses-openxr` script.**
- [ ] **Step 4: Run all tests.** `python -m unittest discover -s tests -v`. Expected: all pass, including Task 4's.
- [ ] **Step 5: Commit, push, and open the pull request** titled "Launcher: run and restore". Wait for `ci` to pass.

### Task 6: The Monado live ebuild in the overlay

**Files** (repository `gentoo-nick`, branch `monado-sbs-glasses`):
- Create: `media-libs/monado/monado-9999.ebuild`
- Create: `media-libs/monado/metadata.xml`
- Modify: `README.md` (one keyword line and one table row, in the file's existing style)

**Interfaces:**
- Produces: `media-libs/monado-9999::nick`, installing `monado-service`, `monado-cli`, and `/usr/share/openxr/1/openxr_monado.json`. The branch built is `sbs-glasses-builder` by default and can be changed with git-r3's `EGIT_OVERRIDE_BRANCH_SDNICK484_MONADO`.

Start from GURU's `media-libs/monado/monado-9999.ebuild`. Changes: `EGIT_REPO_URI="https://github.com/SDNick484/monado.git"`, `EGIT_BRANCH="sbs-glasses-builder"`, add `-DXRT_BUILD_DRIVER_SBS_GLASSES=ON`, keep `-DXRT_HAVE_SYSTEMD=$(usex systemd)`, and drop the `media-libs/openxr-loader` dependency only if a build without it succeeds (Monado is the runtime, not a client).

- [ ] **Step 1: Write the ebuild and metadata.**
- [ ] **Step 2: Check it.** Run `pkgcheck scan media-libs/monado` in the overlay. Expected: no errors. If the sandbox can build it, run `ebuild media-libs/monado/monado-9999.ebuild clean compile` and record the result in the pull request; if it cannot, say so in the pull request.
- [ ] **Step 3: Commit, push, and open the pull request** titled "media-libs/monado: live ebuild with the sbs_glasses driver".

### Task 7: Setup page, hardware checklist 0, and the sandbox experiment

**Files** (repository `glasses-openxr`, branch `phase-0-docs`, based on `launcher-run`):
- Create: `docs/setup-gentoo.md`
- Create: `docs/checklists/0-freespace-fixed-pose.md`
- Create: `docs/sandbox.md`
- Modify: `README.md` (what the project is, a status table with "confirmed" and "untested" rows in azahar-xr's style, and links to the three docs)

**Interfaces:**
- Consumes: the launcher's command line (Task 5), the ebuild's atom (Task 6).

- [ ] **Step 1: Settle three facts from source before writing, and cite each in the page:** the installed path of the FreeSpace Open binary from GURU's `games-engines/fs2_open-26.2.0.ebuild`; how FreeSpace Open is pointed at the retail data directory (read `code/cmdline/cmdline.cpp` and `code/osapi` at `release_26_2_0`); and where it stores the "VR Resolution" option (`Graphics.ResolutionVR`, `code/graphics/2d.cpp:736`).
- [ ] **Step 2: Unpack the owner's FreeSpace 2 data for the sandbox experiment.** The GOG installer is at `~/src/setup_freespace_2_1.20_v3_gog_(76093).exe` with its `-1.bin` beside it (already version 1.20 v3, so the separate patch file is not needed). Do not execute it. Unpack with `innoextract -d ~/games/freespace2 <the .exe>` (`app-arch/innoextract`; if it is not installed, ask the owner to install it and skip the FreeSpace part of Step 5). The target is outside every repository. Expected: `root_fs2.vp` and the other `.vp` files exist under the target.
- [ ] **Step 3: Write `docs/setup-gentoo.md`:** enabling GURU and the owner's overlay; the `package.accept_keywords` lines for `media-libs/monado **` and `games-engines/fs2_open`; `USE` for Monado (`X vulkan opengl -systemd`); `emerge` lines; unpacking the GOG installer with `innoextract` into a directory outside any repository; setting "VR Resolution" to 1000; and that XRLinuxDriver is optional in Phase 0 (the glasses' button switches modes: front left on the Viture, held 2 seconds).
- [ ] **Step 4: Write `docs/checklists/0-freespace-fixed-pose.md`** in the style of `~/src/ppsspp-xr/HARDWARE-CHECKLIST.md`: numbered sections, copy-paste commands, an "Expected:" line from source, a blank for what happened, and a note that the device's answer wins. Sections, in order:
  1. Versions (`monado-service --version`, FreeSpace Open, kernel, Mesa). Blank for each.
  2. Side by side mode by button. Expected: `xrandr` shows one output at `3840x1080`.
  3. The device exists. `SBS_GLASSES_ENABLE=1 monado-cli test`. Expected: a line containing `SBS Glasses (viture-pro-xr)`.
  4. Window path. `./glasses-openxr run --display xorg-window --sbs skip -- <fs2_open> -vr`. Expected: a picture in both eyes. Menus are driven from the mirror window on the laptop screen.
  5. Eye order. In a mission, close the right eye then the left. Expected: a near cockpit strut sits further right in the left eye's view than in the right eye's. Blank: correct, swapped, or cannot tell.
  6. Depth. Blanks: does the cockpit fuse, does the distance fuse, any double image, and at what distance.
  7. Scale and field of view. Blanks: does the cockpit look life-size, too large, or too small; how much of the HUD is visible.
  8. Frame rate with "VR Resolution" 1000, from FreeSpace Open's own counter. Blank.
  9. Direct path. The same command with `--display xorg-direct`. Expected: the glasses leave the MATE desktop, the picture appears, and after quitting `xrandr --prop` shows `non-desktop: 0` and the glasses are a desktop output again. Blanks: worked or not, the service log's last 20 lines if not, and whether motion looked smoother than section 4.
  10. Crash safety. During section 9, run `pkill -TERM -f glasses-openxr` from a second terminal. Expected: the output returns. If it does not, `./glasses-openxr restore`. Blank.
  11. Reconnect. Unplug and replug the glasses, then start again. Expected: exit code 2 and the button message until the mode is switched. Blank.
  12. Zero-code XREAL test (only with the XREAL Air 2 Pro, XRLinuxDriver stopped, Monado built with hidapi). Unset `SBS_GLASSES_ENABLE`, start `monado-service` by hand with the `xorg-window` variables, and run FreeSpace Open. Blanks: did Monado find the glasses, did it switch them to 3D mode, does head turning move the view, and drift over 5 minutes.
  13. What to send back: this file filled in, `$XDG_RUNTIME_DIR/glasses-openxr/monado-service.log`, and a photo through one lens if anything looked wrong.
- [ ] **Step 5: Run the sandbox experiment and write `docs/sandbox.md`.** Build the `sbs-glasses-builder` branch in the sandbox, then try `Xvfb :99 -screen 0 3840x1080x24` with `SBS_GLASSES_ENABLE=1 XRT_COMPOSITOR_FORCE_XCB=1 monado-service`. Record exactly what happened: whether the Vulkan compositor starts on the sandbox's `dzn` driver, and the error text if it does not. This is a recorded experiment, not a gate. If the compositor starts and Step 2 produced the data, also run FreeSpace Open with `-vr` against it and save a screenshot of the 3840x1080 frame outside the repository. Its result decides whether Phase 1 gets a sandbox smoke test.
- [ ] **Step 6: Privacy grep, commit, push, and open the pull request** titled "Phase 0 setup page and hardware checklist".

### Task 8: Stop and hand over

- [ ] **Step 1: Verify every pull request's checks.** `gh pr checks` for each of the eight pull requests. Expected: all passing, or a stated reason.
- [ ] **Step 2: Report to the owner in one message:** the eight pull request links in merge order (docs, CI, device, builder, launcher part 1, launcher part 2, ebuild, Phase 0 docs), the branch the ebuild installs from, the checklist path, and what the sandbox experiment showed. Do not start Phase 1. The roadmap says what waits on checklist 0.
- [ ] **Step 3: Log the work** to the owner's Workbench, if that server is connected, per the owner's instructions (find the workstream first; ask if none or several match).

---

## Corrections made during execution

These override the task text above. They were found by the implementers and reviewers.

- **Task 2:** `XRT_INPUT_GENERIC_HAND_TRACKING_LEFT` no longer exists at the pinned Monado commit. The test uses `XRT_INPUT_HT_UNOBSTRUCTED_LEFT`.
- **Task 3:** the head keeps its default tracking origin type (`XRT_TRACKING_TYPE_NONE`). Setting `XRT_TRACKING_TYPE_OTHER` leaves an orientation only head 1.6 m below the LOCAL space.
- **Task 3:** the prober never reads a builder's `priority`. The builder wins over the USB headset builders by its position in `target_builder_list`.
- **Task 3:** with `SBS_GLASSES_ENABLE` unset and no headset attached, `monado-cli test` lists a "Simulated HMD" and exits 0. It does not print "No HMD found".
- **Task 5:** `monado-service` exits when its stdin closes, so the launcher holds a pipe open. Monado creates its socket before it creates the compositor, so the launcher also prints the end of the service log when the game exits non-zero.
- **Task 5:** the state file is written before the display is touched, and a later `run` restores a dead run's display first.
- **Task 6:** the ebuild tracks `main` of the Monado copy. It does not depend on `media-libs/openxr-loader` or offer an `onnxruntime` flag, because both packages exist only in GURU and the overlay's masters are `gentoo` alone. Games still need an OpenXR loader, installed separately from GURU.
- **Task 6:** GURU has its own `media-libs/monado-9999`, so the atom to install is `=media-libs/monado-9999::nick`.
- **Pull requests:** the owner asked for each pull request to be merged as its checks pass, so later branches are based on `main`.
