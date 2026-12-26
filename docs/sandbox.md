# Sandbox: testing without glasses

Question: can Monado's compositor and the launcher run in a virtual X server, so that some of this
can be tested without the glasses and without a GPU?

Answer, tried on 2026-12-25 in WSL2: **the driver and the launcher's start and cleanup, yes. The
compositor, no.** The only Vulkan driver there is Mesa's `dzn` (Mesa 26.3.1), which lacks three
extensions that Monado requires. No frame was drawn.

## What was run

`Xvfb` with one 3840x1080 screen, and a private runtime directory. Monado was built from the driver
branch (`v25.1.0-1360-g3ded26c4f`), and `$BUILD` is its build directory.

```
Xvfb :99 -screen 0 3840x1080x24 &
export DISPLAY=:99 XDG_RUNTIME_DIR=<an empty directory with mode 700>
xrandr --query
```

`xrandr` lists an output called `screen`, `connected 3840x1080+0+0`, so the launcher accepts it as
glasses.

### Monado by itself

```
SBS_GLASSES_ENABLE=1 XRT_COMPOSITOR_FORCE_XCB=1 XRT_COMPOSITOR_LOG=debug \
    $BUILD/src/xrt/targets/service/monado-service
```

Its standard input has to stay open, because the service exits when it closes. The socket appeared
within 0.2 seconds, and the service chose `SBS Glasses (viture-pro-xr)`. Then (addresses and
paths shortened):

```
ERROR [vk_check_required_extensions] Missing required instance extensions:
	VK_KHR_external_fence_capabilities
	VK_KHR_external_memory_capabilities
	VK_KHR_external_semaphore_capabilities
ERROR [comp_main_create_system_compositor] Failed to init compositor
monado-service: os_threading.h:140: os_mutex_destroy: Assertion `om->initialized' failed.
```

It aborted (exit code 134) and left its socket and `monado.pid` behind. The assertion is a second
fault, in the cleanup after the first.

### Through the launcher

```
./glasses-openxr run --display xorg-window --sbs skip \
    --monado-service $BUILD/src/xrt/targets/service/monado-service \
    --runtime-json $BUILD/openxr_monado-dev.json -- <command>
```

| Command | Result |
|---|---|
| `true` | exit 0, with no warning, although the service aborted |
| `sh -c 'sleep 5; exit 0'` | exit 0, with no warning. `XR_RUNTIME_JSON` was set for the command |
| `sh -c 'sleep 5; exit 1'` | exit 3, `the OpenXR runtime failed to start`, with the end of the log |
| the same, with `XRT_COMPOSITOR_NULL=1` | exit 3. The null compositor needs the same extensions |
| `sh -c '...; exit 1'` with a stale socket present | Monado removed the socket. One run gave exit 1 with the end of the log, and a repeat gave exit 3 |

After every run no Monado process was left, and the launcher had removed its state file.

## What it means

- The socket appears **before** the compositor starts. If the compositor then fails, it is a race:
  the launcher either sees it (exit 3) or starts the game (the game's own exit code).
- In the second case the launcher shows the log only if the game fails. A game that falls back to a
  flat picture and exits with 0 hides the failure, so look at the end of `monado-service.log`.
- There can be no picture test on `dzn`. Mesa's software driver, `lavapipe`
  (`VIDEO_CARDS="lavapipe"`), may have the extensions. That has not been tried.

## Not tested

- FreeSpace Open: there is no game data on that machine, and it needs the compositor.
- Any OpenXR client: none was installed, and it needs the compositor.
- The Monado window: its place, its size, and its focus.
- A clean stop of a healthy service by the launcher, since the service always aborted first.
- `xorg-direct`, which needs a real output.
