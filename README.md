# old-games-restore

Fixes for old Windows games from Turkish newspaper and promotional CDs, so they run on Windows 10 and 11
without emulators, wrappers or compatibility tools. Every fix is a patch to the game's own program files.

This repository contains only the patch scripts. No game files are included.

| Game | Engine | Status | Download (original disc + restored build) |
|---|---|---|---|
| [Dino](dino/) (RHEMA Digital, 2007; Habertürk CD, 2012) | DarkBASIC Professional | done | [Internet Archive](https://archive.org/details/dino-haberturk-restored) |

More games will follow.

## Dino

What the patches fix:

- No more 800×600: full-screen window at the desktop resolution instead of switching the monitor to 800×600.
- Widescreen: wider 3D view, with menus, HUD and mouse still lined up.
- Intro video centred and scaled to the full screen height.
- Switching away (Alt+Tab, Win+Shift+S) pauses the game instead of quitting it.
- `Start.exe` no longer sometimes fails to launch the game.
- The "very fast" setting had a weaker jump than the other settings; it now jumps like "fast".
- Save cards are kept after quitting: one checkpoint per profile and world.
- World 3 (chicken chase): after hitting a spike Dino could only jump for the rest of the world; fixed.
- The original crashed on the end screen ("Runtime Error 302 - Sprite does not exist at line 4443"); fixed.

Details, with addresses and how each problem was found: [dino/README.md](dino/README.md).

### Build it yourself

1. Install the game from the original disc.
2. Install Python 3 and `pip install keystone-engine pefile`.
3. Run, in Windows PowerShell:

   ```powershell
   .\dino\build-dino.ps1 -Source "C:\path\to\installed\Dino" -Out "C:\Games\Dino"
   ```

The installed copy is not changed; the restored game is written to `-Out`. Start it with `Start.exe`.

## License

The scripts in this repository are MIT licensed (see [LICENSE](LICENSE)). The games belong to their
original authors and are not covered by this license.
