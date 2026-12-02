# Team Hot Wheels: Night Racer - Dockyard Destruction

An arcade racing game on a container port, one of three Team Hot Wheels: Night Racer discs (Street Drift,
Rubble Ruckus, Dockyard Destruction) that Nestlé gave away in cereal boxes in 2013. Published by Upfront
Promotions Ltd. for CPW (Nestlé's cereal company); the disc says "© 2013 Upfront Promotions Ltd.", the
game files say "©2012 Mattel". The patches were made for the copy that came with Nesquik in Turkey
(disc label "DOCKYARD"). The three discs share the same `NightRacer.exe` and `MAIN.dcr`;
`files\prefs.ini` (`gameVersion=1/2/3`) picks the game, so the patches should work on all three
(tested on Dockyard Destruction only).

The game is an Adobe Director 11.5 projector (`NightRacer.exe`) with a protected movie (`files\MAIN.dcr`)
that draws the race with Shockwave 3D, plus a Flash interface (`files\INTERFACE.swf`).

## Files

| File | What it does |
|---|---|
| `build-hotwheels.ps1` | Copies the disc (drive, folder or `.iso`) to a new folder and applies both patches |
| `patch_nightracer.py` | Patches `NightRacer.exe` (crash fix) and writes `NightRacer.exe.manifest` |
| `hw_patch.py` | Patches the Lingo in `MAIN.dcr` (screen, window, widescreen) |
| `../dirpatch.py` | Reader/writer for Director movies and Lingo bytecode (formats as in [ProjectorRays](https://github.com/ProjectorRays/ProjectorRays)) |

`MAIN.dcr` is protected, so the build first runs [ProjectorRays](https://github.com/ProjectorRays/ProjectorRays/releases)
(`projectorrays decompile`, tested with 0.2.0) to get an editable movie; `hw_patch.py` patches that and writes
the new `MAIN.dcr`.

### Build it yourself

1. Install Python 3 and download ProjectorRays.
2. Run, in Windows PowerShell:

   ```powershell
   .\hotwheels\build-hotwheels.ps1 -Source "E:\" -Out "C:\Games\Hot Wheels Night Racer" -ProjectorRays "C:\Tools\projectorrays.exe"
   ```

   `-Source` can also be the disc's `.iso` (needs 7-Zip) or a folder with the disc's files.

## Fix in `NightRacer.exe`

**Crash on start.** The projector carries Director's `Shockwave 3D Asset.x32` Xtra as a zlib stream at file
offset 0x478332. When the 3D renderer starts, that Xtra reads the registry value `InstalledDisplayDrivers`
into a 0x208-byte heap buffer (`push 208h; call malloc` at RVA 0xD8936 of the Xtra). Current NVIDIA drivers
list several long DriverStore paths there, the copy overruns the buffer, and the game crashes about five
seconds after start. The patch decompresses the Xtra, changes the size to 0x2000, and recompresses it
into the same space.

**DPI awareness.** The exe has no manifest, so at display scaling above 100 % Windows drew the game at a
lower resolution and stretched it. `NightRacer.exe.manifest` (`dpiAware` = true) next to the exe fixes that.

## Fixes in `MAIN.dcr` (Lingo)

The Lingo is changed at the bytecode level: handlers are rewritten or code is inserted, and the script's
literal, local and global tables are extended.

**1. Full screen.** `doSetScreen` asked Buddy API (`baSetMultiDisplay`) for 800×600 at the desktop's current
refresh rate (e.g. 144 or 180 Hz). No current monitor has that mode, the call failed, and the stage was
left in the top-left corner. The new `doSetScreen` keeps the desktop mode: `(the window).rect` covers the
screen and `(the window).drawRect` fits the 800×600 stage into it at 4:3. `startMovie` calls it, so the game
starts full screen.

**2. Window mode.** The game's own switch button (top right) calls `doSetScreen` / `doRestoreScreen`.
`doRestoreScreen` put back the window rect saved at start, which was already the full screen, so the
stage shrank to 800×600 in the corner with the rest black. It now makes a centred 4:3 window, 3/4 of the
screen height. `doChooseGame` reset `gWindowModeID` to "windowed" after `startMovie`, so the first click
did nothing; it now keeps the real mode.

**3. Widescreen race.** In full screen the visible stage is wider than 800: `gWideX = (W × 600 / H − 800) / 2`
extra stage pixels on each side (0 in the window). The race's 3D sprite is widened by `gWideX` on both sides
in `GAME`'s `beginSprite`, before the renderer starts (resizing it later breaks Shockwave 3D's drawing).
The camera keeps its vertical field of view, so you see more at the sides; nothing is stretched.

**4. HUD.** The HUD is drawn as 3D camera overlays in `createOverlay`, positioned in 3D-sprite pixels:

- items on the right half (lap counter, score) move right by `2 × gWideX`;
- items on the left half (track map) stay at the left edge; the map dots use the map's own position;
- the race logo stays at its stage position (`+ gWideX`): its top rows are part of the 2D stage above the
  3D view, so both halves must line up;
- the fade to black, the red damage flash and the jagged bottom strip are scaled to
  `(800 + 2 × gWideX) / 800`. Before, at the end of a race the fader covered only part of the view and
  a strip of the race stayed visible.

Switching between full screen and the window during a race moves the HUD items by the difference
(`gHWRaceWide`, `gHWHudShift`, `gMapOffset_x`); the 3D view keeps the width it started the race with.

## Not changed

A lap is counted in `CAR`'s `doHoverHub`: a downward ray from one wheel must hit the finish-line mesh of the
track (mesh 2) after the two checkpoint meshes (3, 4). If that wheel is on the wall or kerb when the car
crosses the line, the lap is not counted. This is the original game's behaviour.
