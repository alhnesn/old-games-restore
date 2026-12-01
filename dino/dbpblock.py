"""Parse a DarkBASIC Professional program block (_virtual.dat), following CEXEBlock::Load
(https://github.com/TheGameCreators/Dark-Basic-Pro, DBProCompiler/DBPCompiler/EXEBlock.cpp)."""
import struct


class Block:
    def __init__(self, data):
        self.d = data
        self.p = 0
        v = self.u32
        self.mode, self.width, self.height, self.depth = v(), v(), v(), v()
        self.appname = self.d[self.p:self.p + 256]; self.p += 256   # fixed 256 bytes
        n = v(); self.dll_index = self.arr(n); self.dlls = self.strs(n); self.dll_loaded = self.arr(n)
        n = v(); self.ref_pos = self.arr(n); self.ref_type = self.arr(n); self.ref_index = self.arr(n)
        n = v(); self.errors = self.strs(n)
        n = v(); self.mcb_off = self.p; self.mcb = self.d[self.p:self.p + n]; self.p += n
        n = v(); self.cmd_dll = self.arr(n); self.cmds = self.strs(n)
        n = v(); self.strings = self.strs(n)
        self.rest_off = self.p

    def u32(self):
        x = struct.unpack_from('<I', self.d, self.p)[0]; self.p += 4; return x

    def arr(self, n):
        if n == 0:
            return []
        x = list(struct.unpack_from('<%dI' % n, self.d, self.p)); self.p += 4 * n; return x

    def bytes_arr(self):
        n = self.u32(); x = self.d[self.p:self.p + n]; self.p += n; return x

    def strs(self, n):
        out = []
        for _ in range(n):
            ln = self.u32()
            out.append(self.d[self.p:self.p + ln].decode('latin1') if ln else '')
            self.p += ln
        return out
