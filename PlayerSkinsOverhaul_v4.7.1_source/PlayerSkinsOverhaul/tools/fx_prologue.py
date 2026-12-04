"""fx_prologue.py - give Prologue Talion his own FX lookup key (step after patch_celebrimbor.py).

Effects are picked per character by Client/FXLookup/Key (Talion, DarkTalion, Celebrimbor, ...). Prologue Talion's
profile used "Talion", whose flurry-finisher effects show Celebrimbor's ghost (baked into the .fxp). This step:
  - adds key PT_KEY_NAME (sorts last in Client/FXLookup/Key),
  - appends one _StructuresFXLookupTableEntry per Talion entry (same .fxp, new key) and adds it to that table
    (tables grow by one; 5-entry tables need a new 6-entry layout, appended to the layout table),
  - points the 9 flurry-finisher tables' new entries at the prologue-ghost .fxp files (shipped in the .arch06),
  - sets the Prologue Talion profile's FXLookupKey to the new key.
usage: fx_prologue.py in.gamedb out.gamedb
"""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dllpatch'))
from make_patch import DB

KEYCAT = 'Client/FXLookup/Key'
TABCAT = 'Client/FXLookup/Table'
ENTRY = '_StructuresFXLookupTableEntry'
PT_PROFILE = ('Combat/Tree', 'PlayerSkin_DarkTalion_Intro')
PT_KEY_FIELD = 62
PT_KEY_CANDIDATES = ['Prologue']      # must sort last by name hash in Client/FXLookup/Key (0xf7f60eaf > Easterling)
W = 'fx\\characters\\player\\wraithability\\'
NEW_FX = {f'Flurry_Ender_{n}': W + f'shatterkill\\flurry_ender_{n}_pt.fxp' for n in (1, 3, 5)}
NEW_FX.update({f'GTD_Flurry_Ender_{n}': W + f'gtd_flurry\\gtd_flurry_ender_{n}_pt.fxp' for n in range(1, 7)})
HT = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hashtable.bin'), 'rb').read()


def name_hash(s):
    x = 0
    for c in s.encode():
        v = HT[c]; v = v - 256 if v > 127 else v
        x = (x * 0x397 + v) & 0xffffffff
    return x


def main(src, dst):
    db = DB(open(src, 'rb').read())
    b = db.b
    cs = db.cs
    kci = [i for i, (k, n, _) in enumerate(cs) if k == 'C' and n == KEYCAT][0]
    tci = [i for i, (k, n, _) in enumerate(cs) if k == 'C' and n == TABCAT][0]
    eci = [i for i, (k, n, _) in enumerate(cs) if k == 'S' and n == ENTRY][0]
    keys = cs[kci][2]; ents = cs[eci][2]
    last = db.name(struct.unpack_from('<I', b, keys[-1][0])[0])
    key_name = next(c for c in PT_KEY_CANDIDATES if c not in [db.name(struct.unpack_from('<I', b, q)[0]) for q, _ in keys]
                    and name_hash(c) > name_hash(last))
    new_key_ref = (kci << 20) | len(keys)
    talion = db.ref(KEYCAT, 'Talion')
    total0 = struct.unpack_from('<I', b, 0x18)[0]
    ndesc = struct.unpack_from('<I', b, 0x1C)[0]
    psize = struct.unpack_from('<I', b, 8)[0]

    # ---- pool strings (each padded to 4), then 1 pad byte per descriptor added so the data stays aligned
    pool_add = bytearray(); offs = {}
    def add_str(s):
        if s in offs: return offs[s]
        o = db.str_off(s) if hasattr(db, 'str_off') else None
        if o is not None: offs[s] = o; return o
        o = psize + len(pool_add); e = s.encode('latin1') + b'\0'; e += b'\0' * ((-len(e)) & 3)
        pool_add.extend(e); offs[s] = o; return o
    key_off = add_str(key_name)

    # ---- table layouts by entry count
    layouts = {}
    for q, nf in cs[tci][2]:
        layouts.setdefault(nf, bytes(b[q + 6:q + 12]))
    # ---- walk tables
    new_entries = []          # (header 8 bytes, path off, key ref)
    grow = []                 # (q, nf, new ref)
    seen = set()
    for q, nf in cs[tci][2]:
        name = db.name(struct.unpack_from('<I', b, q)[0])
        fl = db.fields(q, nf)
        for v in fl:
            eq, enf = ents[v & 0xffff]
            path, key = struct.unpack_from('<2I', b, eq + 8)
            if key == talion:
                assert name not in seen; seen.add(name)
                if name in NEW_FX:
                    path = add_str(NEW_FX[name])
                new_entries.append((bytes(b[eq:eq + 8]), path, new_key_ref))
                grow.append((q, nf, (eci << 20) | (len(ents) + len(new_entries) - 1)))
    missing = set(NEW_FX) - seen
    assert not missing, missing
    # new 6-entry layout (copy of the 5-entry one with count 6)
    maxnf = max(nf for _, nf, _ in grow) + 1
    new_desc = bytearray()
    if maxnf not in layouts:
        assert maxnf == 6 and 5 in layouts
        lh = layouts[5]; assert lh[0] == 1
        lid = struct.unpack_from('<I', lh, 1)[0] & 0xffffff
        d = bytearray(db.b[db.POOL_END + 15 * lid:db.POOL_END + 15 * lid + 15])
        assert struct.unpack_from('<HH', d, 11) == (5, 0), d.hex()
        struct.pack_into('<H', d, 11, 6)
        new_desc += d
        layouts[6] = bytes([1]) + struct.pack('<I', ndesc)[:3] + lh[4:]
    pad = (-len(new_desc)) & 3
    pool_add += b'\0' * pad

    # ---- build edits (positions in the input)
    edits = []
    # grown tables
    for q, nf, ref in grow:
        rec = bytearray(b[q:q + 12 + 4 * nf]) + struct.pack('<I', ref)
        struct.pack_into('<H', rec, 4, nf + 1)
        rec[6:12] = layouts[nf + 1]
        edits.append((q, 12 + 4 * nf, bytes(rec)))
    # profile key
    ci, ri, pq, pnf = db.recs[PT_PROFILE]
    assert db.fields(pq, pnf)[PT_KEY_FIELD] == talion
    edits.append((pq + 12 + 4 * PT_KEY_FIELD, 4, struct.pack('<I', new_key_ref)))
    # new key record at the end of the key category
    kq, knf = keys[-1]
    kend = kq + 12 + 4 * knf
    krec = bytearray(b[kq:kq + 12]); struct.pack_into('<I', krec, 0, key_off); assert knf == 0
    edits.append((kend, 0, bytes(krec)))
    khdr = [blk for blk in db.blocks if blk[0] == 'C' and blk[1] == KEYCAT][0]
    # category header: the walker found entries starting 24 bytes after it
    kh = keys[0][0] - 24
    edits.append((kh + 16, 4, struct.pack('<I', len(keys) + 1)))
    # new struct entries after the last one
    eq, enf = ents[-1]
    eend = eq + 8 + 4 * enf
    blob = bytearray()
    for h, path, key in new_entries:
        blob += h + struct.pack('<2I', path, key)
    edits.append((eend, 0, bytes(blob)))
    eh = ents[0][0] - 24
    assert struct.unpack_from('<I', b, eh + 12)[0] == len(ents)
    edits.append((eh + 12, 4, struct.pack('<I', len(ents) + len(new_entries))))
    # layout table + pool
    edits.append((db.POOL_END + 15 * ndesc, 0, bytes(new_desc)))
    edits.append((db.POOL_END, 0, bytes(pool_add)))
    # header
    edits.append((8, 4, struct.pack('<I', psize + len(pool_add))))
    edits.append((0x10, 4, struct.pack('<I', struct.unpack_from('<I', b, 0x10)[0] + 1)))
    edits.append((0x14, 4, struct.pack('<I', struct.unpack_from('<I', b, 0x14)[0] + len(new_entries))))
    edits.append((0x18, 4, struct.pack('<I', total0 + len(grow) + 2 * len(new_entries))))
    edits.append((0x1C, 4, struct.pack('<I', ndesc + len(new_desc) // 15)))
    edits.sort(key=lambda e: (e[0], e[1]))
    out = bytearray(); src_p = 0
    for at, dl, data in edits:
        assert at >= src_p, (hex(at), hex(src_p))
        out += b[src_p:at] + data; src_p = at + dl
    out += b[src_p:]
    open(dst, 'wb').write(out)
    print(f'key {key_name!r} (ref {new_key_ref:#x}), {len(new_entries)} entries, {len(grow)} tables grown, '
          f'{len(new_desc)//15} new layout, {len(NEW_FX)} new effects, pool +{len(pool_add)}')
    # verify
    db2 = DB(bytes(out))
    ci, ri, pq, pnf = db2.recs[PT_PROFILE]
    assert db2.fields(pq, pnf)[PT_KEY_FIELD] == db2.ref(KEYCAT, key_name)
    tot = sum(nf for x in db2.blocks for _, nf in x[2])
    tot0 = sum(nf for x in db.blocks for _, nf in x[2])
    assert struct.unpack_from('<I', db2.b, 0x18)[0] - tot == total0 - tot0
    print('verify ok')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
