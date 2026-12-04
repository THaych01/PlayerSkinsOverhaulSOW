"""strdb.py - read/patch the game's string table (database\\string\\<locale>\\string.strdb, SKDB v9).

Layout: 'SKDB', u32 9, u32 index offset (0x1c), u32 index count, u32 index2 count (0), u32 string chars (UTF-16 units),
u32 trailing blob size (0); index = {u32 key hash, u32 char index} sorted by hash; then the UTF-16LE strings, each
NUL-terminated. Key hash = the engine name hash (same as record names): h = h*0x397 + T[c], T = hashtable.bin.
"""
import os, struct

_T = struct.unpack('256b', open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hashtable.bin'), 'rb').read())


def name_hash(s):
    v = 0
    for ch in s.encode():
        v = (v * 0x397 + _T[ch]) & 0xffffffff
    return v


def read(d):
    mg, ver, io, ic, i2, sc, tb = struct.unpack_from('<4s6I', d, 0)
    if mg != b'SKDB' or ver != 9 or io != 0x1c or i2 != 0 or tb != 0 or len(d) != io + 8 * ic + 2 * sc:
        raise ValueError('not a plain SKDB v9 string table')
    idx = [struct.unpack_from('<II', d, io + 8 * i) for i in range(ic)]
    return idx, d[io + 8 * ic:]


def text(d, key):
    idx, sb = read(d)
    for h, ci in idx:
        if h == key:
            e = 2 * ci
            while sb[e:e + 2] != b'\0\0':
                e += 2
            return sb[2 * ci:e].decode('utf-16le')
    return None


def add(d, entries):
    """entries: {key name: text}. New keys only (refuses to replace an existing one)."""
    idx, sb = read(d)
    have = {h for h, _ in idx}
    extra = bytearray()
    for name, txt in entries.items():
        h = name_hash(name)
        if h in have:
            raise ValueError(f'{name} ({h:#x}) already exists in the string table')
        idx.append((h, (len(sb) + len(extra)) // 2))
        extra += txt.encode('utf-16le') + b'\0\0'
    idx.sort()
    sb = sb + bytes(extra)
    out = struct.pack('<4s6I', b'SKDB', 9, 0x1c, len(idx), 0, len(sb) // 2, 0)
    out += b''.join(struct.pack('<II', h, ci) for h, ci in idx) + sb
    return out
