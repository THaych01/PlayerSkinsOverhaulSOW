"""Build ArchivePatchLooseFiles.txt (the list that makes an .arch06 override files of earlier archives).
Format: u32 1, u32 strtab size, NUL-terminated paths (in hash order), u32 n, n x [u32 hash, u32 strtab offset]
sorted by hash. Hash = the engine string hash: h = h*0x397 + table[c] (signed char table at 0x141db50d0 in
ShadowOfWar.exe; it folds case and '/' to '\\'). Usage: looselist.py DIR  (writes DIR/archivepatchloosefiles.txt)"""
import os, struct, sys
EXE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hashtable.bin')
T = open(EXE, 'rb').read()
def h(s):
    x = 0
    for c in s:
        v = T[c]; v = v - 256 if v > 127 else v
        x = (x * 0x397 + v) & 0xffffffff
    return x
def build(paths):
    paths = sorted(set(paths), key=h)
    st = bytearray(); offs = []
    for p in paths:
        offs.append(len(st)); st += p + b'\0'
    out = struct.pack('<II', 1, len(st)) + st + struct.pack('<I', len(paths))
    for p, o in zip(paths, offs): out += struct.pack('<II', h(p), o)
    return out
if __name__ == '__main__':
    d = sys.argv[1]; files = []
    for root, _, fns in os.walk(d):
        for fn in fns:
            files.append(os.path.relpath(os.path.join(root, fn), d).replace(os.sep, '\\').lower().encode())
    files.append(b'archivepatchloosefiles.txt')
    open(os.path.join(d, 'archivepatchloosefiles.txt'), 'wb').write(build(files))
    print(len(set(files)), 'files listed')
