"""Dino (Habertürk) - fixes in the compiled DarkBASIC Pro program (_virtual.dat inside DinoKids.pck).

1. Display: the program was compiled for exclusive full screen (mode 3) and then calls
   SetDisplayModeEx(800, 600, depth) - which switches the monitor to 800x600. It is changed to the engine's own
   "desktop full screen" mode (4): a borderless window covering the desktop, no resolution change.
2. Widescreen: the back buffer width becomes 600 * screenWidth / screenHeight (e.g. 1134x600 on 1920x1016)
   instead of 800, so the 3D view is wider (the engine derives the camera aspect from the back buffer) and the
   engine scales it to the screen with the correct aspect.
3. 2D layout: all 2D placement in the game uses 800x600 coordinates. A small routine added to the program
   shifts x by the side margin for Sprite / Paste / BasicText, and subtracts it for GetMouseX / sprite GetX,
   so menus, HUD and cursor stay centred and clickable.
4. Colour depth: the back buffer is always 32-bit (16-bit is not possible in a desktop window).
5. Intro video: PlayAnimation's box is scaled to the full screen height (aspect kept) and centred.
6. Focus: the game used to quit the moment another window became active (Alt+Tab, Win+Shift+S, ...).
   It now pauses until its window is active again.
7. Jump: the "very fast" (60 FPS) setting had a weaker jump than the other settings; it now jumps as high and
   as far as on "fast".
8. Saving: "save game" cards now survive quitting. Each profile and world has its own checkpoint file, and
   starting a world continues from its last checkpoint.
9. End screen: the game crashed ("Sprite does not exist") after the last rocket part because two text images
   were never created; the end screen now skips them.
10. World 3 (chicken chase): after hitting a spike Dino could no longer walk (only jump) for the rest of
    the world; the stun after a spike hit now wears off as in worlds 1 and 2.

usage: python dino_patch.py <DinoKids.pck in> <DinoKids.pck out>
"""
import sys, os, struct
import keystone
sys.path.insert(0, os.path.dirname(__file__))
from dbpblock import Block

src, dst = sys.argv[1], sys.argv[2]
pck = open(src, 'rb').read()

# ---- split the pck (name, data) list
entries, o = [], 0
while o < len(pck):
    nl = struct.unpack_from('<I', pck, o)[0]
    name = pck[o + 4:o + 4 + nl]
    sz = struct.unpack_from('<I', pck, o + 4 + nl)[0]
    entries.append([name, pck[o + 8 + nl:o + 8 + nl + sz]])
    o += 8 + nl + sz
vi = [e[0] for e in entries].index(b'_virtual.dat')
b = Block(entries[vi][1])

refs = [list(x) for x in zip(b.ref_pos, b.ref_type, b.ref_index)]
mcb = bytearray(b.mcb)
cmds, cmd_dll = list(b.cmds), list(b.cmd_dll)

def cmd(name):
    return cmds.index(name)

def add_cmd(name, dll_slot):
    if name in cmds:
        return cmds.index(name)
    cmds.append(name); cmd_dll.append(dll_slot)
    return len(cmds) - 1

WINGUI = cmd_dll[cmd('gui_getActiveWindow')]
C_ACTIVE = cmd('gui_getActiveWindow')
C_WW = add_cmd('gui_getWindowWidth', WINGUI)
C_WH = add_cmd('gui_getWindowHeight', WINGUI)

ks = keystone.Ks(keystone.KS_ARCH_X86, keystone.KS_MODE_32)
MARK = 0x11111111

def emit(asm, cmd_refs=()):
    """Assemble at the current end of the MCB; `cmd_refs`: command indices for each `mov eax, 0x11111111`
    placeholder, in order (filled with the function address by the loader, ref type 1)."""
    base = len(mcb)
    code = bytes(ks.asm(asm, base)[0])
    p, k = 0, 0
    while True:
        p = code.find(struct.pack('<I', MARK), p)
        if p < 0:
            break
        typ, idx = cmd_refs[k] if isinstance(cmd_refs[k], tuple) else (1, cmd_refs[k])   # (3, var) = variable address
        refs.append([base + p, typ, idx]); k += 1; p += 4
    assert k == len(cmd_refs), (asm, k)
    mcb.extend(code)
    return base

# ---- data: OFF (side margin in back-buffer pixels)
while len(mcb) % 4:
    mcb.append(0x90)
OFF = len(mcb)
mcb.extend(b'\0\0\0\0')

# position-independent helpers (hand-encoded so the displacement is exact):
#   getoff: ecx = OFF          setoff: OFF = eax          (both clobber ecx only)
GETOFF = len(mcb)
mcb.extend(b'\xe8\0\0\0\0\x59\x8b\x89' + struct.pack('<i', OFF - (GETOFF + 5)) + b'\xc3')
SETOFF = len(mcb)
mcb.extend(b'\xe8\0\0\0\0\x59\x89\x81' + struct.pack('<i', OFF - (SETOFF + 5)) + b'\xc3')

def stub_xarg(k, c):
    # add OFF to the x argument on the caller's stack, then continue into the engine function
    return emit(f'call {GETOFF}; add dword ptr [esp + {k}], ecx; mov eax, {MARK}; jmp eax', [c])

def stub_xargs(ks_, c):
    # add OFF to several x arguments (e.g. x1 and x2 of a rectangle)
    adds = ''.join(f'add dword ptr [esp + {k}], ecx; ' for k in ks_)
    return emit(f'call {GETOFF}; {adds}mov eax, {MARK}; jmp eax', [c])

def stub_retx(nargs, c):
    # call the engine function, then subtract OFF from the returned x
    push = ''.join('push dword ptr [esp + %d];' % (4 * nargs) for _ in range(nargs))
    return emit(f'{push} mov eax, {MARK}; call eax; add esp, {4 * nargs}; '
                f'push eax; call {GETOFF}; pop eax; sub eax, ecx; ret', [c])

calc = len(mcb)
calc_asm = f'''
    push ebx; push esi; push edi
    mov eax, {MARK}; call eax
    mov esi, eax
    push esi; mov eax, {MARK}; call eax; add esp, 4; mov edi, eax
    push esi; mov eax, {MARK}; call eax; add esp, 4; mov ecx, eax
    test ecx, ecx; jle Lbad{calc}
    test edi, edi; jle Lbad{calc}
    mov eax, edi; imul eax, eax, 600; cdq; idiv ecx
    cmp eax, 800; jl Lbad{calc}
    cmp eax, 4000; jg Lbad{calc}
    jmp Lok{calc}
Lbad{calc}:
    mov eax, 800
Lok{calc}:
    push eax; sub eax, 800; sar eax, 1
    call {SETOFF}
    pop eax
    pop edi; pop esi; pop ebx
    ret
'''
calc = emit(calc_asm, [C_ACTIVE, C_WW, C_WH])

stubs = {
    cmd('?Sprite@@YAXHHHH@Z'): stub_xarg(8, cmd('?Sprite@@YAXHHHH@Z')),     # Sprite(id, x, y, img)
    cmd('?Paste@@YAXHHH@Z'): stub_xarg(8, cmd('?Paste@@YAXHHH@Z')),         # Paste(id, x, y)
    cmd('?BasicText@@YAXHHK@Z'): stub_xarg(4, cmd('?BasicText@@YAXHHK@Z')), # Text(x, y, str)
    cmd('?GetMouseX@@YAHXZ'): stub_retx(0, cmd('?GetMouseX@@YAHXZ')),
    cmd('?GetX@@YAHH@Z'): stub_retx(1, cmd('?GetX@@YAHH@Z')),               # sprite x(id)
}

# intro video: PlayAnimation(id, x1, y1, x2, y2) - the clip was a small box inside 800x600; it is now scaled
# to the full back-buffer height (keeping its aspect ratio) and centred in the wide back buffer.
anim = len(mcb)
anim = emit(f'''
    push esi; push edi; push ebx
    call {GETOFF}
    lea ebx, [ecx*2 + 800]
    mov esi, dword ptr [esp + 28]; sub esi, dword ptr [esp + 20]
    mov edi, dword ptr [esp + 32]; sub edi, dword ptr [esp + 24]
    test edi, edi; jle Lplain{anim}
    test esi, esi; jle Lplain{anim}
    mov eax, esi; imul eax, eax, 600; cdq; idiv edi
    cmp eax, ebx; jle Lfith{anim}
    mov eax, edi; imul eax, ebx; cdq; idiv esi
    mov edi, eax; mov esi, ebx; jmp Lset{anim}
Lfith{anim}:
    mov esi, eax; mov edi, 600
Lset{anim}:
    mov eax, ebx; sub eax, esi; sar eax, 1; mov dword ptr [esp + 20], eax; add eax, esi; mov dword ptr [esp + 28], eax
    mov eax, 600; sub eax, edi; sar eax, 1; mov dword ptr [esp + 24], eax; add eax, edi; mov dword ptr [esp + 32], eax
    jmp Ldone{anim}
Lplain{anim}:
    add dword ptr [esp + 20], ecx; add dword ptr [esp + 28], ecx
Ldone{anim}:
    pop ebx; pop edi; pop esi
    mov eax, {MARK}; jmp eax
''', [cmd('?PlayAnimation@@YAXHHHHH@Z')])
stubs[cmd('?PlayAnimation@@YAXHHHHH@Z')] = anim

# ---- focus loss: the game quit as soon as its window was no longer the active one (it compared
# gui_getActiveWindow() with the window remembered at start and called its shutdown routine).
# Now it pauses instead: wait (processing messages, so closing still works) until it is active again.
act_sites = sorted(r[0] for r in refs if r[1] == 1 and r[2] == C_ACTIVE and r[0] < len(b.mcb))
check = act_sites[-1]                    # the per-frame check (the first call is at program start)
var_ref = [r for r in refs if r[1] == 3 and check < r[0] < check + 0x40 and r[2] not in (4, 16)]
WINVAR = var_ref[0][2]                   # global holding the remembered window
exit_call = [r for r in refs if r[1] == 5 and check < r[0] < check + 0x80 and mcb[r[0] - 1] == 0xE8]
assert len(exit_call) == 1, exit_call
SHUTDOWN = exit_call[0][2]
C_PM = cmd('?ProcessMessages@@YAKXZ')
# A real Sleep (the engine's own SleepL is a busy loop): kernel32!Sleep through dbprocore.dll's import
# table, found at a fixed distance from dbprocore's exported ProcessMessages.
import pefile
core = pefile.PE(data=dict((n.decode('latin1').lower(), d) for n, d in entries)['dbprocore.dll'])
cbase = core.OPTIONAL_HEADER.ImageBase
pm_rva = [e.address for e in core.DIRECTORY_ENTRY_EXPORT.symbols if e.name == b'?ProcessMessages@@YAKXZ'][0]
sleep_iat = [i.address - cbase for e in core.DIRECTORY_ENTRY_IMPORT for i in e.imports if i.name == b'Sleep'][0]
pause = len(mcb)
pause = emit(f'''
Lw{pause}:
    mov eax, {MARK}; call eax
    test eax, eax; jnz Lact{pause}
    mov eax, {MARK}; call eax
    cmp eax, 1; je {SHUTDOWN}
    mov eax, {MARK}; add eax, {sleep_iat - pm_rva}; mov eax, dword ptr [eax]
    push 50; call eax
    jmp Lw{pause}
Lact{pause}:
    mov dword ptr [{MARK}], eax
    ret
''', [C_ACTIVE, C_PM, C_PM, (3, WINVAR)])
exit_call[0][2] = pause                  # the check now calls pause() instead of the shutdown routine

# ---- redirect call sites: "mov ebx, <cmd>; call ebx" -> "call stub; nop; nop"
redirected = 0
for r in refs:
    pos, typ, idx = r
    if typ == 1 and idx in stubs and pos < len(b.mcb):
        assert mcb[pos - 1] == 0xBB and mcb[pos + 4:pos + 6] == b'\xff\xd3', hex(pos)
        mcb[pos - 1] = 0xE8
        mcb[pos + 4:pos + 6] = b'\x90\x90'
        r[1], r[2] = 5, stubs[idx]           # type 5 = relative to label -> call rel32
        redirected += 1

# ---- SetDisplayModeEx(800, 600, depth): width from calc(), depth = 32
site = [r for r in refs if r[1] == 1 and r[2] == cmd('?SetDisplayModeEx@@YAXHHH@Z')]
assert len(site) == 1
p = site[0][0] - 1                       # the "mov ebx" of the call
assert mcb[p - 6:p - 1] == b'\xb8\x20\x03\x00\x00', mcb[p - 18:p].hex()   # mov eax, 800 ; push eax
assert mcb[p - 12:p - 7] == b'\xb8\x58\x02\x00\x00'                        # mov eax, 600 ; push eax
mcb[p - 6] = 0xE8
refs.append([p - 5, 5, calc])            # call calc  (returns width)
dpos = p - 18                            # "mov eax, [depth var]" (a1 + 4) before "push eax"
assert mcb[dpos] == 0xA1 and mcb[dpos + 5] == 0x50, mcb[dpos:dpos + 6].hex()
dref = [r for r in refs if r[0] == dpos + 1]
assert len(dref) == 1 and dref[0][1] == 3
mcb[dpos] = 0xB8; dref[0][1], dref[0][2] = 4, 32     # mov eax, 32

# ---- jump on the "very fast" Computer setting (gui_setup(0) = 4, 60 FPS).
# Physics is counted per frame and the game picks per-setting values at start (jump speed -> var 728, gravity
# -> var 528). On the ground gravity is applied 10x every frame and the jump is added to that, so the real
# launch speed is jump + 10 * gravity. Measured in the game (per-frame log) and simulated:
#     setting     launch  height  distance (world units, with that setting's running speed)
#     slow        3.60    12.3    32.5
#     medium      1.70    12.0    35.0
#     fast        1.67    12.5    32.2
#     very fast   1.55    11.2    28.0     <- some gaps could not be cleared
# The very fast values (2.7 / -0.115) are replaced with 2.49 / -0.0978: height 12.5, distance 32, as on "fast".
def f32(x):
    return struct.pack('<f', x)
g_old = b'\xb8' + struct.pack('<I', 0xbdeb851f)          # mov eax, -0.115f (very fast gravity)
assert mcb.count(g_old) == 1
gpos = mcb.find(g_old)
j_old = b'\xb8' + struct.pack('<I', 0x402ccccd)          # mov eax, 2.7f    (next one: very fast jump speed)
jpos = mcb.find(j_old, gpos)
assert 0 < jpos - gpos < 0x60 and [r for r in refs if r[0] == jpos + 6] == [[jpos + 6, 3, 728]], hex(jpos)
mcb[gpos + 1:gpos + 5] = f32(-0.0978)
mcb[jpos + 1:jpos + 5] = f32(2.49)

# ---- saving: the "save game" cards only made a checkpoint for the current session. The checkpoint routine
# (SAVE) writes save/autosave.txt, dying reloads it (LOAD), but every world start called SAVE again, so the
# checkpoint was overwritten each time the game was started. Profiles only remember the world reached.
# Now: each profile + world has its own checkpoint file (save/autosave_<profile>_<world>.txt), and a world start
# resumes from that file when it exists (same LOAD the game uses after dying); otherwise it saves as before.
SAVE_FN, LOAD_FN = 0x4c80b, 0x4db6c
assert mcb[SAVE_FN] == 0x55 and mcb[LOAD_FN] == 0x55                      # push ebp
VAR_ARR, VAR_WORLD, VAR_PROFILE = 224, 476, 772                          # checkpoint array, world 1-4, profile 0-4
S_AUTOSAVE = [i for i, s in enumerate(b.strings) if s == 'save/autosave.txt']      # one entry per use
NAME = b'save/autosave_1_1.txt\0'                                       # digits at 14 (profile) and 16 (world)
while len(mcb) % 4:
    mcb.append(0x90)
NAMEBUF = len(mcb)
mcb.extend(NAME + b'\0' * (-len(NAME) % 4))
GETNAME = len(mcb)                       # eax = per-profile/world file name (keeps all other registers)
code = (b'\xe8\0\0\0\0\x58' + b'\x05' + struct.pack('<i', NAMEBUF - (GETNAME + 5)) +    # eax = NAMEBUF
        b'\x51\xb9' + struct.pack('<I', MARK) + b'\x8b\x09\x80\xc1\x31\x88\x48\x0e' +   # name[14] = '1' + profile
        b'\xb9' + struct.pack('<I', MARK) + b'\x8b\x09\x80\xc1\x30\x88\x48\x10' +       # name[16] = '0' + world
        b'\x59\xc3')
refs.append([GETNAME + 13, 3, VAR_PROFILE]); refs.append([GETNAME + 26, 3, VAR_WORLD])
assert code[13:17] == code[26:30] == struct.pack('<I', MARK)
mcb.extend(code)
# SAVE and LOAD use the per-profile/world name instead of the shared one: "mov eax, <string>" -> "call GETNAME"
name_sites = [r for r in refs if r[1] == 2 and r[2] in S_AUTOSAVE and r[0] < len(b.mcb)]
assert sorted(r[0] - 1 for r in name_sites) == [0x4d8fc, 0x4db9b], [hex(r[0]) for r in name_sites]
for r in name_sites:
    assert mcb[r[0] - 1] == 0xB8
    mcb[r[0] - 1] = 0xE8; r[1], r[2] = 5, GETNAME
resume = len(mcb)
resume = emit(f'''
    call {GETNAME}
    push eax
    mov eax, {MARK}; call eax
    add esp, 4
    test eax, eax; jz Lsave{resume}
    mov eax, {MARK}; push dword ptr [eax]
    call {GETNAME}
    push eax
    mov eax, {MARK}; call eax
    add esp, 8
    mov eax, {MARK}; mov eax, dword ptr [eax]; mov eax, dword ptr [eax]
    fld dword ptr [eax]
    push eax; fistp dword ptr [esp]; pop ecx
    mov eax, {MARK}; cmp ecx, dword ptr [eax]
    jne Lsave{resume}
    jmp {LOAD_FN}
Lsave{resume}:
    jmp {SAVE_FN}
''', [cmd('?FileExist@@YAHK@Z'), (3, VAR_ARR), cmd('?LoadArray@@YAXPADK@Z'), (3, VAR_ARR), (3, VAR_WORLD)])
start_sites = [r for r in refs if r[1] == 5 and r[2] == SAVE_FN and r[0] in (0x62cdf, 0x633bc, 0x63b49, 0x645b4)]
assert len(start_sites) == 4 and all(mcb[r[0] - 1] == 0xE8 for r in start_sites)
for r in start_sites:
    r[2] = resume

# ---- world 3 stuck after a spike: a spike hit (routine 0x50799, runs in every world) sets the stun counter
# (variable 696) to 25; walking forward is only allowed while it is 0. The routine that counts it down
# (0x50c64) is only called for worlds 1-2 (main loop at 0x42f9: "if world < 3"), so in world 3 the counter
# stayed at 25 forever: W did nothing, only jumping worked, and dying did not help (original bug).
# The main loop's every-frame call at 0x435f now goes through a routine that, in world 3, counts the stun
# counter down to 0 exactly like worlds 1-2 do, then continues to the original routine (0x4fdcc).
VAR_STUN = 696
site = [r for r in refs if r[0] == 0x4360]
assert len(site) == 1 and site[0][1] == 5 and site[0][2] == 0x4fdcc and mcb[0x435f] == 0xE8, site
stun = len(mcb)
stun = emit(f'''
    mov eax, {MARK}
    cmp dword ptr [eax], 3
    jne Ldone{stun}
    mov eax, {MARK}
    cmp dword ptr [eax], 0
    jle Ldone{stun}
    dec dword ptr [eax]
Ldone{stun}:
    jmp 0x4fdcc
''', [(3, VAR_WORLD), (3, VAR_STUN)])
site[0][2] = stun

# ---- end screen (after the last rocket part of world 4): it shows two text sprites (126, 127) made from images
# 136 and 137, but nothing in the game ever creates those images, so the sprites are never made and the next
# sprite command stops the game with "Runtime Error 302 - Sprite does not exist" (original bug; the original
# program fails the same way). In the end-screen code, the sprite commands now skip a sprite that does not exist.
C_SPR_EXIST = [i for i, (c, d) in enumerate(zip(cmds, cmd_dll)) if c == '?GetExist@@YAHH@Z'
               and b.dlls[b.dll_index.index(d)].lower() == 'dbprospritesdebug.dll'][0]
OUTRO = (0x41c60, 0x421b0)
guarded = 0
for name in ('?GetWidth@@YAHH@Z', '?SetDiffuse@@YAXHHHH@Z', '?Delete@@YAXH@Z'):
    c = [i for i, (cn, d) in enumerate(zip(cmds, cmd_dll)) if cn == name
         and b.dlls[b.dll_index.index(d)].lower() == 'dbprospritesdebug.dll'][0]
    g = len(mcb)
    g = emit(f'''
        push dword ptr [esp + 4]
        mov eax, {MARK}; call eax
        add esp, 4
        test eax, eax; jz Lno{g}
        mov eax, {MARK}; jmp eax
    Lno{g}:
        xor eax, eax; ret
    ''', [C_SPR_EXIST, c])
    for r in refs:
        if r[1] == 1 and r[2] == c and OUTRO[0] <= r[0] < OUTRO[1]:
            assert mcb[r[0] - 1] == 0xBB and mcb[r[0] + 4:r[0] + 6] == b'\xff\xd3', hex(r[0])
            mcb[r[0] - 1] = 0xE8; mcb[r[0] + 4:r[0] + 6] = b'\x90\x90'; r[1], r[2] = 5, g; guarded += 1
assert guarded == 7, guarded                # GetWidth x2, SetDiffuse x2, Delete x3

# ---- rebuild _virtual.dat
d = b.d
out = bytearray(struct.pack('<4I', 4, b.width, b.height, b.depth))    # mode 4 = desktop full screen
out += b.appname
def strs(lst):
    return b''.join(struct.pack('<I', len(s)) + s.encode('latin1') for s in lst)
n = len(b.dlls)
out += struct.pack('<I', n) + struct.pack('<%dI' % n, *b.dll_index) + strs(b.dlls) + struct.pack('<%dI' % n, *b.dll_loaded)
n = len(refs)
out += struct.pack('<I', n) + struct.pack('<%dI' % n, *[r[0] for r in refs]) \
       + struct.pack('<%dI' % n, *[r[1] for r in refs]) + struct.pack('<%dI' % n, *[r[2] for r in refs])
out += struct.pack('<I', len(b.errors)) + strs(b.errors)
out += struct.pack('<I', len(mcb)) + mcb
n = len(cmds)
out += struct.pack('<I', n) + struct.pack('<%dI' % n, *cmd_dll) + strs(cmds)
out += struct.pack('<I', len(b.strings)) + strs(b.strings)
out += d[b.rest_off:]
entries[vi][1] = bytes(out)

with open(dst, 'wb') as f:
    for name, data in entries:
        f.write(struct.pack('<I', len(name)) + name + struct.pack('<I', len(data)) + data)
print('redirected %d 2D/mouse call sites; MCB %d -> %d bytes; commands %d -> %d'
      % (redirected, len(b.mcb), len(mcb), len(b.cmds), len(cmds)))
