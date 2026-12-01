"""Dino - fix in the compiled DarkBASIC program of Start.exe (the small Start / Options menu).

Start.exe launched the game with ExecuteFile (no wait) and quit immediately. Both programs unpack the DarkBASIC
engine into %TEMP%\\dbpdataN while starting; on a clean TEMP folder the game lost that race and silently exited.
The launch now goes through a small routine that hides the menu window and calls ExecuteFileEx(..., wait = 1),
so the menu stays (hidden) until the game ends.

usage: python start_patch.py <Start.exe in> <Start.exe out>
"""
import sys, os, struct
import keystone
sys.path.insert(0, os.path.dirname(__file__))
from dbpblock import Block

src, dst = sys.argv[1], sys.argv[2]
exe = open(src, 'rb').read()
PCK = struct.unpack_from('<I', exe, len(exe) - 4)[0]           # pck offset is stored in the last 4 bytes
assert exe[len(exe) - 12:len(exe) - 8] == struct.pack('<I', 12345678), 'unexpected Start.exe tail'
entries, o = [], PCK
while True:
    nl = struct.unpack_from('<I', exe, o)[0]
    if not 0 < nl < 260:
        break
    name = exe[o + 4:o + 4 + nl]; sz = struct.unpack_from('<I', exe, o + 4 + nl)[0]
    entries.append([name, exe[o + 8 + nl:o + 8 + nl + sz]]); o += 8 + nl + sz
tail = exe[o:]
vi = [e[0] for e in entries].index(b'_virtual.dat')
b = Block(entries[vi][1])
refs = [list(x) for x in zip(b.ref_pos, b.ref_type, b.ref_index)]
mcb = bytearray(b.mcb); cmds = list(b.cmds); cmd_dll = list(b.cmd_dll)

SETUP = [s for s, n in zip(b.dll_index, b.dlls) if n.lower() == 'dbprosetupdebug.dll'][0]
cmds.append('?HideWindow@@YAXXZ'); cmd_dll.append(SETUP); C_HIDE = len(cmds) - 1
C_EX = cmds.index('?ExecuteFileEx@@YAXKKKH@Z'); C_EF = cmds.index('?ExecuteFile@@YAXKKK@Z')

ks = keystone.Ks(keystone.KS_ARCH_X86, keystone.KS_MODE_32)
MARK = 0x11111111
stub = len(mcb)
# entry: [esp+4] file, [esp+8] cmdline, [esp+12] folder
code = bytes(ks.asm(f'mov eax, {MARK}; call eax; '                    # HideWindow()
                    f'push 1; push dword ptr [esp + 16]; push dword ptr [esp + 16]; push dword ptr [esp + 16]; '
                    f'mov eax, {MARK}; call eax; add esp, 16; ret', stub)[0])  # ExecuteFileEx(file, cmd, dir, 1)
marks = [i for i in range(len(code) - 3) if code[i:i + 4] == struct.pack('<I', MARK)]
refs.append([stub + marks[0], 1, C_HIDE]); refs.append([stub + marks[1], 1, C_EX])
mcb.extend(code)

n = 0
for r in refs:
    if r[1] == 1 and r[2] == C_EF and r[0] < len(b.mcb):
        p = r[0]
        assert mcb[p - 1] == 0xBB and mcb[p + 4:p + 6] == b'\xff\xd3'
        mcb[p - 1] = 0xE8; mcb[p + 4:p + 6] = b'\x90\x90'; r[1], r[2] = 5, stub; n += 1
assert n == 1, n

def strs(lst):
    return b''.join(struct.pack('<I', len(s)) + s.encode('latin1') for s in lst)
out = bytearray(struct.pack('<4I', b.mode, b.width, b.height, b.depth)) + b.appname
k = len(b.dlls)
out += struct.pack('<I', k) + struct.pack('<%dI' % k, *b.dll_index) + strs(b.dlls) + struct.pack('<%dI' % k, *b.dll_loaded)
k = len(refs)
out += struct.pack('<I', k) + b''.join(struct.pack('<%dI' % k, *[r[i] for r in refs]) for i in range(3))
out += struct.pack('<I', len(b.errors)) + strs(b.errors)
out += struct.pack('<I', len(mcb)) + mcb
k = len(cmds)
out += struct.pack('<I', k) + struct.pack('<%dI' % k, *cmd_dll) + strs(cmds)
out += struct.pack('<I', len(b.strings)) + strs(b.strings)
out += b.d[b.rest_off:]
entries[vi][1] = bytes(out)
pck = b''.join(struct.pack('<I', len(nm)) + nm + struct.pack('<I', len(dt)) + dt for nm, dt in entries)
open(dst, 'wb').write(exe[:PCK] + pck + tail)
print('patched', dst)
