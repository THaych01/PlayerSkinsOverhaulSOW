#!/usr/bin/env python3
"""
arch06.py - reader/extractor for Middle-earth: Shadow of War .arch06 (LTAR v4) archives.

Format (little-endian), reverse engineered from the retail archives:

  Header (0x30 bytes)
    0x00 char[4] magic        'LTAR'
    0x04 u32     version      4
    0x08 u32     nameTableSize
    0x0C u32     folderCount
    0x10 u32     fileCount
    0x14 u32     unknown      always 1 so far
    0x18 u8[24]  reserved     zero

  Name table   (nameTableSize bytes at 0x30) - NUL-terminated strings, referenced by byte offset.
                Offset 0 is the empty string (root folder).

  File table   (fileCount * 30 bytes)
    u32 nameOffset
    u64 dataOffset           absolute offset in the .arch06
    u64 storedSize           bytes on disk incl. block headers (may include trailing pad)
    u64 size                 uncompressed size
    u8  compressed           1 = block-compressed
    u8  unk                  9 in every retail file seen

  Folder table (folderCount * 16 bytes)
    u32 nameOffset           full path, e.g. 'worlds\\retail\\island'
    i32 firstSubfolder       folder index or -1
    i32 nextSibling          folder index or -1
    u32 fileCount            files belonging to this folder are consumed
                             sequentially from the file table in folder-index order

  Padding / unknown region until first dataOffset (zero-filled in samples).

  File data: sequence of blocks, each
    u32 compressedSize, u32 uncompressedSize, then compressedSize bytes.
    compressedSize == uncompressedSize -> stored raw; else Oodle (Kraken/Mermaid/...) stream.
    Blocks decode to at most 64 KiB (0x10000) each and are padded with 'X' (0x58)
    to a 4-byte boundary relative to the file's dataOffset.
"""
import ctypes, os, struct, sys, argparse, fnmatch

HERE = os.path.dirname(os.path.abspath(__file__))
_ooz = None


class _Dec:
    pass


def ooz():
    """Return an object with .dec(src, srclen, dstbuf, dstlen) -> bytes written.

    Preference order:
      1. The game's own oo2core_5_win64.dll (Windows: ctypes.WinDLL; Linux: linoodle PE loader).
         Handles every Oodle codec the game uses, including the legacy type-2 blocks in .bndl files.
      2. ooz (open-source) - Kraken/Mermaid/Leviathan only.
    """
    global _ooz
    if _ooz is not None:
        return _ooz
    d = _Dec()
    dll = os.environ.get('OODLE_DLL')
    try:
        if os.name == 'nt':
            cand = [dll] if dll else [os.path.join(HERE, 'oo2core_5_win64.dll'),
                                      os.path.join(HERE, '..', 'x64', 'oo2core_5_win64.dll'),
                                      r'C:\Program Files (x86)\Steam\steamapps\common\ShadowOfWar\x64\oo2core_5_win64.dll']
            lib = next(ctypes.WinDLL(c) for c in cand if c and os.path.exists(c))
        else:
            ldir = os.path.join(HERE, 'linoodle', 'build')
            cwd = os.getcwd(); os.chdir(ldir)  # linoodle loads the DLL from the cwd
            try:
                lib = ctypes.CDLL(os.path.join(ldir, 'liblinoodle.so'))
            finally:
                os.chdir(cwd)
        f = lib.OodleLZ_Decompress
        f.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t] + [ctypes.c_int64] * 3 + \
                     [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                      ctypes.c_size_t, ctypes.c_int64]
        f.restype = ctypes.c_int64
        d.dec = lambda s, sl, b, bl: f(s, sl, b, bl, 1, 0, 0, None, 0, None, None, None, 0, 3)
        c = lib.OodleLZ_Compress
        c.argtypes = [ctypes.c_int64, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_int64,
                      ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t]
        c.restype = ctypes.c_int64
        d.comp = lambda raw, out: c(8, raw, len(raw), out, 4, None, 0, 0, None, 0)   # 8 = Kraken, 4 = Normal
        d.name = 'oodle-dll'
    except Exception as ex:
        lib = ctypes.CDLL(os.path.join(HERE, 'ooz', 'libooz.so'))
        f = lib._Z17Kraken_DecompressPKhmPhm
        f.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t]
        f.restype = ctypes.c_int
        d.dec = f
        d.name = 'ooz'
        print(f'note: Oodle DLL unavailable ({ex}); using ooz, legacy blocks will fail', file=sys.stderr)
    _ooz = d
    return d


class Entry:
    __slots__ = ('path', 'offset', 'stored', 'size', 'compressed', 'unk', 'index')

    def __repr__(self):
        return f'<{self.path} off={self.offset:#x} stored={self.stored} size={self.size}>'


class Arch06:
    def __init__(self, path):
        self.path = path
        self.f = open(path, 'rb')
        hdr = self.f.read(0x30)
        magic, ver, nts, nfold, nfile, self.unk = struct.unpack_from('<4s5I', hdr)
        if magic != b'LTAR':
            raise ValueError(f'{path}: not an LTAR archive ({magic!r})')
        if ver != 4:
            print(f'warning: version {ver} (expected 4)', file=sys.stderr)
        names = self.f.read(nts)
        nm = lambda o: names[o:names.index(b'\0', o)].decode('utf-8', 'replace')
        raw = self.f.read(nfile * 30)
        files = []
        for i in range(nfile):
            no, off, st, sz, c, u = struct.unpack_from('<IQQQBB', raw, i * 30)
            e = Entry(); e.path = nm(no); e.offset = off; e.stored = st; e.size = sz
            e.compressed = c; e.unk = u; e.index = i
            files.append(e)
        raw = self.f.read(nfold * 16)
        self.folders = []
        k = 0
        for i in range(nfold):
            no, sub, sib, cnt = struct.unpack_from('<IiiI', raw, i * 16)
            folder = nm(no)
            self.folders.append((folder, sub, sib, cnt))
            for e in files[k:k + cnt]:
                e.path = (folder + '\\' + e.path) if folder else e.path
            k += cnt
        if k != nfile:
            print(f'warning: folders claim {k} files, table has {nfile}', file=sys.stderr)
        self.files = files
        self.table_end = 0x30 + nts + nfile * 30 + nfold * 16

    def read(self, e):
        self.f.seek(e.offset)
        data = self.f.read(e.stored)
        if not e.compressed:
            return data[:e.size]
        out = bytearray()
        p = 0
        lib = ooz()
        while len(out) < e.size:
            csz, usz = struct.unpack_from('<II', data, p); p += 8
            chunk = data[p:p + csz]; p += csz
            p = (p + 3) & ~3  # blocks padded with 'X' to 4-byte alignment
            if csz == usz:
                out += chunk
            else:
                buf = ctypes.create_string_buffer(usz + 64)
                n = lib.dec(bytes(chunk) + b"\0" * 64, csz, buf, usz)  # decoder may over-read
                if n != usz:
                    raise IOError(f'{e.path}: oodle block failed ({n} != {usz}) at block offset {p - csz - 8}')
                out += buf.raw[:usz]
        if len(out) != e.size:
            raise IOError(f'{e.path}: size mismatch {len(out)} != {e.size}')
        return bytes(out)


BLOCK = 0x10000


def _compress_block(chunk):
    """Kraken-compress one block; returns None when not worthwhile (store raw then)."""
    lib = ooz()
    if not hasattr(lib, 'comp') or len(chunk) < 64:
        return None
    buf = ctypes.create_string_buffer(len(chunk) + 0x10000)
    n = lib.comp(bytes(chunk), buf)
    if n <= 0 or n >= len(chunk):
        return None
    comp = buf.raw[:n]
    chk = ctypes.create_string_buffer(len(chunk) + 64)          # verify round trip before trusting it
    if lib.dec(comp + b'\0' * 64, n, chk, len(chunk)) != len(chunk) or chk.raw[:len(chunk)] != chunk:
        return None
    return comp


def pack(src_dir, out_path, compress=False):
    """Build an .arch06 from a directory tree. Paths inside the archive are relative to src_dir.

    Data is written as 'compressed' entries made of raw blocks (compressedSize == uncompressedSize),
    the same encoding retail archives use for incompressible blocks, so no Oodle encoder is needed.
    """
    files = {}  # folder path -> [file names]
    folders = {''}
    for root, dirs, fns in os.walk(src_dir):
        rel = os.path.relpath(root, src_dir)
        rel = '' if rel == '.' else rel.replace(os.sep, '\\').lower()
        parts = rel.split('\\') if rel else []
        for i in range(1, len(parts) + 1):
            folders.add('\\'.join(parts[:i]))
        for fn in fns:
            files.setdefault(rel, []).append((fn.lower(), os.path.join(root, fn)))
    children = {}
    for f in folders:
        if f:
            parent = f.rsplit('\\', 1)[0] if '\\' in f else ''
            children.setdefault(parent, []).append(f)
    order = []

    def dfs(f):
        order.append(f)
        for c in sorted(children.get(f, [])):
            dfs(c)
    dfs('')
    idx = {f: i for i, f in enumerate(order)}

    names = bytearray(b'\0'); noff = {'': 0}

    def name(s):
        if s not in noff:
            noff[s] = len(names); names.extend(s.encode() + b'\0')
        return noff[s]

    flist = []  # (nameoff, srcpath)
    folder_recs = []
    for f in order:
        fl = sorted(files.get(f, []))
        fo = name(f)
        for fn, sp in fl:
            flist.append((name(fn), sp))
        kids = sorted(children.get(f, []))
        first = idx[kids[0]] if kids else -1
        parent = (f.rsplit('\\', 1)[0] if '\\' in f else '') if f else None
        sib = -1
        if parent is not None:
            sibs = sorted(children[parent]); j = sibs.index(f)
            sib = idx[sibs[j + 1]] if j + 1 < len(sibs) else -1
        folder_recs.append((fo, first, sib, len(fl)))

    nfile = len(flist)
    data_start = 0x30 + len(names) + nfile * 30 + len(order) * 16 + nfile * 6
    out = open(out_path, 'wb')
    out.seek(data_start)
    entries = []
    for no, sp in flist:
        raw = open(sp, 'rb').read()
        off = out.tell()
        for i in range(0, max(len(raw), 1), BLOCK):
            chunk = raw[i:i + BLOCK]
            if not chunk and raw:
                break
            comp = _compress_block(chunk) if compress else None
            if comp is not None:
                out.write(struct.pack('<II', len(comp), len(chunk)) + comp)
            else:
                out.write(struct.pack('<II', len(chunk), len(chunk)) + chunk)
            pad = (-(out.tell() - off)) & 3
            out.write(b'X' * pad)
        entries.append((no, off, out.tell() - off, len(raw)))
    out.seek(0)
    out.write(struct.pack('<4s5I', b'LTAR', 4, len(names), len(order), nfile, 1) + b'\0' * 24)
    out.write(names)
    for no, off, st, sz in entries:
        out.write(struct.pack('<IQQQBB', no, off, st, sz, 1, 9))
    for r in folder_recs:
        out.write(struct.pack('<IiiI', *r))
    out.write(b'\0' * (nfile * 6))
    assert out.tell() == data_start
    out.close()
    return nfile


def main():
    ap = argparse.ArgumentParser(description='Shadow of War .arch06 tool')
    ap.add_argument('archive')
    ap.add_argument('-l', '--list', action='store_true', help='list contents')
    ap.add_argument('-x', '--extract', metavar='OUTDIR', help='extract to directory')
    ap.add_argument('-f', '--filter', default='*', help='glob on internal path, e.g. "*.bndl"')
    ap.add_argument('-p', '--pack', metavar='SRCDIR', help='create ARCHIVE from SRCDIR')
    ap.add_argument('-c', '--compress', action='store_true', help='with --pack: Oodle Kraken-compress blocks (needs the game DLL)')
    a = ap.parse_args()
    if a.pack:
        n = pack(a.pack, a.archive, a.compress)
        print(f'packed {n} files -> {a.archive}', file=sys.stderr)
        return
    ar = Arch06(a.archive)
    sel = [e for e in ar.files if fnmatch.fnmatch(e.path.lower().replace('\\', '/'), a.filter.lower())]
    if a.list or not a.extract:
        for e in sel:
            print(f'{e.size:>12} {e.stored:>12}  {e.path}')
        print(f'{len(sel)} files', file=sys.stderr)
    if a.extract:
        bad = 0
        for e in sel:
            dst = os.path.join(a.extract, *e.path.split('\\'))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            # duplicate paths exist (same file name in multiple bundles); keep all
            if os.path.exists(dst):
                dst += f'.dup{e.index}'
            try:
                open(dst, 'wb').write(ar.read(e))
            except Exception as ex:
                bad += 1; print('ERR', ex, file=sys.stderr)
        print(f'extracted {len(sel) - bad}/{len(sel)} -> {a.extract}', file=sys.stderr)


if __name__ == '__main__':
    main()
