"""BNDL v6 reader/writer. Layout: 'BNDL', u32 6, u32 A (type-string offset), u32 B (offset-table offset), both relative to 0x14+4n, u32 n,
u32 sizes[n], NUL-terminated names padded to 4, type string (padded), u32 offsets[n] (relative to 0x14+4n)."""
import struct
def read(b):
    m, v, A, B, n = struct.unpack_from('<4s4I', b); assert m == b'BNDL' and v == 6
    sizes = list(struct.unpack_from(f'<{n}I', b, 0x14))
    base = 0x14 + 4 * n
    offs = list(struct.unpack_from(f'<{n}I', b, base + B))
    names = [b[base + o:b.index(b'\0', base + o)] for o in offs]
    typ = b[base + A:b.index(b'\0', base + A)]
    return names, sizes, typ
def pad4(x): return x + b'\0' * ((-len(x)) & 3)
def write(names, sizes, typ):
    n = len(names); base = 0x14 + 4 * n
    blob = b''; offs = []
    for nm in names:
        offs.append(len(blob)); blob += pad4(nm + b'\0')
    A = len(blob); tb = pad4(typ + b'\0'); B = A + len(tb)
    return struct.pack('<4s4I', b'BNDL', 6, A, B, n) + struct.pack(f'<{n}I', *sizes) + blob + tb + struct.pack(f'<{n}I', *offs)
