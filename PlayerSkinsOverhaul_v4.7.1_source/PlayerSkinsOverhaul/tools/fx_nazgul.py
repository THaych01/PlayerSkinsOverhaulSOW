"""fx_nazgul.py - give Old Nazgul Talion his own FX lookup key (step after fx_prologue.py, before nz_oldwraith2.py).

Old Nazgul Talion is a clone of the Act IV Dark Talion, whose key "DarkTalion" shows the hooded wraith ghost on the flurry
finishers. Same method as fx_prologue.py: a new key (sorts last in Client/FXLookup/Key), one new _StructuresFXLookupTableEntry per
DarkTalion entry (same .fxp, new key) added to its table (tables grow by one; the 7-entry layout is a copy of the 6-entry one),
the 9 flurry-finisher tables point at the arms-only ghost files (*_nz.fxp, shipped in the .arch06), and the Old Nazgul profile's
FXLookupKey -> the new key.
usage: fx_nazgul.py in.gamedb out.gamedb
"""
import itertools, os, string, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from make_patch import DB

KEYCAT = 'Client/FXLookup/Key'
TABCAT = 'Client/FXLookup/Table'
ENTRY = '_StructuresFXLookupTableEntry'
PROFILE = ('Combat/Tree', 'PlayerSkin_Baranor_Intro')
KEY_FIELD = 62
SRC_KEY = 'DarkTalion'
W = 'fx\\characters\\player\\wraithability\\'
NEW_FX = {f'Flurry_Ender_{n}': W + f'shatterkill\\flurry_ender_{n}_nz.fxp' for n in (1, 3, 5)}
NEW_FX.update({f'GTD_Flurry_Ender_{n}': W + f'gtd_flurry\\gtd_flurry_ender_{n}_nz.fxp' for n in range(1, 7)})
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
    knames = [db.name(struct.unpack_from('<I', b, q)[0]) for q, _ in keys]
    assert all(name_hash(knames[i]) < name_hash(knames[i + 1]) for i in range(len(knames) - 1))
    last = name_hash(knames[-1])
    key_name = None
    for k in range(1, 5):
        for t in itertools.product(string.ascii_uppercase + string.digits, repeat=k):
            c = ''.join(t) + 'NazgulOld'
            if c not in knames and name_hash(c) > last:
                key_name = c; break
        if key_name: break
    assert key_name
    new_key_ref = (kci << 20) | len(keys)
    src_key = db.ref(KEYCAT, SRC_KEY)
    total0 = struct.unpack_from('<I', b, 0x18)[0]
    ndesc = struct.unpack_from('<I', b, 0x1C)[0]
    psize = struct.unpack_from('<I', b, 8)[0]
    # earlier steps left (-(15 * new layout descriptors)) & 3 pad bytes at the pool end; new pool data goes before them
    pad_old = psize % 4
    assert pad_old and all(x == 0 for x in b[db.POOL_END - pad_old:db.POOL_END])
    pbase = psize - pad_old

    pool_add = bytearray(); offs = {}
    def add_str(s):
        if s in offs: return offs[s]
        o = db.str_off(s)
        if o is not None: offs[s] = o; return o
        o = pbase + len(pool_add); e = s.encode('latin1') + b'\0'; e += b'\0' * ((-len(e)) & 3)
        pool_add.extend(e); offs[s] = o; return o
    key_off = add_str(key_name)

    layouts = {}
    for q, nf in cs[tci][2]:
        layouts.setdefault(nf, bytes(b[q + 6:q + 12]))
    new_entries = []; grow = []; seen = set()
    for q, nf in cs[tci][2]:
        name = db.name(struct.unpack_from('<I', b, q)[0])
        for v in db.fields(q, nf):
            eq, enf = ents[v & 0xffff]
            path, key = struct.unpack_from('<2I', b, eq + 8)
            if key == src_key:
                assert name not in seen; seen.add(name)
                if name in NEW_FX:
                    path = add_str(NEW_FX[name])
                new_entries.append((bytes(b[eq:eq + 8]), path, new_key_ref))
                grow.append((q, nf, (eci << 20) | (len(ents) + len(new_entries) - 1)))
    missing = set(NEW_FX) - seen
    assert not missing, missing
    maxnf = max(nf for _, nf, _ in grow) + 1
    new_desc = bytearray()
    if maxnf not in layouts:
        assert maxnf - 1 in layouts
        lh = layouts[maxnf - 1]; assert lh[0] == 1
        lid = struct.unpack_from('<I', lh, 1)[0] & 0xffffff
        d = bytearray(b[db.POOL_END + 15 * lid:db.POOL_END + 15 * lid + 15])
        assert struct.unpack_from('<HH', d, 11) == (maxnf - 1, 0), d.hex()
        struct.pack_into('<H', d, 11, maxnf)
        new_desc += d
        layouts[maxnf] = bytes([1]) + struct.pack('<I', ndesc)[:3] + lh[4:]
    pool_add += b'\0' * ((-len(new_desc)) & 3)         # keeps the data after the layout table 4-byte aligned

    edits = []
    for q, nf, ref in grow:
        rec = bytearray(b[q:q + 12 + 4 * nf]) + struct.pack('<I', ref)
        struct.pack_into('<H', rec, 4, nf + 1)
        rec[6:12] = layouts[nf + 1]
        edits.append((q, 12 + 4 * nf, bytes(rec)))
    ci, ri, pq, pnf = db.recs[PROFILE]
    assert db.fields(pq, pnf)[KEY_FIELD] == src_key, db.describe(db.fields(pq, pnf)[KEY_FIELD])
    edits.append((pq + 12 + 4 * KEY_FIELD, 4, struct.pack('<I', new_key_ref)))
    kq, knf = keys[-1]
    krec = bytearray(b[kq:kq + 12]); struct.pack_into('<I', krec, 0, key_off); assert knf == 0
    edits.append((kq + 12 + 4 * knf, 0, bytes(krec)))
    edits.append((keys[0][0] - 8, 4, struct.pack('<I', len(keys) + 1)))
    eq, enf = ents[-1]
    blob = bytearray()
    for h, path, key in new_entries:
        blob += h + struct.pack('<2I', path, key)
    edits.append((eq + 8 + 4 * enf, 0, bytes(blob)))
    assert struct.unpack_from('<I', b, ents[0][0] - 12)[0] == len(ents)
    edits.append((ents[0][0] - 12, 4, struct.pack('<I', len(ents) + len(new_entries))))
    edits.append((db.POOL_END + 15 * ndesc, 0, bytes(new_desc)))
    edits.append((db.POOL_END - pad_old, 0, bytes(pool_add)))
    edits.append((8, 4, struct.pack('<I', psize + len(pool_add))))
    edits.append((0x10, 4, struct.pack('<I', struct.unpack_from('<I', b, 0x10)[0] + 1)))
    edits.append((0x14, 4, struct.pack('<I', struct.unpack_from('<I', b, 0x14)[0] + len(new_entries))))
    edits.append((0x18, 4, struct.pack('<I', total0 + len(grow) + 2 * len(new_entries))))
    edits.append((0x1C, 4, struct.pack('<I', ndesc + len(new_desc) // 15)))
    edits.sort(key=lambda e: (e[0], e[1]))
    out = bytearray(); p = 0
    for at, dl, data in edits:
        assert at >= p, (hex(at), hex(p))
        out += b[p:at] + data; p = at + dl
    out += b[p:]
    open(dst, 'wb').write(out)
    print(f'key {key_name!r} (ref {new_key_ref:#x}), {len(new_entries)} entries, {len(grow)} tables grown, '
          f'{len(new_desc)//15} new layout, {len(NEW_FX)} new effects, pool +{len(pool_add)}')
    db2 = DB(bytes(out))
    ci, ri, pq, pnf = db2.recs[PROFILE]
    assert db2.fields(pq, pnf)[KEY_FIELD] == db2.ref(KEYCAT, key_name)
    tot = sum(nf for x in db2.blocks for _, nf in x[2])
    tot0 = sum(nf for x in db.blocks for _, nf in x[2])
    assert struct.unpack_from('<I', db2.b, 0x18)[0] - tot == total0 - tot0
    print('verify ok')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
