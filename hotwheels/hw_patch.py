"""Hot Wheels Night Racer - Lingo fixes applied to MAIN.dir (decompiled/unprotected MAIN.dcr).

Fix 1 (full screen): the original doSetScreen asked Buddy API for an 800x600 display mode at the
desktop's current refresh rate (e.g. 180 Hz). Modern monitors have no 800x600 mode at those rates, so
the call failed and the window was just moved to the corner. New doSetScreen keeps the desktop mode,
covers the whole screen with the stage window and lets Director scale the stage into it
(window.drawRect), keeping the aspect ratio. startMovie calls it, so the game opens full screen.

Fix 2 (window mode): the game's own top-right switch button calls doSetScreen / doRestoreScreen. The
original doRestoreScreen put back the window rect saved at start (which is already the full screen), so
the game shrank to 800x600 in the top-left corner with the rest black. Now it makes a real window: 4:3,
3/4 of the screen height, centred. Switching during a race moves the HUD to fit (hud_shift). doChooseGame used to reset gWindowModeID to "windowed"
after startMovie had gone full screen, so the first click did nothing; it now keeps the real mode.

Fix 3 (widescreen race): the 3D view is widened to the whole screen width in GAME beginSprite (gWideX extra
stage pixels on each side). The camera overlays (HUD) are placed relative to the widened view
(createOverlay): lap counter and score at the right edge, minimap at the left edge, the race logo stays
on the 4:3 stage (its top is part of the 2D stage), and the fade-to-black, red damage flash and bottom
grit strip are scaled to the full width. Before, the fader covered only part of the view, which left the
screen black with a strip of the race showing at the end of a race.

usage: python hw_patch.py <MAIN.dir in> <MAIN.dcr out>
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from dirpatch import DirFile, Names, Script, build_script, assemble, show, disasm, insert_code

src, dst = sys.argv[1], sys.argv[2]
f = DirFile(src)
_, ctx = f.context()
nm = Names(f.chunk(ctx.lnam_id))
N = nm.id

def find_handler(name):
    for sid in ctx.sections:
        if sid < 0:
            continue
        s = Script(f.chunk(sid))
        for i, H in enumerate(s.handlers):
            if nm.names[H.name] == name:
                return sid, s, i
    raise KeyError(name)

def lit(s, kind, value):
    """index of a literal in script s, adding it if missing (kind 1=string, 4=int)."""
    v = value.encode('latin1') + b'\0' if kind == 1 else value
    for i, (t, x) in enumerate(s.literals):
        if t == kind and x == v:
            return i
    s.literals.append([kind, v])
    return len(s.literals) - 1

def local(H, name):
    nid = N(name)
    if nid not in H.locals:
        H.locals.append(nid)
    return H.locals.index(nid)

def add_global(s, name):
    if N(name) not in s.globals:
        s.globals.append(N(name))

def call(fn, nargs, ret=True):
    return [('pusharglist' if ret else 'pusharglistnoret', nargs), ('extcall', N(fn))]

def rect_of(*vals):
    """vals: lists of instructions each pushing one value -> pushes rect(a,b,c,d)."""
    out = []
    for v in vals:
        out += v
    return out + call('rect', 4)

# ---------------------------------------------------------------- doSetScreen / doRestoreScreen
# doSetScreen = full screen, doRestoreScreen = a window (the game's own top-right switch button calls them).
# Both keep the desktop mode. The window is 4:3 (the game's own shape), 3/4 of the screen height, centred.
# gWideX (extra stage pixels drawn on each side in races) is only used in full screen; in the window it is 0.
# A race started in full screen keeps its wide 3D view when switched to the window; its HUD is then moved
# inward to the 4:3 picture (and back out when switching back): see hud_shift below.
def hud_shift(H, s, full):
    """Bytecode: move the HUD of a running race that was started in full screen (3D view gWideX wider on each
    side, gHWRaceWide = that gWideX) to fit the visible picture.  gHWHudShift = how far it is moved now.
        if voidp(gHWRaceWide) then gHWRaceWide = 0
        if voidp(gHWHudShift) then gHWHudShift = 0
        if gHWRaceWide > 0 then
          tD = <0 full | gHWRaceWide window> - gHWHudShift
          if tD <> 0 then
            repeat with tI = 1 to gOverlays.count
              tNm = gOverlays.getPropAt(tI)
              if not (tNm = "ovFader" or tNm = "ovRed" or tNm = "ovGrit" or tNm = "ovLogo") then
                tO = mCamera.overlay[gOverlays[tI]]
                if tO.loc.locH >= 340 + gHWHudShift then tO.loc = tO.loc - point(tD, 0)   -- right half
                else tO.loc = tO.loc + point(tD, 0)                                        -- left half
              end if
            end repeat
            gMapOffset_x = gMapOffset_x + tD        -- the minimap dots (CAR) follow the map
            gHWHudShift = gHWHudShift + tD
          end if
        end if"""
    tD, tI, tNm, tIdx = (local(H, n) for n in ('tD', 'tI', 'tNm', 'tIdx'))
    names = [lit(s, 1, n) for n in ('ovFader', 'ovRed', 'ovGrit', 'ovLogo')]
    g = lambda n: ('getglobal', N(n))
    ov = [g('mCamera'), ('pushsymb', N('overlay')), ('getlocal', tIdx), ('pusharglist', 3), ('objcall', N('getPropRef'))]
    is_full = []
    for k, c in enumerate(names):
        is_full += [('getlocal', tNm), ('pushcons', c), ('eq',)] + ([('or',)] if k else [])
    out = []
    for gl in ('gHWRaceWide', 'gHWHudShift'):
        out += [g(gl), ('pusharglist', 1), ('extcall', N('voidp')), ('jmpifz', 'set_' + gl),
                ('pushzero',), ('setglobal', N(gl)), ('label', 'set_' + gl)]
    out += [g('gHWRaceWide'), ('pushzero',), ('gt',), ('jmpifz', 'hud_end'),
            *([('pushzero',)] if full else [g('gHWRaceWide')]), g('gHWHudShift'), ('sub',), ('setlocal', tD),
            ('getlocal', tD), ('pushzero',), ('nteq',), ('jmpifz', 'hud_end'),
            ('pushint8', 1), ('setlocal', tI),
            ('label', 'hud_top'),
            ('getlocal', tI), g('gOverlays'), ('getobjprop', N('count')), ('lteq',), ('jmpifz', 'hud_done'),
            g('gOverlays'), ('getlocal', tI), ('pusharglist', 2), ('objcall', N('getPropAt')), ('setlocal', tNm),
            *is_full, ('not',), ('jmpifz', 'hud_next'),
            g('gOverlays'), ('getlocal', tI), ('pusharglist', 2), ('objcall', N('getAt')), ('setlocal', tIdx),
            *ov, ('getobjprop', N('loc')), ('getobjprop', N('locH')),
            ('pushint16', 340), g('gHWHudShift'), ('add',), ('gteq',), ('jmpifz', 'hud_left'),
            *ov, *ov, ('getobjprop', N('loc')), ('getlocal', tD), ('pushzero',), ('pusharglist', 2), ('extcall', N('point')),
            ('sub',), ('setobjprop', N('loc')), ('jmp', 'hud_next'),
            ('label', 'hud_left'),
            *ov, *ov, ('getobjprop', N('loc')), ('getlocal', tD), ('pushzero',), ('pusharglist', 2), ('extcall', N('point')),
            ('add',), ('setobjprop', N('loc')),
            ('label', 'hud_next'),
            ('getlocal', tI), ('pushint8', 1), ('add',), ('setlocal', tI),
            ('endrepeat', 'hud_top'),
            ('label', 'hud_done'),
            g('gMapOffset_x'), ('getlocal', tD), ('add',), ('setglobal', N('gMapOffset_x')),
            g('gHWHudShift'), ('getlocal', tD), ('add',), ('setglobal', N('gHWHudShift')),
            ('label', 'hud_end')]
    return out

def screen_handler(name, full):
    sid, s, hi = find_handler(name)
    H = s.handlers[hi]
    tW, tH = (local(H, n) for n in ('tWidth', 'tHeight'))
    wL, wT, wW, wH = (local(H, n) for n in ('winL', 'winT', 'winW', 'winH'))
    fW, fH, fX, fY = (local(H, n) for n in ('fitW', 'fitH', 'fitX', 'fitY'))
    c_proj, c_prim = lit(s, 1, 'Projector'), lit(s, 1, 'primary')
    c_w, c_h = lit(s, 1, 'width'), lit(s, 1, 'height')

    def display_info(key_lit, dest):
        return [('pushcons', c_prim), ('pushcons', key_lit)] + call('baMultiDisplayInfo', 2) + call('integer', 1) + [('setlocal', dest)]

    if full:      # window = whole screen
        place = [('pushzero',), ('setlocal', wL), ('pushzero',), ('setlocal', wT),
                 ('getlocal', tW), ('setlocal', wW), ('getlocal', tH), ('setlocal', wH)]
    else:         # window = 4:3, 3/4 of the screen height, centred
        place = [('getlocal', tH), ('pushint8', 3), ('mul',), ('pushint8', 4), ('div',), ('setlocal', wH),
                 ('getlocal', wH), ('pushint8', 4), ('mul',), ('pushint8', 3), ('div',), ('setlocal', wW),
                 ('getlocal', tW), ('getlocal', wW), ('sub',), ('pushint8', 2), ('div',), ('setlocal', wL),
                 ('getlocal', tH), ('getlocal', wH), ('sub',), ('pushint8', 2), ('div',), ('setlocal', wT)]
    mode = 2 if full else 1
    prog = [
        ('getmovieprop', N('runMode')), ('pushcons', c_proj), ('eq',), ('jmpifz', 'end'),
        *display_info(c_w, tW), *display_info(c_h, tH),
        *place,
        # (the window).titlebarOptions.visible = 0   (the game has its own title bar and drag handle)
        ('getmovieprop', N('window')), ('getchainedprop', N('titlebarOptions')), ('pushzero',), ('setobjprop', N('visible')),
        # fit 800x600 (4:3) into the window:  fitW = winH*4/3 ; fitH = winH
        ('getlocal', wH), ('pushint8', 4), ('mul',), ('pushint8', 3), ('div',), ('setlocal', fW),
        ('getlocal', wH), ('setlocal', fH),
        # if fitW > winW then fitW = winW ; fitH = winW*3/4
        ('getlocal', fW), ('getlocal', wW), ('gt',), ('jmpifz', 'fits'),
        ('getlocal', wW), ('setlocal', fW),
        ('getlocal', wW), ('pushint8', 3), ('mul',), ('pushint8', 4), ('div',), ('setlocal', fH),
        ('label', 'fits'),
        # fitX = (winW - fitW) / 2 ; fitY = (winH - fitH) / 2
        ('getlocal', wW), ('getlocal', fW), ('sub',), ('pushint8', 2), ('div',), ('setlocal', fX),
        ('getlocal', wH), ('getlocal', fH), ('sub',), ('pushint8', 2), ('div',), ('setlocal', fY),
        # (the window).rect = rect(winL, winT, winL + winW, winT + winH)
        ('getmovieprop', N('window')),
        *rect_of([('getlocal', wL)], [('getlocal', wT)],
                 [('getlocal', wL), ('getlocal', wW), ('add',)], [('getlocal', wT), ('getlocal', wH), ('add',)]),
        ('setobjprop', N('rect')),
        # (the window).drawRect = rect(fitX, fitY, fitX + fitW, fitY + fitH)
        ('getmovieprop', N('window')),
        *rect_of([('getlocal', fX)], [('getlocal', fY)],
                 [('getlocal', fX), ('getlocal', fW), ('add',)], [('getlocal', fY), ('getlocal', fH), ('add',)]),
        ('setobjprop', N('drawRect')),
        # widescreen: gWideX = extra stage pixels visible on each side of the 800-wide stage
        #   full screen: gWideX = (tWidth * 600 / tHeight - 800) / 2, at least 0 ; window: gWideX = 0
        *(([('getlocal', tW), ('pushint16', 600), ('mul',), ('getlocal', tH), ('div',), ('pushint16', 800), ('sub',),
            ('pushint8', 2), ('div',), ('setglobal', N('gWideX')),
            ('getglobal', N('gWideX')), ('pushzero',), ('lt',), ('jmpifz', 'wideok'),
            ('pushzero',), ('setglobal', N('gWideX')),
            ('label', 'wideok')]) if full else [('pushzero',), ('setglobal', N('gWideX'))]),
        *hud_shift(H, s, full),
        *([] if full else [('pushzero',), ('pusharglistnoret', 1), ('extcall', N('baHideTaskBar'))]),
        ('pushint8', mode), ('setglobal', N('gWindowModeID')),
        ('pushint8', mode), ('setglobal', N('gHWScreenMode')),
        ('label', 'end'), ('ret',),
    ]
    H.code = assemble(prog); H.lines = b''; H.stack = max(H.stack, 16)
    for g in ('gWideX', 'gWindowModeID', 'gHWScreenMode', 'gHWRaceWide', 'gHWHudShift', 'gOverlays', 'mCamera',
              'gMapOffset_x'):
        add_global(s, g)
    f.replace(sid, build_script(s))

screen_handler('doSetScreen', True)
screen_handler('doRestoreScreen', False)

# doChooseGame sets gWindowModeID = 1 ("windowed") after startMovie already went full screen, so the switch
# button's first click did nothing. Keep the real mode:  if not voidp(gHWScreenMode) then gWindowModeID = gHWScreenMode
sid, s, hi = find_handler('doChooseGame')
H = s.handlers[hi]
ops = disasm(H.code)
site = [ops[k + 1][0] for k in range(len(ops) - 1)
        if ops[k][1] == 'pushint8' and ops[k][2] == 1 and ops[k + 1][1] == 'setglobal' and ops[k + 1][2] == N('gWindowModeID')]
assert len(site) == 1, site
pos = next(p for p, op, arg in ops if p > site[0])
new = assemble([('getglobal', N('gHWScreenMode')), ('pusharglist', 1), ('extcall', N('voidp')), ('not',), ('jmpifz', 'keep'),
                ('getglobal', N('gHWScreenMode')), ('setglobal', N('gWindowModeID')), ('label', 'keep')])
H.code = insert_code(H.code, pos, new); H.lines = b''; H.stack = max(H.stack, 8)
add_global(s, 'gHWScreenMode')
f.replace(sid, build_script(s))

# ---------------------------------------------------------------- widescreen race view
# GAME behaviour, beginSprite: right after "sprite(spriteNum).locH = 2000" (the 3D view is parked off stage) add
#   sprite(spriteNum).rect = rect(sprite.left - gWideX, sprite.top, sprite.right + gWideX, sprite.bottom)
# It must happen here, before the 3D renderer starts: resizing the 3D sprite later breaks its rendering.
done = False
for sid in ctx.sections:
    if sid < 0 or done:
        continue
    s = Script(f.chunk(sid))
    for H in s.handlers:
        if nm.names[H.name] != 'beginSprite' or N('spriteNum') not in s.props or N('gWorldSpriteNum') not in s.globals:
            continue
        ops = disasm(H.code)
        for k in range(1, len(ops)):
            p, op, arg = ops[k]
            if op == 'setobjprop' and arg == N('locH') and ops[k - 1][1] == 'pushint16' and ops[k - 1][2] == 2000:
                spr = [('getprop', N('spriteNum')), ('pusharglist', 1), ('extcall', N('sprite'))]
                WX = [('getglobal', N('gWideX'))]
                new = assemble(spr + spr + [('getobjprop', N('left'))] + WX + [('sub',)]
                               + spr + [('getobjprop', N('top'))]
                               + spr + [('getobjprop', N('right'))] + WX + [('add',)]
                               + spr + [('getobjprop', N('bottom'))]
                               + [('pusharglist', 4), ('extcall', N('rect')), ('setobjprop', N('rect'))]
                               # gHWRaceWide = gWideX ; gHWHudShift = 0   (HUD bookkeeping for mode switches)
                               + WX + [('setglobal', N('gHWRaceWide')), ('pushzero',), ('setglobal', N('gHWHudShift'))])
                pos = ops[k + 1][0]
                H.code = insert_code(H.code, pos, new); H.lines = b''; H.stack = max(H.stack, 20)
                for gl in ('gWideX', 'gHWRaceWide', 'gHWHudShift'):
                    add_global(s, gl)
                f.replace(sid, build_script(s))
                done = True
                break
        if done:
            break
assert done, 'race 3D view code not found'

# createOverlay: race HUD (3D camera overlays, positions relative to the widened 3D view)
#  * the fade-to-black, red damage flash and bottom grit strip cover the whole width:
#      they stay at x = 0 and are scaled up:  overlay.scale = max(1, float(800 + 2*gWideX) / 800)
#      (the art is 800 pixels wide; the texture itself may be wider, padded to a power of two)
#    (before, the fader was only moved right, so at the end of a race a strip on the left stayed visible)
#  * the race logo stays where it was on the 4:3 stage (tPos + gWideX): its top rows are part of the 2D
#    stage above the 3D view, so the two halves must line up
#  * other HUD items on the left half (minimap) stay at the left edge of the screen,
#    items on the right half (lap counter, score) move to the right edge:  tPos = tPos + point(2*gWideX, 0)
#  The minimap dots (CAR behaviour) use the minimap's own position, so they need no change.
sid, s, hi = find_handler('createOverlay')
H = s.handlers[hi]
args = [nm.names[a] for a in H.args]
pcam, pname, ppos = args.index('tCam'), args.index('tName'), args.index('tPos')
lT, l1 = [nm.names[a] for a in H.locals].index('T'), [nm.names[a] for a in H.locals].index('t1')
full = local(H, 'tFull')
ops = disasm(H.code)
# after "tCam.overlay[t1].blend = tBlend" (setobjprop blend), before gOverlays.addProp(...)
after_blend = next(ops[k + 1][0] for k, (p, op, arg) in enumerate(ops) if op == 'setobjprop' and arg == N('blend'))
post = assemble([
    ('getlocal', full), ('jmpifz', 'skip'),
    ('getparam', pcam), ('pushsymb', N('overlay')), ('getlocal', l1), ('pusharglist', 3), ('objcall', N('getPropRef')),
    ('pushint8', 1),
    ('pushint16', 800), ('getglobal', N('gWideX')), ('pushint8', 2), ('mul',), ('add',), ('pusharglist', 1), ('extcall', N('float')),
    ('pushint16', 800), ('div',),
    ('pusharglist', 2), ('extcall', N('max')),
    ('setobjprop', N('scale')),
    ('label', 'skip'),
])
H.code = insert_code(H.code, after_blend, post)
c_fader, c_red, c_grit = lit(s, 1, 'ovFader'), lit(s, 1, 'ovRed'), lit(s, 1, 'ovGrit')
c_logo = lit(s, 1, 'ovLogo')
pre = assemble([
    ('getparam', pname), ('pushcons', c_fader), ('eq',),
    ('getparam', pname), ('pushcons', c_red), ('eq',), ('or',),
    ('getparam', pname), ('pushcons', c_grit), ('eq',), ('or',), ('setlocal', full),
    # the race logo's top 28 rows are drawn by the 2D stage above the 3D view, so it stays with the 4:3 stage
    ('getparam', pname), ('pushcons', c_logo), ('eq',), ('jmpifz', 'notlogo'),
    ('getparam', ppos), ('getglobal', N('gWideX')), ('pushzero',), ('pusharglist', 2),
    ('extcall', N('point')), ('add',), ('setparam', ppos), ('jmp', 'done'),
    ('label', 'notlogo'),
    ('getlocal', full), ('not',), ('jmpifz', 'done'),
    ('getparam', ppos), ('getobjprop', N('locH')), ('pushint16', 340), ('gteq',), ('jmpifz', 'done'),
    ('getparam', ppos), ('getglobal', N('gWideX')), ('pushint8', 2), ('mul',), ('pushzero',), ('pusharglist', 2),
    ('extcall', N('point')), ('add',), ('setparam', ppos),
    ('label', 'done'),
])
H.code = insert_code(H.code, 0, pre); H.lines = b''; H.stack = max(H.stack, 16)
add_global(s, 'gWideX')
f.replace(sid, build_script(s))

# ---------------------------------------------------------------- doEndGame: the race is over, its HUD is gone
sid, s, hi = find_handler('doEndGame')
H = s.handlers[hi]
H.code = insert_code(H.code, 0, assemble([('pushzero',), ('setglobal', N('gHWRaceWide'))])); H.lines = b''
add_global(s, 'gHWRaceWide')
f.replace(sid, build_script(s))

# ---------------------------------------------------------------- startMovie: open in full screen
sid, s, hi = find_handler('startMovie')
H = s.handlers[hi]
assert H.code[-1] == 0x01, 'startMovie should end with ret'
H.code = H.code[:-1] + assemble([('pusharglistnoret', 0), ('extcall', N('doSetScreen')), ('ret',)])
H.lines = b''
f.replace(sid, build_script(s))

f.replace(ctx.lnam_id, nm.build())
f.save(dst)
print('wrote', dst)
