# Dino (RHEMA Digital)

A 3D platform game for children by RHEMA Digital (Poland, 2007), published by Play Publishing, written in
DarkBASIC Professional. The patches were made for the Turkish release: the CD that Tradeks imported and
Habertürk gave away with the newspaper in 2012 (one installer, `DINO_EN.EXE`, MD5
`605433b264f186906a98d129a16c75f9`, also at [archive.org/details/dino-en](https://archive.org/details/dino-en)). The game ships as `DinoKids.exe` (the
DarkBASIC runtime) plus `DinoKids.pck`, an archive holding the engine DLLs and `_virtual.dat`, the compiled
program. `Start.exe` (the Start / Options menu) is a second DarkBASIC program with its own archive appended
to the executable.

All patches edit the compiled program in `_virtual.dat`: its x86 machine code block, its relocation table and
its command table. `dbpblock.py` reads that format, following `CEXEBlock::Load` in the
[DarkBASIC Pro source](https://github.com/TheGameCreators/Dark-Basic-Pro) (`DBProCompiler/DBPCompiler/EXEBlock.cpp`).
New code is assembled with Keystone, appended to the code block, and wired in through the program's own
relocation entries: type 1 = engine command address, 3 = variable address, 5 = call target inside the program.

Addresses below are offsets into the original code block.

## Files

| File | What it does |
|---|---|
| `build-dino.ps1` | Copies an installed game to a new folder and applies both patches |
| `dino_patch.py` | Patches `DinoKids.pck` (all game fixes) |
| `start_patch.py` | Patches `Start.exe` (launch fix) |
| `dbpblock.py` | Reader for the DarkBASIC Pro program format |

## Fixes in `DinoKids.pck`

**1. Display mode.** The program was compiled for exclusive full screen (header mode 3) and calls
`SetDisplayModeEx(800, 600, depth)`. The header is set to mode 4 (the engine's desktop full screen: a
borderless window, no resolution change).

**2. Widescreen.** The `SetDisplayModeEx` width now comes from a small added routine:
`600 × window width / window height` (e.g. 1134 on a 16:9 screen), clamped to 800..4000. The engine
derives the 3D camera aspect from the back buffer, so the 3D view gets wider without stretching. Colour
depth is forced to 32 (16-bit is not possible in a desktop window).

**3. 2D layout.** All 2D drawing uses 800×600 coordinates. Calls to `Sprite`, `Paste` and `BasicText` now
go through routines that add the side margin to x; `GetMouseX` and sprite `GetX` subtract it (76 call
sites in all, including the `PlayAnimation` ones below). Menus, HUD and mouse stay centred.

**4. Intro video.** `PlayAnimation(id, x1, y1, x2, y2)` played the video as a small box placed in
800×600 coordinates. The box is now scaled to the back-buffer height (aspect kept) and centred.

**5. Focus loss.** Every frame the game compared `gui_getActiveWindow()` with the window it remembered at
start and called its shutdown routine when they differed, so Alt+Tab or a screenshot hotkey quit the game.
The shutdown call now goes to a pause loop: it processes window messages (closing still works) and sleeps
with `kernel32!Sleep` until the window is active again. The engine's own sleep busy-waits, so the routine
calls `Sleep` through `dbprocore.dll`'s import table, at a fixed distance from its exported `ProcessMessages`.

**6. Jump on "very fast".** Physics runs per frame, with values chosen at start from the "Computer"
setting in `gui\gui_setup.txt` (0x3c1..0x8e2): jump speed → variable 728, gravity → variable 528. On the
ground, gravity is applied ten times per frame and the jump is added on top, so the launch speed is
`jump + 10 × gravity`. Measured in the game with a per-frame log and simulated:

| Setting | FPS | Launch | Height | Length |
|---|---|---|---|---|
| slow | 20 | 3.60 | 12.3 | 32.5 |
| medium | 40 | 1.70 | 12.0 | 35.0 |
| fast | 50 (≈55 measured) | 1.67 | 12.5 | 32.2 |
| very fast | 60 (≈66 measured) | 1.55 | 11.2 | 28.0 |

"Very fast" (the default) was about 10% lower and 15–20% shorter, so some gaps could not be cleared. Its
values 2.7 / −0.115 are replaced with 2.49 / −0.0978, which measures 12.46 high, the same as "fast".

**7. Saving.** The checkpoint routine `SAVE` (0x4c80b) writes world, position, score, rocket parts and
object state to `save\autosave.txt`; dying calls `LOAD` (0x4db6c). But each world's start-up code also
calls `SAVE` (0x62cdf, 0x633bc, 0x63b49, 0x645b4), so the checkpoint was overwritten whenever the game
started. Profiles only store the world reached. Now:

- `SAVE` and `LOAD` use a per-profile, per-world file name, `save\autosave_<profile>_<world>.txt`, built
  from variables 772 (profile slot) and 476 (world).
- The world start-up calls a new routine: if that file exists and its world matches, it calls `LOAD`
  (resume); otherwise it calls `SAVE` as before.

**8. World 3: stuck after a spike.** A spike hit (routine 0x50799, run in every world) sets a stun
counter (variable 696) to 25, forces a jump and turns Dino towards the spike. Walking forward is only
allowed while the counter is 0 (0x292b9). The countdown is in routine 0x50c64, which the main loop only
calls for worlds 1 and 2 (0x42f9: `if world < 3`). In world 3, the chicken chase, the counter never
came back down: W did nothing for the rest of the world, only jumping worked, and dying did not reset it.
The main loop's every-frame call at 0x435f now goes through a small routine that, in world 3, counts
the stun counter down to 0 the same way, then continues to the original routine (0x4fdcc).

**9. End screen crash.** When the world number passes 4 the game jumps to the end screen (0x41ab6). It
creates text sprites 126 and 127 from images 136 and 137, but nothing in the program ever creates those
images. The sprites are never made, and the next sprite command stops the game with "Runtime Error 302 -
Sprite does not exist at line 4443". (DarkBASIC reports the line after the failing one; the failing
command is `GetWidth(126)` on line 4441.) The original program fails the same way. Inside the end-screen
code, `GetWidth`, `SetDiffuse` and `Delete` for sprites now skip a sprite that does not exist.

## Fix in `Start.exe`

`Start.exe` launched the game with `ExecuteFile` (no wait) and quit. Both programs unpack the DarkBASIC
engine into `%TEMP%\dbpdataN` while starting; on a clean temp folder the game lost that race and silently
exited. The launch now hides the menu and calls `ExecuteFileEx(..., wait = 1)`.

## Not changed

- Folder paths must use plain letters: the engine opens files with ANSI functions.
- "Ranking - WWW" and the envelope icons open the game's old score website, which no longer exists.
- A profile that finished all four worlds goes straight to the end screen (original behaviour).
