# Checklist 0: FreeSpace 2 in stereo, fixed pose

Goal: find out whether a stock OpenXR game shows a correct 3D picture on the glasses through
Monado and the `sbs_glasses` driver, and which way of reaching the display works better.

**The picture will not follow your head in this phase. That is expected.** The driver reports a
head that never moves. Head tracking comes in a later phase. Only section 12 (XREAL) can move the
view.

Nothing here has been run on the glasses yet. "Expected" lines come from reading the source of the
launcher, Monado, and FreeSpace Open 26.2.0, and from runs without glasses
([sandbox](../sandbox.md)). A different result on the device wins. Write down what you saw. Lines
marked **unverified** are the least certain.

You need: the laptop (Gentoo, MATE on Xorg), the VITURE Pro XR, everything in
[the setup page](../setup-gentoo.md), and about an hour. The XREAL Air 2 Pro only for section 12.

Fill in this file on a branch and commit it. Stop at any section that fails, fill in the log lines,
and go on with the next one that does not depend on it. Sections 5 to 8 need section 4. Section 10
needs section 9.

## Before you start

In every terminal you use:

```
cd ~/games/freespace2
G=~/src/glasses-openxr/glasses-openxr
FS2=/opt/fs2_open/fs2_open
L=$XDG_RUNTIME_DIR/glasses-openxr/monado-service.log
```

The game reads its data from the current directory, so stay in `~/games/freespace2`.

Things to know:

- **The launcher tells you whether the game reached Monado.** When it does, the launcher says
  `the game connected to the OpenXR runtime`. If that never happened, it says at the end
  `warning: the game never connected to the OpenXR runtime, so it did not run in VR`, and what you
  saw was an ordinary flat game.
- **Connected is not yet proof of VR.** If the launcher said the game connected, but the glasses
  show only the desktop while the game is on the laptop's screen, or `monado-ctl` shows `act: 0`
  for the game, then the game failed to start its VR session and is flat. Record that as a failure.
- **If Monado fails, the launcher stops with `exit 3`.** It says
  `the OpenXR runtime failed to start` or `the OpenXR runtime failed while the game was running`,
  prints the end of Monado's log, and closes the game.
- **The last five logs are kept**, as `monado-service.log.1` (the run before this one) to
  `monado-service.log.5`. All of them are gone after a logout, so copy the log of a section that
  went wrong: `cp "$L" ~/fs2-section4.log`.
- **The mouse belongs to the game's window** on the laptop, which is 1000x1000. Use Alt+Tab to
  leave it. The game pauses while its window is not focused.
- **To quit the game**: Shift+Esc from almost anywhere, or close its window.

## 1. Versions

```
monado-cli info | grep git-tag
portageq best_version / games-engines/fs2_open
portageq best_version / media-libs/mesa
uname -r
git -C ~/src/glasses-openxr log -1 --format=%h
```

Not `monado-service --version`: that starts the service.

- [ ] Monado: ____________
- [ ] FreeSpace Open: ____________ (Expected: 26.2.0)
- [ ] Mesa: ____________
- [ ] Kernel: ____________
- [ ] Launcher: ____________

## 2. Side by side mode

Plug in the glasses. Hold the front left button for 2 seconds. Then:

```
xrandr --query | grep ' connected'
```

- [ ] The glasses' line: ____________ (Expected: one output at `3840x1080`, for example
      `DisplayPort-0 connected 3840x1080+1920+0`)

If the glasses are listed without a size, they are connected but off. Turn them on, with the names
from your own output:

```
xrandr --output DisplayPort-0 --auto --right-of eDP
```

Write both names down, for this terminal and for section 9:

```
GLASSES=DisplayPort-0    # yours
PANEL=eDP                # yours
xrandr --output "$PANEL" --primary
```

The last line makes the laptop's screen the primary one, because the game opens its window there.

- [ ] Names: glasses ____________ laptop ____________

## 3. The device exists

```
SBS_GLASSES_ENABLE=1 monado-cli test; echo "exit $?"
monado-cli test | grep -i 'hmd\|glasses'
```

- [ ] First command: ____________ (Expected: a line containing `SBS Glasses (viture-pro-xr)`, and
      `exit 0`)
- [ ] Second command, without the variable: ____________ (Expected: `Simulated HMD`. Not an error)

If the first has no `SBS Glasses` line, stop. The driver is not in this build of Monado.

## 4. Window path

```
"$G" run --display xorg-window --sbs skip -- "$FS2" -vr -fps; echo "exit $?"
```

The first time, the game asks for a pilot name, in its own window on the laptop. Type it before you
put the glasses on.

Two windows open: the game's on the laptop, and one called `Monado`, full screen, on the glasses.
Drive the menus from the game's window, which shows the whole menu, squeezed. The glasses show only
the middle of it, about 40 percent across and down. The menu is a large flat panel 4 metres away,
and you cannot turn your head to see the rest.

If the menus do not react, the Monado window has the keyboard. Press Alt+Tab until the game's
window has it.

- [ ] The launcher's lines in the terminal: ____________ (Expected: `monado-service log:` with a
      path, then `the game connected to the OpenXR runtime`)
- [ ] A picture in both eyes: ____________ (Expected: yes)
- [ ] The Monado window covers the glasses exactly: ____________ (Expected: yes. **Unverified**: the
      window manager may put it elsewhere, or draw a border or a panel over it)
- [ ] Menus work from the laptop's window: ____________ (Expected: yes, perhaps after Alt+Tab)
- [ ] Options, then F3: "VR Resolution" is ____________ (Expected: `1000x1000`)
- [ ] Last lines of `tail -n 5 "$L"` while it runs: ____________ (Expected: nothing marked `ERROR`)

With the game still running, in a second terminal. Wait for the launcher's `the game connected` line
first: `monado-ctl` connects to Monado too, and the launcher cannot tell it from the game.

```
monado-ctl
gsettings get org.mate.Marco.general compositing-manager
```

- [ ] `monado-ctl`: ____________ (Expected: under `Clients:`, one client with `act: 1`, which is the
      game, and a line with `act: 0` for `monado-ctl` itself. Under `Devices:`,
      `"SBS Glasses (viture-pro-xr)"`)
- [ ] `compositing-manager`: ____________ (Expected: `true`, which is MATE's default)
- [ ] Tearing, or a line that rolls slowly through the picture: ____________ (Expected: perhaps.
      Monado does not wait for the screen's refresh when it draws in a window)
- [ ] After quitting: ____________ (Expected: `exit 0`, and the desktop is back on the glasses)

If `exit 2` with `no 3840x1080 output`, repeat section 2. If `exit 2` with
`no OpenXR runtime manifest at`, Monado is not installed as the setup page says. If `exit 3`, Monado
failed, and the launcher prints the end of its log.

If the Monado window is on the wrong screen, try this in the second terminal while the game runs. It
is **unverified**, and it needs `x11-misc/wmctrl`. Replace `<glasses x>` with the number after
`3840x1080+` in section 2, for example 1920. `wmctrl` looks for `Monado` anywhere in a window's
title, so close other windows that have it there.

```
wmctrl -r Monado -b remove,fullscreen
wmctrl -r Monado -e 0,<glasses x>,0,3840,1080
wmctrl -r Monado -b add,fullscreen
```

- [ ] Needed: yes / no. If yes, it helped: ____________

## 5. Eye order

Use the main hall or any menu, which is a flat panel at 4 metres. Look at something near the
**left** edge of the picture in the glasses. Close one eye, then the other.

- Correct: the left eye sees slightly **more** of the panel's left side than the right eye does.
  The difference is about 2 percent of the picture's width.
- Swapped: the left eye sees slightly less of it.

To compare: hold up a finger in front of a far wall. With only the left eye open, the finger sits
further right against the wall than with only the right eye. The menu should shift the same way
against the edges of the picture.

- [ ] Eye order (circle one): correct / swapped / cannot tell

If you cannot tell, take a screenshot of the whole desktop while the menu is up. The left half of
the glasses' part is the left eye. Some feature of the menu should be about 44 pixels further right
in the left half than in the right half.

- [ ] In the screenshot, further right in: left half / right half / not checked (Expected: left half)

If the screenshot is as expected and your eyes say "swapped", the glasses swap the halves.

## 6. Depth

Start any mission from the Ready Room. **Retail FreeSpace 2 draws no cockpit** (as far as is
known), so there is no strut near your face to judge by. Space is also mostly far away: something 20
metres away has a shift of about 9 pixels between the eyes, and something 100 metres away has 2. Fly
up close to a wingman or a large ship.

The two eyes are 63 mm apart. To try another distance, put `OXR_DEBUG_IPD_MM=<mm>` before the
command, for example `OXR_DEBUG_IPD_MM=66 "$G" run ...`.

- [ ] A ship close by looks solid and nearer than the stars: ____________ (Expected: yes, but subtle)
- [ ] A near ship fuses into one image without strain: ____________ (Expected: yes)
- [ ] Far things (stars, distant ships) fuse too: ____________ (Expected: yes)
- [ ] Any double image: none / in: ____________ at about ________ metres (Expected: none. The HUD's
      target box shows the distance to the selected ship)
- [ ] The HUD: ____________ (Expected: single and sharp, and as far away as the stars, so it can look
      odd where it covers a nearby ship)

## 7. Scale and field of view

- [ ] A fighter close by looks: life size / like a toy / too large: ____________ (Expected: about
      life size)

The driver assumes that the picture is 43 degrees across its diagonal, which is 37.9 degrees wide.
To measure it, stand with your eyes 2 metres from a wall that you can see through the glasses. Close
one eye. Mark where the left and right edges of the picture fall, both with the same open eye, and
measure between the marks. With both eyes open, the edges come from different eyes, and the width is
wrong by up to 6 cm.

- [ ] Width at 2 metres: ________ cm (Expected: 137 cm if 43 degrees is right)

A clearly different width means that the preset needs changing. To try another diagonal, add for
example `--fov-diag 46` after `run`.

- [ ] How much of the HUD is visible: all / cut off at: ____________ (Expected: all of it. `-vr`
      draws the HUD at half size, towards the middle. **Unverified** on these glasses)

## 8. Frame rate

In a mission, read `FPS:` near the top left of the picture. It is not shown in the menus.

- [ ] FPS in a quiet scene: ________ (Expected: up to 60, the refresh rate of the glasses)
- [ ] FPS in a busy scene: ________
- [ ] VR Resolution during this: ________ (Expected: 1000)

## 9. Direct path

Here Monado takes the glasses away from the X desktop. Only the glasses' output is touched, so the
laptop's own screen should stay on. The launcher puts the output back by itself.

**Do this first, in case it does not: write a recovery script.** It uses the two names from section
2, so run it in that terminal, or set `GLASSES` and `PANEL` again as you did there:

```
: "${GLASSES:?run section 2 first}" "${PANEL:?run section 2 first}" &&
G=~/src/glasses-openxr/glasses-openxr &&
cat > ~/glasses-restore.sh <<END
export DISPLAY='$DISPLAY'
export XAUTHORITY='${XAUTHORITY:-$HOME/.Xauthority}'
export XDG_RUNTIME_DIR='$XDG_RUNTIME_DIR'
pkill -TERM -f 'glasses-openxr run' && sleep 20
'$G' restore
xrandr --output '$GLASSES' --set non-desktop 0
xrandr --output '$PANEL' --auto --primary
xrandr --output '$GLASSES' --auto --right-of '$PANEL'
END
bash -n ~/glasses-restore.sh && cat ~/glasses-restore.sh
xrandr --prop | grep -E '^[^[:space:]]+ (dis)?connected|non-desktop'
```

- [ ] The script has no empty quotes, and both names in it appear in the `connected` lines printed
      below it: ____________

If it says `run section 2 first`, the script was not written. Set the two names, and paste the block
again.

It stops a launcher that is still running (and then waits 20 seconds for it), tries the
launcher's own `restore`, and then sets the outputs by hand. `nothing to restore` from it is not an
error. Write it again after a new login, or if the glasses' output name changes.

To get the glasses back:

- **The laptop's screen works:** run `sh ~/glasses-restore.sh` in any terminal.
- **It does not:** press Ctrl+Alt+F2, log in as the same user, and run this. It needs nothing from
  the other terminals:

  ```
  sh ~/glasses-restore.sh
  ```

  Then go back to the desktop, usually with Ctrl+Alt+F7. If nothing changed, X may have ignored the
  commands while the console was showing. Go back to the console, run the next line, and return to
  the desktop within 10 seconds:

  ```
  (sleep 10; sh ~/glasses-restore.sh) > ~/glasses-restore.log 2>&1 &
  ```

**Unverified:** all of this has been checked only with a stand-in for `xrandr`. Run the script once
now, while everything works. The laptop's screen and the glasses should stay as they are, or come
back after a blink.

- [ ] Trial run: ____________ (Expected: `nothing to restore`, no other message, and both screens on)
- [ ] The two lines you may need are written down somewhere other than this screen: ____________
- [ ] Before: `non-desktop` of the glasses is ____________ (Expected: `0`)

Now:

```
XRT_COMPOSITOR_LOG=debug "$G" run --display xorg-direct --sbs skip -- "$FS2" -vr -fps; echo "exit $?"
```

- [ ] The glasses leave the MATE desktop, and the game's picture appears: ____________ (Expected:
      yes. **Unverified**: this path has never been tried)
- [ ] While it runs, `grep -i 'direct\|non-desktop\|Will use display' "$L"` prints: ____________
      (Expected: a `Will use display:` line with `3840x1080`)

If Monado cannot take the glasses, the launcher stops with `exit 3`, and the log's end that it prints
has `No non-desktop output available` or a Vulkan error. That counts as "did not work".

While the game runs, `xrandr` lists the glasses as `disconnected`. That is normal: the X server says
so about every output that is marked `non-desktop`.

Quit the game. Then:

```
xrandr --prop | grep -E '^[^[:space:]]+ (dis)?connected|non-desktop'
```

- [ ] After: ____________ (Expected: the glasses are `connected` with `3840x1080`, and
      `non-desktop: 0`)
- [ ] The glasses are beside the laptop's screen: ____________ (Expected: as before. If the
      launcher could not put them back, it says `could not restore the display:` and why. Then run
      `"$G" restore`. If that does not help, if they show the same picture as the laptop, or if
      they are still `disconnected` and the launcher said nothing, run `sh ~/glasses-restore.sh`)
- [ ] Worked: yes / no
- [ ] If not, the last 20 lines of the log (`tail -n 20 "$L"`): ____________
- [ ] Smoother than section 4: yes / no / same: ____________

## 10. Crash safety

Start section 9's command again. With the game running, go to a second terminal on the laptop's
screen (Alt+Tab):

```
pkill -TERM -f 'glasses-openxr run'
```

- [ ] The game closes, and the glasses come back to the desktop: ____________ (Expected: yes, within
      a few seconds, and 20 at the most)
- [ ] The first terminal says: ____________ (Expected: `exit 143`)

If they do not come back, run `"$G" restore`, then `sh ~/glasses-restore.sh` from section 9.

- [ ] What was needed: nothing / restore / the script: ____________

## 11. Reconnect

With no game running, unplug the glasses and plug them in again. Do not press the button.

```
"$G" run --display xorg-window --sbs skip -- "$FS2" -vr -fps; echo "exit $?"
```

- [ ] ____________ (Expected: `no 3840x1080 output; switch the glasses to side by side mode with
      their button`, and `exit 2`, at once. The VITURE goes back to 1920x1080 when reconnected)

Hold the button for 2 seconds and run it again.

- [ ] The game starts: ____________ (Expected: yes)
- [ ] The output has the same name as before: ____________ (Expected: perhaps not. It has changed
      after a reconnect before. The launcher goes by the size, but `~/glasses-restore.sh` does
      not: write it again before you repeat section 9)

## 12. XREAL without our driver

Only with the XREAL Air 2 Pro, and only if Monado was built with hidapi (setup page, section 2).
This uses Monado's own XREAL driver, which has head tracking. XRLinuxDriver must not be running,
because both would read the same device: `pgrep -ai xrdriver` should print nothing.

Unplug the VITURE. Plug in the XREAL. Your user needs access to its HID devices. As root, if you
have no rule for it yet (your user must be in `plugdev`, which `id` shows):

```
cat > /etc/udev/rules.d/70-xreal.rules <<'RULES'
SUBSYSTEM=="usb", ATTRS{idVendor}=="3318", MODE="0660", GROUP="plugdev"
SUBSYSTEM=="hidraw", KERNEL=="hidraw[0-9]*", ATTRS{idVendor}=="3318", MODE="0660", GROUP="plugdev"
RULES
udevadm control --reload
```

Then unplug the glasses and plug them in again.

**Switch the glasses to side by side mode first**: hold volume up for 2 seconds. Monado reads the
mode when it starts, and does not switch it. Check that `xrandr --query` shows `3840x1080`.

First terminal:

```
unset SBS_GLASSES_ENABLE
monado-cli test | grep -i 'glasses\|hmd'
N=$(xrandr --query | grep -E '^[^ ]+ (connected|disconnected|unknown connection)' |
    awk '/ 3840x1080\+/ {print NR-1}')
echo "output index: $N"
XRT_COMPOSITOR_FORCE_XCB=1 XRT_COMPOSITOR_XCB_FULLSCREEN=1 XRT_COMPOSITOR_XCB_DISPLAY=$N \
    XRT_COMPOSITOR_SCALE_PERCENTAGE=100 monado-service 2>&1 | tee ~/xreal-monado.log
```

Pressing Enter in this terminal stops the service. Second terminal:

```
cd ~/games/freespace2
XR_RUNTIME_JSON=/usr/share/openxr/1/openxr_monado.json /opt/fs2_open/fs2_open -vr -fps
```

- [ ] Found the glasses: ____________ (Expected: `Xreal Air Glasses`. If it says `Simulated HMD`,
      Monado has no hidapi, or your user cannot open the device)
- [ ] Switched to 3D by itself, or only by the button: ____________ (Expected: only by the button)
- [ ] Turning your head moves the view: ____________ (Expected: yes. Leaning does nothing)
- [ ] Drift: look at one spot of a menu, and after 5 minutes it has moved by ____________ (Expected:
      not known)

Quit the game, then press Enter in the first terminal.

## 13. What to send back

- [ ] This file, filled in, and committed on a branch
- [ ] `$XDG_RUNTIME_DIR/glasses-openxr/monado-service.log`, the older ones beside it (`.1` to `.5`),
      or the copies you made, for each section that went wrong. Send them privately. Do not commit
      them without reading them, because they can contain paths with your user name
- [ ] A photo through one lens, if anything looked wrong

What matters most: eye order (section 5), whether the direct path worked (section 9), and the
measured width (section 7). They decide the defaults for the next phase.
