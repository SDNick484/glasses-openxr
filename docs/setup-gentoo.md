# Setup on Gentoo (Phase 0)

Sections 1 to 3 as root, 4 to 6 as your own user.

What to install before [checklist 0](checklists/0-freespace-fixed-pose.md): Monado with the
`sbs_glasses` driver, FreeSpace Open, the FreeSpace 2 data from GOG, and this launcher. The target
is Gentoo with OpenRC and MATE on Xorg, and an AMD GPU.

None of this has been run on the laptop yet. Each step says what it was checked against. Steps
marked **unverified** could not be checked at all, so believe what the machine says.

## Disk space

| Item | Size | Source |
|---|---|---|
| GOG installer (`.exe` and `-1.bin`) | 1.5 GB | measured |
| FreeSpace 2, unpacked | about 2.7 GB | GOG's published file lists for 1.20 v3, **unverified** for this installer |
| Building Monado and FreeSpace Open in `/var/tmp/portage`, one at a time | allow 3 GB | estimate. A developer build of Monado measured 1.5 GB; FreeSpace Open was not measured |

About 6 GB free, with the installer already in place, is enough for everything:

```
df -h / /home /var/tmp
```

After the game has started once, the installer files and `data2/` and `data3/` in the unpacked data
can go (the last two are about 1.4 GB together). FreeSpace Open does not read those two
directories.

## 1. Overlays

`guru` provides FreeSpace Open and `nick` provides Monado. Skip the `enable` lines if both are
already listed by `eselect repository list -i`.

```
eselect repository enable guru
eselect repository add nick git https://github.com/SDNick484/gentoo-nick.git
emaint sync -r guru
emaint sync -r nick
ls /var/db/repos/nick/media-libs/monado/
```

Expected: `monado-9999.ebuild`. If the directory is missing, the Monado ebuild has not been merged
into the overlay yet. Stop here and say so.

## 2. Monado

GURU has a `media-libs/monado-9999` too, without the glasses driver, so name the repository.

```
mkdir -p /etc/portage/package.accept_keywords /etc/portage/package.use
echo 'media-libs/monado **' >> /etc/portage/package.accept_keywords/monado
echo 'media-libs/monado X vulkan opengl -systemd' >> /etc/portage/package.use/monado
emerge --ask --verbose =media-libs/monado-9999::nick
```

- `vulkan` is required: without it there is no compositor and no `monado-service`.
- The desktop profile also turns on `wayland`, `sdl`, and `dbus`. They do no harm on Xorg.
- For the XREAL test (checklist section 12), Monado must be built with `dev-libs/hidapi`
  installed. Only `USE=psvr` depends on it, so add `psvr` to the `package.use` line. CMake also
  picks hidapi up by itself if it is already installed.
- `media-libs/openxr-loader` is not needed. FreeSpace Open builds its own copy of the loader.
- The GPU driver needs `VIDEO_CARDS="amdgpu radeonsi"` and Mesa with `USE=vulkan`.

Check the result:

```
monado-cli info | grep -E 'git-tag|sbs_glasses'
SBS_GLASSES_ENABLE=1 monado-cli test
ls /usr/share/openxr/1/openxr_monado.json
```

Expected: a `git-tag` line, a `sbs_glasses` builder line, a line containing
`SBS Glasses (viture-pro-xr)`, and the manifest. The glasses do not have to be plugged in. If
`sbs_glasses` is missing, the driver was not on the branch that the ebuild built (`main` of
`SDNick484/monado`), or the GURU package was installed instead.

Do not run `monado-service --version`. The service takes no arguments, so that starts it.

## 3. FreeSpace Open

```
echo 'games-engines/fs2_open ~amd64' >> /etc/portage/package.accept_keywords/fs2_open
emerge --ask --verbose games-engines/fs2_open
ls /opt/fs2_open/fs2_open
```

Skip the keyword line if the system is on `~amd64` already. The facts in these pages come from
26.2.0. The program is `/opt/fs2_open/fs2_open`, which is not on `PATH`. The default `USE` gives a
release build, which writes no log. `USE=debug` gives one, at the cost of speed, so use it only to
look into a problem.

## 4. FreeSpace 2 data

The installer is version 1.20 v3 already, so the separate patch is not needed. Keep the game data
out of every git repository.

```
mkdir -p ~/games/freespace2
innoextract --list ~/games/installers/'setup_freespace_2_1.20_v3_gog_(76093).exe' | grep -i '\.vp'
innoextract --extract --output-dir ~/games/freespace2 \
    ~/games/installers/'setup_freespace_2_1.20_v3_gog_(76093).exe'
```

Name only the `.exe`. innoextract finds `-1.bin` beside it. The `.bin` is an Inno Setup data file
and not a RAR archive (checked from its first bytes), so `--gog` and `unrar` are not needed. The
installer uses Inno Setup 5.6.2, which innoextract 1.8 and later can read.

**Unverified until you run it:** the unpacking itself, and where the files end up. innoextract
puts what the installer would copy to the game's directory into `app/`. See which it is:

```
find ~/games/freespace2 -iname 'root_fs2.vp'
```

- `~/games/freespace2/app/Root_fs2.vp`: move everything up one level.

  ```
  cd ~/games/freespace2 && mv -n app/* . && rmdir app
  ```

  If `app/` is still there, something was not moved. Look in it before going on.
- `~/games/freespace2/Root_fs2.vp`: nothing to do.
- Anywhere else: move the directory that holds it to `~/games/freespace2`.

FreeSpace Open reads its data from the **current directory**, and every `.vp` file must be at the
top of it. Upper and lower case do not matter.

```
cd ~/games/freespace2
ls | grep -i '\.vp$'
ls data/players
```

Expected: at least these nine, which are the files that the Knossos.NET installer requires, and
`hud_1.hcf` to `hud_3.hcf` in `data/players`:

```
root_fs2.vp   smarty_fs2.vp  sparky_fs2.vp  sparky_hi_fs2.vp  stu_fs2.vp
tango1_fs2.vp tango2_fs2.vp  tango3_fs2.vp  warble_fs2.vp
```

The cutscenes (`.MVE`) are not needed for the checklist. The game carries on without them. To have
them, move them to where the game looks:

```
mkdir -p data/movies && find data2 data3 -iname '*.mve' -exec mv -n -t data/movies {} +
```

## 5. VR Resolution

FreeSpace Open renders 2500 lines for each eye by default, about 4444x2500. The glasses show
1920x1080 for each eye. Set 1000, which gives about 1777x1000, before the first start:

```
D=~/.local/share/HardLightProductions/FreeSpaceOpen/data
mkdir -p "$D"
test -s "$D/retail_fs2_settings.ini" ||
    printf '[Graphics]\nResolutionVR={"width":1000,"height":1000}\n' > "$D/retail_fs2_settings.ini"
cat "$D/retail_fs2_settings.ini"
```

This follows the source, and has not been run. Two other ways, if it does not take:

- In the game, started with `-vr`: Options, then F3, then "VR Resolution", then restart the game.
- Add `-render_res 1000x1000` after `-vr` on the command line. It always wins.

## 6. The launcher

It needs Python 3 (tested with 3.11 and 3.13) and `x11-apps/xrandr`, and there is nothing to install:

```
git clone https://github.com/SDNick484/glasses-openxr.git ~/src/glasses-openxr
~/src/glasses-openxr/glasses-openxr run --help
echo "$XDG_RUNTIME_DIR"
```

Expected: the options, and a directory such as `/run/user/1000`. The launcher refuses to run if
`XDG_RUNTIME_DIR` is empty. On OpenRC, `elogind` sets it.

Optional: `x11-misc/wmctrl`. Checklist section 4 uses it to move Monado's window if it opens on the
wrong screen. As root:

```
emerge --ask x11-misc/wmctrl
```

## 7. The glasses' button

XRLinuxDriver is optional in Phase 0. It would switch the glasses for you, and nothing else in this
phase uses it. Without it, use the button:

| Glasses | Button for side by side mode |
|---|---|
| VITURE Pro XR | front left, hold for 2 seconds |
| XREAL Air 2 Pro | volume up (right arm), hold for 2 seconds |

The VITURE goes back to 1920x1080 every time it is reconnected.

Next: [checklist 0](checklists/0-freespace-fixed-pose.md).

## Descent shareware: not needed until Phase 4 (DXX-Reality)

Nothing in checklist 0 uses this.

```
mkdir -p ~/games/descent1-shareware
tar xzf ~/games/installers/desc14sw.tar.gz -C ~/games/descent1-shareware --strip-components=1
cd ~/games/descent1-shareware && stat -c '%s %n' descent.hog descent.pig && sha256sum descent.hog descent.pig
```

Expected:

| File | Bytes | SHA-256 |
|---|---|---|
| `descent.hog` | 2339773 | `26d1e31e7709dfe6dddf17ccd37f5c82e866dce49a0faf07e90ba3213b288eab` |
| `descent.pig` | 5092871 | `b67865e513452a35887a20270d17fdfb5af1a2edaaae247bc523489f1d84f9ac` |
