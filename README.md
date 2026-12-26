# glasses-openxr

Run OpenXR games on side by side XR glasses on Linux, with head tracking from XRLinuxDriver.

Glasses such as the VITURE Pro XR are, to the computer, a 3840x1080 monitor: the left half goes to
the left eye and the right half to the right eye. This project makes them look like a VR headset to
OpenXR games. It has two parts:

- A driver, `sbs_glasses`, in [a copy of Monado](https://github.com/SDNick484/monado), the open
  source OpenXR runtime.
- The launcher in this repository, `glasses-openxr`. It finds the glasses, starts Monado on them,
  runs the game, and puts the display back afterwards.

## Status

Early development, Phase 0: a fixed head pose, **with no head tracking yet**. Nothing has been
tried on glasses.

| | State |
|---|---|
| Finding the glasses, side by side checks, display backends, runtime checks, state file, and cleanup | unit tested |
| `sbs_glasses` driver found by Monado (`monado-cli test`) | confirmed 2026-12-25, without glasses |
| Launcher with a real `monado-service` | confirmed 2026-12-26 in a [sandbox](docs/sandbox.md), only up to the compositor, which cannot start there. The launcher reports that failure |
| Stereo picture on VITURE Pro XR, in a window (`xorg-window`) | untested |
| Direct mode (`xorg-direct`) | untested |
| FreeSpace 2 (FreeSpace Open 26.2.0) | untested |
| XREAL Air 2 Pro, with Monado's own driver | untested |
| Head tracking from XRLinuxDriver | not written yet |
| Wayland, Steam Deck | not written yet |

## Documents

- [Setup on Gentoo](docs/setup-gentoo.md): Monado, FreeSpace Open, the game data, and the launcher
- [Checklist 0](docs/checklists/0-freespace-fixed-pose.md): the first test on the glasses
- [Sandbox](docs/sandbox.md): what can be tested without glasses, and what cannot

## Use

```
glasses-openxr run [options] -- <game command...>
glasses-openxr restore
```

`run --help` lists the options. `restore` puts the display back if the launcher was killed.

`run` ends with the game's exit code. It is 2 if something is missing or wrong before the game
starts, and 3 if Monado fails, before or during the game. Monado's log is
`$XDG_RUNTIME_DIR/glasses-openxr/monado-service.log`, and the last five before it are kept, as `.1`
to `.5`.

License: GPL-2.0-or-later. See `LICENSE`.
