"""Permanently fix Hot Wheels Night Racer's startup crash inside NightRacer.exe.

The projector embeds Director 11.5's "Shockwave 3D Asset.x32" as a zlib stream. That Xtra copies the
registry value InstalledDisplayDrivers into a 0x208-byte heap buffer (push 208h; call malloc at RVA 0xD8936).
Modern NVIDIA drivers store several long DriverStore paths there -> heap overflow -> crash ~5 s after start.
We decompress the Xtra, change the allocation to 0x2000 bytes, recompress it into the same space.

It also writes NightRacer.exe.manifest next to the exe (the exe has no manifest of its own, so Windows uses
this one) marking the game DPI-aware. Without it, at display scaling above 100% Windows draws the game at a
lower resolution and stretches it, and mouse clicks in the windowed mode do not always reach the buttons.

usage: python patch_nightracer.py <NightRacer.exe in> <NightRacer.exe out>
"""
import sys, zlib

MANIFEST = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
  <application xmlns="urn:schemas-microsoft-com:asm.v3">
    <windowsSettings>
      <dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true</dpiAware>
    </windowsSettings>
  </application>
</assembly>
"""

src, dst = sys.argv[1], sys.argv[2]
open(dst + '.manifest', 'w', newline='\r\n').write(MANIFEST)
d = bytearray(open(src, 'rb').read())
OFF, RVA = 0x478332, 0xD8936          # zlib stream of Shockwave 3D Asset.x32; patch site inside it
z = zlib.decompressobj()
x = bytearray(z.decompress(bytes(d[OFF:OFF + 3_000_000])))
used = len(d[OFF:OFF + 3_000_000]) - len(z.unused_data)
if x[RVA:RVA + 5] == bytes.fromhex('6800200000'):
    print('already patched'); open(dst, 'wb').write(d); sys.exit(0)
assert x[RVA:RVA + 5] == bytes.fromhex('6808020000'), 'unexpected bytes - different NightRacer.exe version?'
x[RVA + 1:RVA + 3] = b'\x00\x20'
c = next(c for c in (zlib.compress(bytes(x), lvl) for lvl in range(9, 0, -1)) if len(c) <= used)
d[OFF:OFF + len(c)] = c
d[OFF + len(c):OFF + used] = b'\x00' * (used - len(c))
assert zlib.decompress(bytes(d[OFF:OFF + used]))[RVA:RVA + 5] == bytes.fromhex('6800200000')
open(dst, 'wb').write(d)
print('patched', dst)
