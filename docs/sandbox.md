# Sandbox: testing without glasses

Question: can Monado's compositor and the launcher run in a virtual X server, so that some of this
can be tested without the glasses and without a GPU?

Answer, tried on 2026-12-25 and 2026-12-26 in WSL2: **the driver and the launcher's start, checks,
and cleanup, yes. The compositor, no.** The only Vulkan driver there is Mesa's `dzn` (Mesa 26.3.1),
which lacks three extensions that Monado requires. No frame was drawn.

## What was run

`Xvfb` with one 3840x1080 screen, and a private runtime directory. Monado was built from the driver
branch (`v25.1.0-1360-g3ded26c4f`), and `$BUILD` is its build directory.

```
Xvfb :99 -screen 0 3840x1080x24 -noreset &
export DISPLAY=:99 XDG_RUNTIME_DIR=<an empty directory with mode 700>
xrandr --query
```

`xrandr` lists an output called `screen`, `connected 3840x1080+0+0`, so the launcher accepts it as
glasses. Without `-noreset`, the server forgets the `non-desktop` mark when `xrandr` exits.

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

Run again on 2026-12-26, after the launcher learned to watch the service.

```
./glasses-openxr run --display xorg-window --sbs skip \
    --monado-service $BUILD/src/xrt/targets/service/monado-service \
    --runtime-json $BUILD/openxr_monado-dev.json -- <command>
```

| Command | Before (2026-12-25) | Now |
|---|---|---|
| `true` | exit 0, with no warning, although the service aborted | exit 3, with the end of the log |
| `sh -c 'sleep 5; exit 0'` | exit 0, with no warning | exit 3, with the end of the log |
| `sh -c 'sleep 5; exit 1'` | exit 3, with the end of the log | the same |
| `sh -c 'sleep 5; exit 0'`, with `XRT_COMPOSITOR_NULL=1` | exit 3. The null compositor needs the same extensions | the same |
| `sh -c 'sleep 5; exit 1'`, with a stale socket present | exit 1 or exit 3 | exit 3, twice |
| `sh -c 'sleep 5; exit 0'`, with `--display xorg-direct` | not tried | exit 3, with the end of the log |

In every run now, the launcher stopped after about 0.2 seconds and never started the command. It said
`the OpenXR runtime failed to start:` and then one of these, depending on which it saw first:

```
monado-service logged "Failed to init compositor"
monado-service exited with code 134
```

After every run no Monado process was left, the launcher had removed its state file, and the output
was as before. The log of each earlier run in the same directory was kept as `.1`, `.2`, and so on.

### The direct path's display steps

`Xvfb` has the `non-desktop` property, so `xorg-direct` was run with a stand-in for the service that
only creates the socket:

| Moment | `xrandr` says |
|---|---|
| before | `screen connected 3840x1080+0+0`, `non-desktop: 0` |
| while the command runs | `screen disconnected 3840x1080+0+0`, `non-desktop: 1` |
| after it ends | `screen connected 3840x1080+0+0`, `non-desktop: 0` |
| after the launcher is killed with SIGKILL | `screen disconnected 3840x1080+0+0`, `non-desktop: 1` |
| after `glasses-openxr restore` | `screen connected 3840x1080+0+0`, `non-desktop: 0` |

With the real service, `XRT_COMPOSITOR_FORCE_RANDR=1` selected Monado's direct target, which found
the output. Without an output marked `non-desktop`, it said `No non-desktop output available.` and
`Failed to init compositor`, and opened no window.

## What it means

- The socket appears **before** the compositor starts, so it does not mean that Monado works. The
  launcher therefore watches the service and its log for one second more before it starts the game,
  and then for as long as the game runs.
- A runtime that fails gives exit 3 and the end of the log, whatever the game does.
- Monado's log lines reach the file at once. They go to standard error, which is not buffered, and
  the last ones were in the file even though the service aborted.
- The X server lists an output that is marked `non-desktop` as `disconnected`. The launcher does not
  take that word to mean unplugged.
- There can be no picture test on `dzn`. Mesa's software driver, `lavapipe`
  (`VIDEO_CARDS="lavapipe"`), may have the extensions. That has not been tried.

## Not tested

- FreeSpace Open: there is no game data on that machine, and it needs the compositor.
- Any OpenXR client: none was installed, and it needs the compositor. So the launcher's
  `the game connected to the OpenXR runtime` has been seen only with a stand-in for the service.
- A runtime that fails while the game runs: only with a stand-in too.
- The Monado window: its place, its size, and its focus.
- A clean stop of a healthy service by the launcher, since the service always aborted first.
- `xorg-direct` beyond the steps above: a real output, Monado taking it, and the X server giving it
  back afterwards.
