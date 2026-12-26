# OpenXR on XR glasses through Monado: design

Date: 2026-12-25. Status: approved by the owner on 2026-12-25. Nothing in this document has been
built or run.
Every claim marked "read" was read from source at the commit named in "Sources". Every claim
marked "unverified" is a guess to be settled on hardware.

## 1. Intent

Play two games in head-tracked stereo on XR glasses that are, to the computer, a plain
DisplayPort monitor with an IMU:

- FreeSpace 2, through FreeSpace Open, which already has a desktop OpenXR mode (`-vr`).
- Descent 1, through DXX-Reality, a Quest-only VR remaster that must be ported to desktop OpenXR.

The shared piece is an OpenXR runtime that presents the glasses as a headset. That runtime is
Monado with one new driver. FreeSpace Open then needs no changes, and DXX-Reality becomes an
ordinary desktop OpenXR client.

This is a personal project first and publishable later. The later audience is Steam Deck owners,
so choices should survive packaging for the Deck.

## 2. Goals, non-goals, and anti-goals

Goals:

- A Monado driver that declares a 3840x1080 side by side display with no lens distortion, reports
  the glasses' real per-eye field of view, and takes 3DoF head pose from XRLinuxDriver.
- FreeSpace Open `-vr` in correct stereo on the Viture Pro XR, first with a fixed pose, then
  tracked.
- The same on a Steam Deck in Game Mode, for both games.
- DXX-Reality on Linux as a desktop OpenXR client, flown with a gamepad, with the Quest build
  left working.
- XREAL Air 2 Pro as a second device.
- Work delivered as small pull requests that are opened and not merged. Each hardware milestone
  ends with a checklist the owner runs on the glasses.

Non-goals:

- 6DoF, hand tracking, or VR controllers.
- Wayland desktops other than gamescope.
- Patching FreeSpace Open. If its HUD needs changes for a narrow field of view, that is a later,
  separate decision.
- A Gentoo package for XRLinuxDriver. It is run from its release tarball.
- An in-process fake runtime (the "shim"). It is the fallback for DXX-Reality only if Monado
  cannot present in Deck Game Mode.

Anti-goals:

- Any game data in any repository, including shareware.
- Changes to DXX-Reality that make re-applying the port onto a new upstream snapshot painful.
  Upstream publishes single squashed commits.
- X11-only assumptions in the driver or in DXX-Reality's Linux code. Display setup is the
  launcher's job and is pluggable.
- Copying XRLinuxDriver source or headers. Its layout facts are re-expressed in new code.

## 3. Constraints

- Glasses: Viture Pro XR (primary) and XREAL Air 2 Pro. Both are 3DoF. In side by side mode each
  offers exactly one mode, 3840x1080 at 60 Hz (read: xrdome `docs/hardware/`). The Viture returns
  to 1920x1080 after every reconnect.
- Machines: a ThinkPad with an AMD integrated GPU, Gentoo, OpenRC, MATE on Xorg. A desktop with
  an NVIDIA RTX 5070 Ti. A Steam Deck (SteamOS, Game Mode under gamescope, with the XR Gaming
  Decky plugin).
- No systemd on the Gentoo machines.
- Input is a standard gamepad through SDL. No VR controllers exist.
- Smoke tests run in the assistant's sandbox (Gentoo under WSL2, GLES through D3D12, Vulkan only
  through `dzn`). Whether Monado's compositor runs there is unverified. Anything needing the
  glasses goes on a hardware checklist.
- XRLinuxDriver owns the glasses' USB interfaces while it runs. Monado's own XREAL driver reads
  the IMU over HID itself (read: `xreal_air_hmd.c:606`), so the two cannot run together.

## 4. Approaches considered

| | A. Monado plus a new driver | B. In-process shim | C. New backend interface |
|---|---|---|---|
| What it is | The glasses become a Monado headset. Games are normal OpenXR clients. | A library named `libopenxr_loader.so` that implements the 48 OpenXR functions DXX-Reality uses and composites in the game's GL context. | Replace DXX-Reality's OpenXR calls with a new interface and write a Linux implementation. |
| Serves FreeSpace Open | Yes | No | No |
| New code | Driver, launcher, DXX-Reality gamepad layer | Runtime surface, compositor for five layers, pacing, prediction, gamepad layer | Same as B, plus rewriting about 60 call sites |
| Head-turn latency at 60 Hz (arithmetic, unmeasured) | About 15 ms with Monado's timewarp | About 30 ms unless timewarp is also written | Same as B |
| Edits to `dqvr.cpp` | About 8 hunks | About 7 hunks | Dozens |
| Deck Game Mode | Unproven | Should work | Should work |

Chosen: A. The owner picked it on 2026-12-25. Reasons: FreeSpace Open needs a runtime
regardless, and Monado already provides pose prediction (`m_relation_history`), rotation-only
timewarp, and quad layer compositing. B stays available because DXX-Reality only ever sees
`xrGetInstanceProcAddr` (read: `dqvr.cpp:1495`), so the port is the same code under either
runtime. C has no advantage over B.

## 5. Parts

### 5.1 Monado driver `sbs_glasses`

Home: a copy of Monado on GitHub with a driver branch. License BSL-1.0 with SPDX headers, as
Monado requires. Written against Monado's own math helpers, so no xrdome code is copied in.
Aimed at a merge request to Monado once it passes its hardware checklist.

Monado loads no external drivers. Drivers are compiled in through `target_builder_list`
(read: `src/xrt/targets/common/target_lists.c:114`), so the driver needs a builder and a CMake
option, following `target_builder_simulated.c`.

Templates (read): `src/xrt/drivers/sample/sample_hmd.c` (268 lines) for the device, and
`src/xrt/drivers/rokid/rokid.c` for a side by side glasses display with no distortion.

Activation. No USB probing, because XRLinuxDriver owns the device. The builder is enabled by an
environment variable, as the simulated driver is (`SIMULATED_ENABLE`). All settings below are
environment variables read once at start, in Monado's `DEBUG_GET_ONCE_*` style.

| Variable | Default | Meaning |
|---|---|---|
| `SBS_GLASSES_ENABLE` | false | Enable the builder |
| `SBS_GLASSES_DEVICE` | `viture-pro-xr` | Preset: `viture-pro-xr` (43 degrees diagonal), `xreal-air-2-pro` (45), or `custom` |
| `SBS_GLASSES_FOV_DIAG_DEG` | from preset | Override the diagonal field of view |
| `SBS_GLASSES_WIDTH`, `_HEIGHT`, `_REFRESH_HZ` | 3840, 1080, 60 | The whole side by side screen |
| `SBS_GLASSES_POSE` | `fixed` | `fixed`, `opentrack-udp`, or `xrlinuxdriver-shm` |
| `SBS_GLASSES_UDP_PORT` | 4242 | Loopback port for `opentrack-udp` |
| `SBS_GLASSES_TUNE_FILE` | `$XDG_RUNTIME_DIR/sbs-glasses/tune` | Live tuning and recenter file (5.1.4) |

#### 5.1.1 Display

- One screen of 3840x1080. Two views of 1920x1080, the left at x 0 and the right at x 1920.
- `u_distortion_mesh_set_none`. Blend mode opaque. Nominal frame interval from the refresh rate.
- Per-eye field of view is symmetric, from the diagonal and the 16:9 eye aspect:
  `tan_h = tan(diag / 2) * a / sqrt(a * a + 1)`, `tan_v = tan(diag / 2) / sqrt(a * a + 1)`,
  with `a = 16 / 9`. For 43 degrees this gives about 37.9 by 21.9 degrees.
- The preset values come from XRLinuxDriver's device table (read: `viture.c`, `xreal.c`). That
  they are diagonal is assumed (unverified). Monado's own XREAL driver uses 46 (read).
- Eye separation is not the driver's by default. Monado passes a default eye relation built from
  `OXR_DEBUG_IPD_MM`, default 63 (read: `oxr_session.c:62`). The driver uses it unless the tune
  file sets `ipd_mm`, in which case the driver substitutes its own.
- `orientation_tracking` true, `position_tracking` false. Head position is always zero.

#### 5.1.2 Pose sources

One small interface inside the driver, modelled on xrdome's `xrd_pose_source`: open, latest
(non-blocking), and close. One reader thread per source pushes samples into
`m_relation_history` with a `CLOCK_MONOTONIC` receive time and an angular velocity taken from
the difference between consecutive samples. `get_tracked_pose` answers from the history, which
interpolates or predicts to the requested time (read: `m_relation_history.hpp:226-258`).

- `fixed`: identity orientation, pushed once. This is all Phase 0 needs.
- `opentrack-udp`: bind 127.0.0.1 only. Accept a packet of 48 bytes or more: six little-endian
  doubles (x, y, z, yaw, pitch, roll, degrees). Driver 2.11.9 sent 52 bytes with a trailing
  frame number, 2.12.1 and later send 48 (read: `opentrack_source.c:153-168` at v2.12.2 and at
  v2.11.9). Position is ignored. Euler to quaternion: the driver's angles are ZYX in a
  north-west-up frame, positive yaw left and positive pitch down. In OpenXR axes that is
  `Ry(yaw) * Rx(-pitch) * Rz(-roll)`. xrdome measured this mapping on the Viture with driver
  2.11.9. Euler input is ambiguous near 90 degrees of head pitch.
- `xrlinuxdriver-shm`: attach read-only to the SysV segment keyed by
  `ftok("/tmp/shader_runtime_pose_orientation", 0)`, 16 floats. Rows 0 to 2 are quaternions
  (x, y, z, w) now, one step ago, and two steps ago. Row 3 holds their three device timestamps
  in milliseconds (read: `buffer.c:131-145`). Convert north-west-up to OpenXR axes as
  `(-qy, qz, -qx, qw)` (derived here, not read, and to be unit tested against the Euler path).
  The reader does not take the driver's mutex. It reads twice and accepts a sample only when
  both reads match, the quaternions are unit length, and the timestamps increase. This
  interface is unversioned and internal to XRLinuxDriver, so every check failure means "no
  sample", never a crash. Polled at about 500 Hz.

Both sources carry the same pose: reference-relative, with no look-ahead applied. The driver
publishes its look-ahead only as parameters for its own shader (read: `virtual_display.c:86`).
Prediction is therefore entirely Monado's.

Staleness: if no sample arrives for 250 ms, hold the last orientation with zero velocity and
log once. Prediction horizon is clamped to 50 ms.

Which source where: UDP on the Gentoo machines. Shared memory on the Deck, because the Decky
plugin never leaves OpenTrack output enabled, while shared memory is written in every mode
(read: `outputs.c:444-556`, `xrdriveripc.py:257-259`).

#### 5.1.3 Recenter

The driver keeps its own reference orientation, as xrdome's tracker does:
`view = conj(reference) * raw`. The first sample sets the reference. A recenter request sets it
again to the current raw orientation (a full recenter, not yaw only). xrdome found yaw-only
recenter keeps any head tilt present at start, which is wrong for a cockpit.

A request is a `recenter` line appended to the tune file. The launcher's `recenter` command
writes it, and DXX-Reality's gamepad layer writes it on a button chord. After a recenter the
driver does not signal the application. DXX-Reality's own "seat" logic is unaffected because
head position never changes.

#### 5.1.4 Live tuning

The reader thread re-reads the tune file when its modification time changes. Keys:

| Key | Default | Effect |
|---|---|---|
| `fov_scale` | 1.0 | Multiplies the reported tangents. Above 1 shows a wider, minified view |
| `ipd_mm` | unset | Overrides the eye separation |
| `gain` | 1.0 | Multiplies head rotation angle about its axis, to pair with `fov_scale` |
| `predict_ms` | 0 | Added to every requested pose time |
| `recenter` | | One-shot, see 5.1.3 |

Whether applications and Monado's compositor follow a field of view that changes mid-session is
unverified. If they do not, `fov_scale` takes effect at the next start and the rest stay live.

### 5.2 Launcher and project home (this repository)

License GPL-2.0-or-later. Python 3.11 or later, standard library only, modelled on azahar-xr,
which already implements the XRLinuxDriver state and control protocol, output detection by
size, and the "press the glasses' button" fallback. Holds the hardware checklists, the OpenRC
pieces, and the docs. Ebuilds go in the owner's overlay, not here.

Command: `glasses-openxr run [options] -- <game command>`, plus `recenter` and `tune`.

`run` does, in order, and undoes in reverse on exit:

1. Driver check. Confirm XRLinuxDriver is alive from `/dev/shm/xr_driver_state` (heartbeat
   within 5 seconds). On the Gentoo machines, make sure `~/.config/xr_driver/config.ini` has
   `disabled=false`, `output_mode=external_only`, and `external_mode=opentrack`, changing only
   those keys. With `--pose shm` (the Deck), change nothing.
2. Side by side mode. If no output is at 3840x1080, write `sbs_mode=enable` to
   `/dev/shm/xr_driver_control` in place and poll for up to 8 seconds. If that fails, ask for
   the glasses' button and wait up to a minute. On the Viture with driver 2.11.9 the request
   hung the driver in 3 of 4 tries (xrdome `docs/STATUS.md`), so `--sbs button` skips the
   request.
3. Display backend, chosen by `--display` or detected:
   - `xorg-direct`: set the RandR `non-desktop` property to 1 on the glasses' output so Monado's
     `direct_randr` target takes it with real display timing. AMD only. The output leaves the
     desktop while the game runs.
   - `xorg-window`: `XRT_COMPOSITOR_FORCE_XCB=1`, `XRT_COMPOSITOR_XCB_FULLSCREEN=1`, and
     `XRT_COMPOSITOR_XCB_DISPLAY=<index>`. Fake timing. The fallback, and the NVIDIA path.
   - `gamescope`: no mode setting at all. Detected by `XDG_CURRENT_DESKTOP=gamescope`.
   - `none`: for tests.
4. Runtime. Service mode: start `monado-service` with the driver's variables and
   `XRT_COMPOSITOR_SCALE_PERCENTAGE=100` (the default is 140, read: `comp_settings.c:35`), wait
   for `$XDG_RUNTIME_DIR/monado_comp_ipc`, and set `XR_RUNTIME_JSON` for the game. In-process
   mode (`--runtime inprocess`, the Deck): only set `XR_RUNTIME_JSON` to a Monado built with
   `XRT_FEATURE_SERVICE` off, and export the same variables to the game.
5. Run the game command and wait for it.

`tune` is a terminal screen: arrow keys change `fov_scale`, `ipd_mm`, `gain`, and `predict_ms`
and rewrite the tune file. `s` saves them per device to `~/.config/glasses-openxr/config.ini`,
which `run` loads at start.

OpenRC: an OpenRC user service script for XRLinuxDriver
(`LD_LIBRARY_PATH=<lib dir> <bin dir>/xrDriver`), with an XDG autostart entry as the
alternative, and a setup page based on xrdome's `docs/setup.md`. `monado-service` is started by
the launcher, not as a service. Monado's systemd socket activation is optional (read).

### 5.3 FreeSpace Open (unmodified)

- Version 26.2.0 from GURU (`games-engines/fs2_open`), OpenGL renderer on X11.
  `SDL_VIDEO_DRIVER=x11` is required: Wayland is a hard error with OpenGL (read:
  `gropenglopenxr.cpp:142`).
- Uses `XR_KHR_opengl_enable` with the Xlib binding, one projection layer, LOCAL space, no
  action sets, and the per-eye pose offset at world scale 1.0 (read).
- Set its "VR Resolution" option to 1000. The default renders about 4444x2500 per eye.
- At 26.2.0 the HUD is drawn at half size in screen space, about 19.5 by 11 degrees on these
  glasses, with known alignment bugs fixed only on master (PR #8058). Menus are a world-fixed
  quad of about 83 by 53 degrees, of which the glasses show about 39 percent per axis. For
  Phase 0, menus are driven from the mirror window on the laptop screen.
- There is no recenter control at 26.2.0. The launcher's `recenter` is the recenter.

### 5.4 DXX-Reality port (starts only after the driver gate in section 6)

Home: a fork of `spreadfirestudio/dxx-reality`. Licenses unchanged (GPLv3 with DXX-Rebirth's
exception, plus the Parallax non-commercial license).

Shape: a desktop OpenXR client that keeps its GLES 3 renderer. New files live in a new
`linux/` directory. Existing files get the fewest possible hunks, each behind
`#if defined(__ANDROID__)` or its negation.

Build:

- Rebirth with SCons, as the Quest build does: `d1x=1 d2x=0 sdl2=1 opengles=1
  opengles_lib=GLESv2 egl_lib=EGL sdlimage=1 sdlmixer=1 use_tracker=0` and
  `CPPFLAGS=-DDXX_DESCENTQUEST=1`. (Mesa's `libGLESv2` carries the ES 3 entry points. There is
  no `libGLESv3` on Linux.) `dqvr` and `dqgl` stay CMake static libraries. A
  `linux/build.sh` sits beside `quest/scripts/build-native.sh` and does not touch it.
- System libraries on Gentoo: `media-libs/libsdl2`, `media-libs/sdl2-mixer`,
  `media-libs/sdl2-image`, `dev-games/physfs`, `media-sound/fluidsynth`, `media-libs/mesa`,
  `media-libs/libglvnd`, `dev-build/scons`, and `media-libs/openxr-loader` from GURU. The game
  needs gnu++23.
- Steam Audio is optional at run time (`dlopen` of `libphonon.so`, read: `dqaudio.cpp:132`).
  Valve ships a prebuilt linux-x64 library, Apache-2.0. Absent, Rebirth's own panning is used.

Edits to existing files (read, with line numbers at v1.0.0):

| Where | Change |
|---|---|
| `dqvr.cpp:8-18` | Guard `XR_USE_PLATFORM_ANDROID`, `jni.h`, and `android/log.h`. On Linux define `XR_USE_PLATFORM_EGL` and log to stderr |
| `dqvr.cpp:3196-3208` | Disable the constructor that redirects stdout and stderr into a pipe |
| `dqvr.cpp:1512`, `2620-2631` | Skip `xrInitializeLoaderKHR` and the JNI lookups |
| `dqvr.cpp:1544-1589` | Require `XR_KHR_opengl_es_enable` and `XR_MNDX_egl_enable` instead of the Android instance extension, and drop the Android create-info |
| `dqvr.cpp:1624-1633` | Use `XrGraphicsBindingEGLMNDX` (get-proc-address, display, config, context) |
| `dqvr.cpp:1497` | Load `libopenxr_loader.so.1` |
| `dqvr.cpp:1600` | After `load_functions(vr.instance)`, call `dqlinux_override_input()` (below) |
| `gr.cpp` near 830 | Set `SDL_HINT_VIDEO_X11_FORCE_EGL` before the window is created, because the engine keys on `eglGetCurrentContext()` throughout |

Gamepad. Flight controls do not go through SDL. They go through OpenXR action state into
`dqvr_input_t` (read: `kconfig.cpp:1862`, `dqvr.cpp:2993`). Monado has no gamepad device (read:
no driver creates one). So `linux/dqlinux_input.cpp` replaces these entries of the function
table with versions answered from `SDL_GameController`: `xrSyncActions`,
`xrGetActionStateFloat`, `xrGetActionStateBoolean`, `xrGetActionStateVector2f`,
`xrGetActionStatePose`, `xrLocateSpace` for the two aim spaces, and `xrApplyHapticFeedback`.
Everything else still goes to Monado. Mapping:

| Touch action | Gamepad |
|---|---|
| Left and right thumbstick, and their clicks | Left and right stick, L3 and R3 |
| Left and right trigger | Left and right trigger |
| Left and right grip | Left and right shoulder |
| A, B, X, Y | A, B, X, Y |
| Menu | Start |
| Haptic left and right | `SDL_GameControllerRumble` low and high frequency motors |
| Recenter (new) | Back held with Start: append `recenter` to the tune file |

Menus that need the pointer ray (the on-screen keyboard and the weapon-order lists, read:
`dqmenu.cpp`). The aim pose is answered with the head pose, so the ray is where you look, and
the right trigger clicks. A physical keyboard should also type names (inferred, unverified).

Android glue replaced:

| Android | Linux |
|---|---|
| `DescentActivity` sets `D1X_REBIRTH_HOME` and passes `-hogdir` | A wrapper script sets `D1X_REBIRTH_HOME` to `${XDG_DATA_HOME:-~/.local/share}/dxx-reality/` (trailing slash required, read: `dqvr.cpp:383`) and passes the same arguments |
| `Shareware.java` | `linux/fetch-shareware.sh` with the same two URLs and the same SHA-256 values |
| `MissingFilesActivity` | A message on stderr and exit code 2 |
| APK assets (`asset:cockpit/...glb`, the sound font) | The cockpit override path that already exists: `cockpit.glb` in `$D1X_REBIRTH_HOME` (read: `dqcockpit3d_load.inc`), placed by the wrapper. The sound font found through a base path set by the wrapper |
| logcat | stderr |

Things that degrade, and the answer for each:

- Head position is always zero. Cockpit lean is gone. The seat settles at the origin on its
  own. Nothing else reads head position.
- Field of view. Menus are a 2.0 by 1.5 m panel at 2.2 m, about 49 by 38 degrees (read:
  `dqvr.cpp:755`), larger than the 38 by 22 degree view. The cockpit was authored for about
  100 degrees. First answer: `fov_scale` and `gain` from 5.1.4, tuned on the glasses with
  `tune`, together with the existing `dashboard_distance`, `cockpit_eye_height`, and
  `cockpit_eye_forward` settings in `dxx-reality.ini`. If that is not enough, panel size
  becomes a Linux-only setting. That is a later decision.
- Anti-aliasing needs `GL_EXT_multisampled_render_to_texture`. Where it is missing the game
  runs without it. A renderbuffer fallback is optional later work.
- Optional Quest extensions (refresh rate, foveation, performance metrics, layer settings) are
  already checked at run time and will be absent.

### 5.5 Steam Deck

Read from source, untested:

- gamescope has no DRM leasing. Monado can only present as a fullscreen X11 window.
- gamescope shows only windows that carry the game's Steam app ID, taken from the process
  tree. The runtime must therefore start inside the game's Steam launch command. In-process
  Monado satisfies this by construction.
- Among windows with the same app ID the most recently mapped wins. FreeSpace Open's mirror
  window competes with Monado's window.
- The game gets a 3840x1080 surface only when the shortcut's resolution is set to Native.
  azahar-xr confirmed unscaled side by side output in Game Mode on 2026-12-24.
- Non-Steam shortcuts run outside the Steam Linux Runtime unless a compatibility tool is
  forced.
- The plugin bundles driver 2.11.9. Its "Disable gamescope integration" toggle should be on,
  or gamescope keeps a ReShade effect loaded and always composites.

Packaging target: build in the Steam Linux Runtime SDK with `gcc-14` and bundle PhysFS,
FluidSynth, the OpenXR loader, and the in-process Monado runtime. The sniper runtime's SDL2 is
sdl2-compat on SDL3. Choosing between sniper and steamrt4 is left to the packaging phase.

If Monado cannot be made the visible window in Game Mode, FreeSpace Open on the Deck is
Desktop Mode only, and DXX-Reality falls back to approach B for the Deck.

Phase 2 delivery (the assistant's calls, not the owner's decisions):

- FreeSpace Open on the Deck is the official 26.2.0 AppImage added as a non-Steam shortcut. Its
  OpenXR support is on by default and its loader is vendored (read: `CMakeLists.txt:159-164`).
  The owner copies the retail data over.
- Monado for the Deck is the in-process build, made in the Steam Linux Runtime sniper SDK
  container with its dependencies bundled, and published as a build artifact of the Monado
  copy. The launcher and that runtime are the only new binaries on the Deck.
- Everything on the Deck goes through the owner's checklist. If the owner later gives the
  assistant SSH access to the Deck, steps that do not need the glasses (does the runtime load,
  does the shared-memory attach work) may move out of the checklist.

### 5.6 Repositories and pull requests (the assistant's proposal)

| Repository | What | Visibility | When |
|---|---|---|---|
| `SDNick484/monado` | A copy of Monado's `main` with the driver on a branch. A plain push, since Monado's upstream is on GitLab | Public | Before Phase 0 |
| `SDNick484/glasses-openxr` | This repository: launcher, checklists, OpenRC pieces, docs | Public | Before Phase 0 |
| `SDNick484/dxx-reality` | A GitHub fork of `spreadfirestudio/dxx-reality`, public by construction | Public | At the gate |

- The assistant creates each one only after the owner says so at that moment. Approval of this
  document settles the names and visibility, not the act of creating.
- Every pull request targets the owner's own repository. None is ever opened against
  `spreadfirestudio/dxx-reality` or Monado upstream. Upstreaming the driver is a later step the
  owner takes.
- Pull requests are opened and never merged by the assistant. A pull request that depends on an
  unmerged one is based on that one's branch, and says so.

## 6. Phases and gates

Each phase is a handful of small pull requests and ends with a hardware checklist in
`docs/checklists/`, in the style of ppsspp-xr's: numbered steps, copy-paste commands, an
"Expected:" line, and blanks to fill in.

| Phase | Result | Checklist decides |
|---|---|---|
| 0 | FreeSpace Open `-vr` in stereo on the Viture, fixed pose. Driver skeleton, builder, minimal launcher, Monado ebuild | Eye order, fusable depth, `xorg-direct` versus `xorg-window`, frame rate on the integrated GPU. Also the zero-code test: Monado's own XREAL driver with FreeSpace Open, XRLinuxDriver stopped |
| 1 | Tracking: UDP source, prediction, recenter, staleness | Axis signs, drift, latency by eye, timewarp on and off |
| 2 | Steam Deck Game Mode with FreeSpace Open: in-process Monado, shared-memory source | Whether Monado's window is the one shown. Decides the fate of approach B |
| 3 | Tuning: tune file, `tune` screen, XREAL preset | Preferred `fov_scale`, `gain`, and IPD per device |
| Gate | See "How the phases run" below | DXX-Reality work may start |
| 4 | DXX-Reality builds on Linux and shows stereo through Monado with a fixed pose and shareware data | Cockpit and menu legibility |
| 5 | Gamepad flight, menus, gaze pointer, rumble, recenter chord | Playable from launch to level 1 |
| 6 | Audio, assets, shareware fetch, wrapper | |
| 7 | Deck build and packaging | |

How the phases run (the assistant's calls):

- Work stops after Phase 0 until the owner has run checklist 0. Its result (eye order, and
  `xorg-direct` versus `xorg-window`) shapes everything after it.
- After checklist 0, Phases 1 to 3 may be written as a stack of pull requests without waiting
  for each other. Each checklist names the exact branch to install from, and the Monado ebuild
  takes the branch as a variable.
- The gate is: checklists 0, 1, and 3 pass on the ThinkPad with the Viture, and checklist 2 has
  a recorded result. A negative result on the Deck does not hold the gate. It is reported to
  the owner before any Deck packaging work, because it changes Phase 7.
- The NVIDIA desktop is out of scope for now (owner, 2026-12-25). It runs Windows with Gentoo
  under WSL2, and Monado cannot drive the glasses from there. The targets are the ThinkPad and
  the Steam Deck.
- The XREAL Air 2 Pro preset is inside Phase 3 but its checklist items do not hold the gate.

## 7. Testing

- Driver: unit tests in Monado's `tests/` (packet parsing at 48 and 52 bytes, both axis
  conversions agreeing with each other, recenter math, staleness, the shared-memory validity
  checks against a fake segment).
- Launcher: `unittest` with a fake XRLinuxDriver state and control directory and a fake
  `xrandr`, as azahar-xr and xrdome do. xrdome's `tools/ot_sweep.py` sends synthetic poses.
- Sandbox smoke: Monado plus `hello_xr` or FreeSpace Open under Xvfb with the `fixed` source,
  capturing the side by side frame. Only if Monado's compositor runs on `dzn` (unverified). If
  not, this smoke test moves to the hardware checklist and the sandbox keeps the unit tests.
- DXX-Reality: a Linux build in CI, and the existing Quest workflow left untouched.

## 8. Licensing notes

- Driver: BSL-1.0. Launcher: GPL-2.0-or-later.
- DXX-Reality fork: GPLv3 with DXX-Rebirth's exception and the Parallax license, which forbids
  revenue. Upstream's license does not cover the DXX-Reality name or logo, so published builds
  need their own. The cockpit model carries no stated license. Ask upstream's author before
  publishing builds that include it.
- XRLinuxDriver is GPLv3 and bundles closed Viture libraries. This project talks to it only as
  a separate process, over UDP or shared memory.
- FluidSynth is LGPL and is linked dynamically on Gentoo. Bundling it for the Deck must keep it
  a shared library.
- Steam Audio's third-party notices have not been reviewed.

## 9. Unverified, to be settled on hardware

1. That the driver's field of view figures are diagonal.
2. That `xrandr --set non-desktop 1` on the AMD laptop hands the glasses to Monado's direct
   mode, and that the output returns cleanly afterwards.
3. Monado's GL to Vulkan image sharing on the NVIDIA driver for GLES clients.
4. All latency figures. No motion-to-photon measurement exists.
5. The `(-qy, qz, -qx, qw)` conversion, and that both pose sources agree.
6. Whether a mid-session field of view change is followed.
7. Monado as the visible window in Deck Game Mode.
8. EGL and GLES 3 under the Deck's Xwayland, and rumble through Steam's virtual gamepad.
9. Whether XRLinuxDriver 2.12.2 still hangs on the Viture side by side request.
10. Monado's compositor in the sandbox.
11. pressure-vessel's OpenXR import option. Its primary documentation could not be read.

## 10. Left to the builder

- File layout inside the driver, and whether to use `u_device_setup_split_side_by_side` or set
  the view fields directly.
- The angular velocity filter, if raw differences prove noisy.
- Launcher argument names beyond those given, and its output-detection details.
- How `linux/build.sh` drives CMake and SCons, and CI layout.
- The Monado ebuild's form (live ebuild on the fork's branch, or GURU's ebuild plus a patch).

## Sources

- DXX-Reality `a5f3cee` (v1.0.0). XRLinuxDriver `0ce9512` (v2.12.2) and v2.11.9.
- Monado `7016022` (2026-12-22). FreeSpace Open `2b57379` (26.2.0) and master `dadf7b8`.
- gamescope `7b1e43e`. decky-XRGaming `cdd6a9a` (v1.6.2). xrdome `fe9a1ba`.
