"""dirpatch - read and modify Macromedia/Adobe Director movies (.dir, uncompressed RIFX/XFIR) at the
Lingo bytecode level, so game scripts can be fixed without Director itself.

Formats follow ProjectorRays (MPL-2.0, https://github.com/ProjectorRays/ProjectorRays):
container = RIFX/XFIR with imap -> mmap (chunk table); Lingo chunks (Lctx/LctX, Lnam, Lscr) are big-endian.

Modified chunks are appended to the end of the file and their mmap entry is repointed, so every other
chunk stays byte-identical.
"""
import struct

def fourcc(s):
    return struct.unpack('>I', s.encode('latin1'))[0]

def fourcc_str(v):
    return struct.pack('>I', v).decode('latin1')


class DirFile:
    def __init__(self, path):
        self.data = bytearray(open(path, 'rb').read())
        magic = bytes(self.data[0:4])
        if magic == b'XFIR':
            self.e = '<'
        elif magic == b'RIFX':
            self.e = '>'
        else:
            raise ValueError('not an uncompressed Director file: %r' % magic)
        self.codec = fourcc_str(self.u32(8))
        # imap follows the 12-byte RIFX header
        imap_off = 12
        assert self.tag(imap_off) == 'imap', self.tag(imap_off)
        self.mmap_off = self.u32(imap_off + 8 + 4)
        assert self.tag(self.mmap_off) == 'mmap'
        m = self.mmap_off + 8
        self.mm_header_len, self.mm_entry_len = struct.unpack(self.e + 'hh', self.data[m:m + 4])
        self.mm_count_max, self.mm_count_used = struct.unpack(self.e + 'ii', self.data[m + 4:m + 12])
        self.entries = []
        p = m + self.mm_header_len
        for i in range(self.mm_count_used):
            fcc, ln, off, flags, unk, nxt = struct.unpack(self.e + 'IIIhhi', self.data[p:p + 20])
            self.entries.append([fourcc_str(fcc), ln, off, flags, unk, nxt])
            p += self.mm_entry_len

    # --- raw helpers
    def u32(self, off):
        return struct.unpack(self.e + 'I', self.data[off:off + 4])[0]

    def tag(self, off):
        return fourcc_str(self.u32(off))

    def ids(self, tag):
        return [i for i, e in enumerate(self.entries) if e[0] == tag]

    def chunk(self, cid):
        tag, ln, off = self.entries[cid][:3]
        assert self.tag(off) == tag, (cid, tag, self.tag(off))
        return bytes(self.data[off + 8:off + 8 + ln])

    def replace(self, cid, body):
        """Append new chunk body at end of file and repoint the mmap entry."""
        tag = self.entries[cid][0]
        if len(self.data) % 2:
            self.data += b'\0'
        off = len(self.data)
        self.data += struct.pack(self.e + 'II', fourcc(tag), len(body)) + body
        if len(body) % 2:
            self.data += b'\0'
        self.entries[cid][1] = len(body)
        self.entries[cid][2] = off

    def save(self, path):
        p = self.mmap_off + 8 + self.mm_header_len
        for e in self.entries:
            struct.pack_into(self.e + 'IIIhhi', self.data, p, fourcc(e[0]), *e[1:])
            p += self.mm_entry_len
        struct.pack_into(self.e + 'I', self.data, 4, len(self.data) - 8)   # RIFX length
        self.entries[0][1] = len(self.data) - 8
        p = self.mmap_off + 8 + self.mm_header_len
        struct.pack_into(self.e + 'I', self.data, p + 4, len(self.data) - 8)
        open(path, 'wb').write(self.data)

    # --- Lingo
    def context(self):
        cids = self.ids('Lctx') + self.ids('LctX')
        assert len(cids) == 1, cids
        return cids[0], LingoContext(self.chunk(cids[0]))


class LingoContext:
    def __init__(self, b):
        self.raw = b
        (self.unknown0, self.unknown1, self.entry_count, self.entry_count2, self.entries_offset) = struct.unpack('>iiIIH', b[:18])
        self.lnam_id = struct.unpack('>i', b[32:36])[0]
        self.sections = []   # script number (1-based) -> section id
        p = self.entries_offset
        for i in range(self.entry_count):
            u0, sid, u1, u2 = struct.unpack('>iiHH', b[p:p + 12])
            self.sections.append(sid)
            p += 12


class Names:
    def __init__(self, b):
        self.raw = b
        self.unknown0, self.unknown1, self.len1, self.len2, self.off, self.count = struct.unpack('>iiIIHH', b[:20])
        self.names = []
        p = self.off
        for i in range(self.count):
            n = b[p]
            self.names.append(b[p + 1:p + 1 + n].decode('latin1'))
            p += 1 + n

    def id(self, name, add=True):
        low = [n.lower() for n in self.names]
        if name.lower() in low:
            return low.index(name.lower())
        if not add:
            raise KeyError(name)
        self.names.append(name)
        return len(self.names) - 1

    def build(self):
        body = b''.join(bytes([len(n)]) + n.encode('latin1') for n in self.names)
        n = len(body)   # len1/len2 = size of the name data (chunk minus the 20-byte header)
        hdr = struct.pack('>iiIIHH', self.unknown0, self.unknown1, n, n, self.off, len(self.names))
        return hdr + self.raw[20:self.off] + body


class Handler:
    pass


class Script:
    """Compiled Lingo script (Lscr). Version >= 850 (Director 8.5+) handler records are 46 bytes."""
    def __init__(self, b, version=1150):
        self.raw = b
        self.version = version
        h = struct.unpack
        self.total_len, self.total_len2, self.header_len, self.script_number = h('>IIHH', b[8:20])
        self.flags = h('>I', b[38:42])[0]
        (self.hv_count, self.hv_off, self.hv_size, self.prop_count, self.prop_off, self.glob_count, self.glob_off,
         self.hand_count, self.hand_off, self.lit_count, self.lit_off, self.litdata_count, self.litdata_off) = \
            h('>HIIHIHIHIHIII', b[50:92])
        self.props = list(h('>%dh' % self.prop_count, b[self.prop_off:self.prop_off + 2 * self.prop_count]))
        self.globals = list(h('>%dh' % self.glob_count, b[self.glob_off:self.glob_off + 2 * self.glob_count]))
        rec = 46 if version >= 850 else 42
        self.handlers = []
        for i in range(self.hand_count):
            p = self.hand_off + i * rec
            H = Handler()
            (H.name, H.vector_pos, H.code_len, H.code_off, H.argc, H.arg_off, H.localc, H.local_off,
             H.globc, H.glob_off, H.unk1, H.unk2, H.linec, H.line_off) = h('>hHIIHIHIHIIHHI', b[p:p + 42])
            H.stack = h('>I', b[p + 42:p + 46])[0] if rec == 46 else 0
            H.code = b[H.code_off:H.code_off + H.code_len]
            H.args = list(h('>%dH' % H.argc, b[H.arg_off:H.arg_off + 2 * H.argc]))
            H.locals = list(h('>%dH' % H.localc, b[H.local_off:H.local_off + 2 * H.localc]))
            H.hglobals = list(h('>%dH' % H.globc, b[H.glob_off:H.glob_off + 2 * H.globc]))
            H.lines = b[H.line_off:H.line_off + H.linec] if H.linec else b''
            self.handlers.append(H)
        self.literals = []   # (type, value) type 1=string 4=int 9=float
        for i in range(self.lit_count):
            p = self.lit_off + i * 8
            t, o = h('>II', b[p:p + 8])
            if t == 4:
                v = o
            else:
                q = self.litdata_off + o
                n = h('>I', b[q:q + 4])[0]
                v = b[q + 4:q + 4 + n]
            self.literals.append([t, v])

    def layout(self):
        """Describe section order/offsets of the original chunk (for checking the writer)."""
        parts = [('header', 0, self.header_len), ('hvectors', self.hv_off, self.hv_size),
                 ('props', self.prop_off, 2 * self.prop_count), ('globals', self.glob_off, 2 * self.glob_count),
                 ('handler records', self.hand_off, self.hand_count * 46),
                 ('literal records', self.lit_off, self.lit_count * 8),
                 ('literal data', self.litdata_off, self.litdata_count)]
        for i, H in enumerate(self.handlers):
            parts += [('h%d code' % i, H.code_off, H.code_len), ('h%d args' % i, H.arg_off, 2 * H.argc),
                      ('h%d locals' % i, H.local_off, 2 * H.localc), ('h%d globals' % i, H.glob_off, 2 * H.globc),
                      ('h%d lines' % i, H.line_off, H.linec)]
        return sorted(parts, key=lambda x: x[1])


def _pad(b):
    return b + (b'\0' if len(b) % 2 else b'')


def build_script(s):
    """Serialize a Script back to an Lscr chunk using Director's own section order."""
    out = bytearray(s.raw[:s.header_len])
    out += struct.pack('>%dh' % len(s.props), *s.props)
    prop_off = s.header_len
    glob_off = len(out)
    out += struct.pack('>%dh' % len(s.globals), *s.globals)
    hand_off = len(out)
    out += b'\0' * (46 * len(s.handlers))
    recs = []
    for H in s.handlers:
        code_off = len(out); out += _pad(bytes(H.code))
        arg_off = len(out); out += struct.pack('>%dH' % len(H.args), *H.args)
        local_off = len(out); out += struct.pack('>%dH' % len(H.locals), *H.locals)
        glob2_off = len(out); out += struct.pack('>%dH' % len(H.hglobals), *H.hglobals)
        line_off = len(out); out += _pad(bytes(H.lines))
        recs.append(struct.pack('>hHIIHIHIHIIHHII', H.name, H.vector_pos, len(H.code), code_off,
                                len(H.args), arg_off, len(H.locals), local_off, len(H.hglobals), glob2_off,
                                H.unk1, H.unk2, len(H.lines), line_off, H.stack))
    out[hand_off:hand_off + 46 * len(recs)] = b''.join(recs)
    lit_off = len(out)
    out += b'\0' * (8 * len(s.literals))
    litdata_off = len(out)
    data = bytearray()
    recs = []
    for t, v in s.literals:
        if t == 4:
            recs.append(struct.pack('>II', t, v))
        else:
            recs.append(struct.pack('>II', t, len(data)))
            data += _pad(struct.pack('>I', len(v)) + v)
    out[lit_off:lit_off + 8 * len(recs)] = b''.join(recs)
    out += data
    hv_off = len(out)
    out += s.raw[s.hv_off:]          # handler vectors (kept as-is)
    struct.pack_into('>II', out, 8, len(out), len(out))
    struct.pack_into('>HIIHIHIHIHIII', out, 50, s.hv_count, hv_off, s.hv_size, len(s.props), prop_off,
                     len(s.globals), glob_off, len(s.handlers), hand_off, len(s.literals), lit_off,
                     len(data), litdata_off)
    return bytes(out)


OPS = {0x01: 'ret', 0x02: 'retfactory', 0x03: 'pushzero', 0x04: 'mul', 0x05: 'add', 0x06: 'sub', 0x07: 'div',
       0x08: 'mod', 0x09: 'inv', 0x0a: 'joinstr', 0x0b: 'joinpadstr', 0x0c: 'lt', 0x0d: 'lteq', 0x0e: 'nteq',
       0x0f: 'eq', 0x10: 'gt', 0x11: 'gteq', 0x12: 'and', 0x13: 'or', 0x14: 'not', 0x15: 'containsstr',
       0x16: 'contains0str', 0x17: 'getchunk', 0x18: 'hilitechunk', 0x19: 'ontospr', 0x1a: 'intospr',
       0x1b: 'getfield', 0x1c: 'starttell', 0x1d: 'endtell', 0x1e: 'pushlist', 0x1f: 'pushproplist', 0x21: 'swap',
       0x41: 'pushint8', 0x42: 'pusharglistnoret', 0x43: 'pusharglist', 0x44: 'pushcons', 0x45: 'pushsymb',
       0x46: 'pushvarref', 0x48: 'getglobal2', 0x49: 'getglobal', 0x4a: 'getprop', 0x4b: 'getparam',
       0x4c: 'getlocal', 0x4e: 'setglobal2', 0x4f: 'setglobal', 0x50: 'setprop', 0x51: 'setparam', 0x52: 'setlocal',
       0x53: 'jmp', 0x54: 'endrepeat', 0x55: 'jmpifz', 0x56: 'localcall', 0x57: 'extcall', 0x58: 'objcallv4',
       0x59: 'put', 0x5a: 'putchunk', 0x5b: 'deletechunk', 0x5c: 'get', 0x5d: 'set', 0x5f: 'getmovieprop',
       0x60: 'setmovieprop', 0x61: 'getobjprop', 0x62: 'setobjprop', 0x63: 'tellcall', 0x64: 'peek', 0x65: 'pop',
       0x66: 'thebuiltin', 0x67: 'objcall', 0x6d: 'pushchunkvarref', 0x6e: 'pushint16', 0x6f: 'pushint32',
       0x70: 'getchainedprop', 0x71: 'pushfloat32', 0x72: 'gettoplevelprop', 0x73: 'newobj'}
OPNUM = {v: k for k, v in OPS.items()}
NAME_ARG = {'pushsymb', 'getglobal', 'getglobal2', 'setglobal', 'setglobal2', 'getprop', 'setprop', 'extcall',
            'getmovieprop', 'setmovieprop', 'getobjprop', 'setobjprop', 'thebuiltin', 'objcall', 'getchainedprop',
            'gettoplevelprop', 'pushvarref', 'tellcall', 'newobj', 'objcallv4'}


def disasm(code):
    out, p = [], 0
    while p < len(code):
        op = code[p]
        base = op if op < 0x40 else 0x40 + op % 0x40
        if op >= 0xc0:
            arg = struct.unpack('>i', code[p + 1:p + 5])[0]; n = 5
        elif op >= 0x80:
            fmt = '>h' if base in (0x41, 0x6e) else '>H'
            arg = struct.unpack(fmt, code[p + 1:p + 3])[0]; n = 3
        elif op >= 0x40:
            arg = struct.unpack('>b' if base == 0x41 else '>B', code[p + 1:p + 2])[0]; n = 2
        else:
            arg = None; n = 1
        out.append((p, OPS.get(base, 'op%02x' % base), arg))
        p += n
    return out


def show(H, names, literals, hidx=None):
    lines = []
    for p, op, arg in disasm(H.code):
        note = ''
        if op in NAME_ARG and arg is not None and 0 <= arg < len(names):
            note = names[arg]
        elif op == 'pushcons':
            t, v = literals[arg]; note = repr(v if t == 4 else v.rstrip(b'\0').decode('latin1') if t == 1 else v)
        elif op in ('getlocal', 'setlocal') and arg // 1 < len(H.locals) * 8:
            idx = arg // (8 if True else 1)
            note = names[H.locals[idx]] if idx < len(H.locals) else ''
        elif op in ('getparam', 'setparam'):
            idx = arg // 8
            note = names[H.args[idx]] if idx < len(H.args) else ''
        elif op in ('localcall',) and hidx is not None:
            note = 'handler %d' % arg
        elif op in ('jmp', 'jmpifz'):
            note = '-> %d' % (p + arg)
        elif op == 'endrepeat':
            note = '-> %d' % (p - arg)
        lines.append('%5d  %-18s %-6s %s' % (p, op, '' if arg is None else arg, note))
    return '\n'.join(lines)


def assemble(prog):
    """prog: list of tuples (op,) / (op, int_arg) / ('label', name) / ('jmp'|'jmpifz', label).
    Arguments are encoded in the smallest width (1, 2 or 4 bytes)."""
    # two passes for jump offsets
    def enc(op, arg):
        base = OPNUM[op]
        if arg is None:
            return bytes([base])
        if -128 <= arg <= 127 if base in (0x41,) else 0 <= arg <= 255:
            return bytes([base]) + struct.pack('>b' if base == 0x41 else '>B', arg)
        if -32768 <= arg <= 32767 if base in (0x41, 0x6e) else 0 <= arg <= 65535:
            return bytes([base + 0x40]) + struct.pack('>h' if base in (0x41, 0x6e) else '>H', arg)
        return bytes([base + 0x80]) + struct.pack('>i', arg)
    labels, pos = {}, 0
    for it in prog:
        if it[0] == 'label':
            labels[it[1]] = pos
        elif it[0] in ('jmp', 'jmpifz', 'endrepeat'):
            pos += 3          # always 2-byte offsets for jumps
        else:
            pos += len(enc(it[0], it[1] if len(it) > 1 else None))
    out = bytearray()
    for it in prog:
        if it[0] == 'label':
            continue
        if it[0] in ('jmp', 'jmpifz', 'endrepeat'):
            target = labels[it[1]]
            off = target - len(out) if it[0] != 'endrepeat' else len(out) - target
            out += bytes([OPNUM[it[0]] + 0x40]) + struct.pack('>H', off & 0xffff)
        else:
            out += enc(it[0], it[1] if len(it) > 1 else None)
    return bytes(out)


def insert_code(code, pos, new):
    """Insert bytecode `new` before offset `pos`, fixing relative jumps that cross the insertion point."""
    out = bytearray(code[:pos]) + new + bytearray(code[pos:])
    n = len(new)
    for p, op, arg in disasm(bytes(code)):
        if op not in ('jmp', 'jmpifz', 'endrepeat'):
            continue
        target = p + arg if op != 'endrepeat' else p - arg
        np_ = p + (n if p >= pos else 0)
        nt = target + (n if target >= pos else 0) if op != 'endrepeat' else target + (n if target >= pos else 0)
        # a jump to exactly `pos` from before keeps pointing at the inserted code start
        newarg = (nt - np_) if op != 'endrepeat' else (np_ - nt)
        width = 3 if code[p] >= 0x80 else 2
        if width == 3:
            struct.pack_into('>H', out, np_ + 1, newarg & 0xffff)
        else:
            assert 0 <= newarg <= 255, 'short jump overflow'
            out[np_ + 1] = newarg
    return bytes(out)


def contexts(f):
    """All (context chunk id, LingoContext, Names) in a movie (one per cast that has scripts)."""
    out = []
    for cid in f.ids('Lctx') + f.ids('LctX'):
        ctx = LingoContext(f.chunk(cid))
        out.append((cid, ctx, Names(f.chunk(ctx.lnam_id))))
    return out


def find_handler(f, name):
    """-> (names, script section id, Script, handler index) for the first handler called `name`."""
    for cid, ctx, nm in contexts(f):
        for sid in ctx.sections:
            if sid < 0:
                continue
            s = Script(f.chunk(sid))
            for i, H in enumerate(s.handlers):
                if nm.names[H.name].lower() == name.lower():
                    return ctx, nm, sid, s, i
    raise KeyError(name)
