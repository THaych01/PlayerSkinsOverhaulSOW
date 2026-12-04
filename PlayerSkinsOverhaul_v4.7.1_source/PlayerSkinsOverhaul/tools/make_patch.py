"""make_patch.py - turn the v3.7 database edits into a symbolic patch the PSO DLL can apply to ANY game.gamedb.

usage: python make_patch.py base.gamedb patched.gamedb out.psop [out.json]

base    = the retail database the patcher was run on
patched = patch_celebrimbor.py's output for it

Every edited or new record is described by name (category + record name) and every field value by what it means
(record reference by name, struct reference, pool string by text, new pool data, plain number), so the DLL can
re-apply the same edits to another mod's database where indices and string offsets differ.
"""
import difflib, json, struct, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from patch_celebrimbor import GameDB

NULL = 0xFFFFFFFF
RAW_TYPES = {1, 2, 3}
STR_TYPES = {4, 5, 68}
VEC_TYPES = {7, 8}
REF_TYPES = {10, 11}


class DB(GameDB):
    def __init__(self, data):
        super().__init__(data)
        self.T = self.POOL_END
        self.recs = {}           # (cat, name) -> (ci, ri, q, nf)
        for ci, (k, n, ents) in enumerate(self.cs):
            if k != 'C':
                continue
            for ri, (q, nf) in enumerate(ents):
                self.recs[(n, self.name(struct.unpack_from('<I', self.b, q)[0]))] = (ci, ri, q, nf)

    def fields(self, q, nf):
        return list(struct.unpack_from(f'<{nf}I', self.b, q + 12))

    def ftypes(self, q, nf):
        nd = self.b[q + 6]
        lid = struct.unpack_from('<I', self.b, q + 7)[0] & 0xffffff
        m = [set() for _ in range(nf)]
        for j in range(nd):
            h, h2, b8, b9, ty, cnt, b12, pos = struct.unpack_from('<IIBBBBBH', self.b, self.T + 15 * (lid + j))
            for i in range(pos, min(pos + cnt, nf)):
                m[i].add(ty)
        out = []
        for s in m:
            if len(s) > 1:
                s = s - {1}
            out.append(s)
        return out

    def stypes(self, q, nf):
        """field types of a struct entry ([u16 nf][u8 ndesc][24-bit layout][u16 0])"""
        nd = self.b[q + 2]
        lid = struct.unpack_from('<I', self.b, q + 3)[0] & 0xffffff
        m = [set() for _ in range(nf)]
        for j in range(nd):
            h, h2, b8, b9, ty, cnt, pos = struct.unpack_from('<IIBBBHH', self.b, self.T + 15 * (lid + j))
            for i in range(pos, min(pos + cnt, nf)):
                m[i].add(ty)
        return [s - {1} if len(s) > 1 else s for s in m]

    def str_at(self, off):
        a = self.BASE + off
        e = self.b.index(b'\0', a)
        return self.b[a:e].decode('latin1')

    def str_off(self, s):
        p = self.b.find(b'\0' + s.encode('latin1') + b'\0', 0, self.POOL_END)
        return None if p < 0 else p + 1 - self.BASE


def main():
    base = DB(open(sys.argv[1], 'rb').read())
    pat = DB(open(sys.argv[2], 'rb').read())
    old_psize = base.POOL_END - base.BASE
    strings, sidx = [], {}

    def S(s):
        if s not in sidx:
            sidx[s] = len(strings); strings.append(s)
        return sidx[s]

    pool_items = {}              # offset in patched pool -> item
    def pool_new(off, kind):
        if off not in pool_items:
            if kind == 'str':
                pool_items[off] = ('str', pat.str_at(off))
            else:
                pool_items[off] = ('bytes', bytes(pat.b[pat.BASE + off:pat.BASE + off + 8]))
        return off

    def value(v, types, where):
        """symbolic form of field value v (in the patched db) with descriptor types `types`"""
        if v == NULL:
            return ['raw', v]
        if not types:
            raise SystemExit(f'{where}: no type for {v:#x}')
        if types <= RAW_TYPES:
            return ['raw', v]
        if types <= STR_TYPES:
            if v == 0x4C:
                return ['raw', v]          # canonical empty string
            if v >= old_psize:
                return ['pool', pool_new(v, 'str')]
            s = pat.str_at(v)
            if base.str_off(s) != v:
                raise SystemExit(f'{where}: string {s!r} at {v:#x} is not its first occurrence')
            return ['str', S(s)]
        if types <= VEC_TYPES:
            if v >= old_psize:
                return ['pool', pool_new(v, 'bytes')]
            return ['vec', bytes(pat.b[pat.BASE + v:pat.BASE + v + 8]).hex()]
        if types <= REF_TYPES:
            ci, ri = v >> 20, v & 0xfffff
            if (v >> 16) & 0xf or ci >= len(pat.cs) or ri >= len(pat.cs[ci][2]):
                raise SystemExit(f'{where}: bad ref {v:#x}')
            k, n, ents = pat.cs[ci]
            if k == 'C':
                return ['ref', S(n), S(pat.name(struct.unpack_from('<I', pat.b, ents[ri][0])[0]))]
            return ['sref', S(n), ri]
        raise SystemExit(f'{where}: unhandled types {types} for {v:#x}')

    base_nd = struct.unpack_from('<I', base.b, 0x1C)[0]
    pat_nd = struct.unpack_from('<I', pat.b, 0x1C)[0]
    if bytes(pat.b[pat.T:pat.T + 15 * base_nd]) != bytes(base.b[base.T:base.T + 15 * base_nd]):
        raise SystemExit('layout table changed (only appending is supported)')
    new_desc = bytes(pat.b[pat.T + 15 * base_nd:pat.T + 15 * pat_nd])
    new_hdrs = []                # record header bytes 6..11 that use a new layout (id relative to the base count)

    def layout_source(hdr):
        """a base record with exactly this ndesc+layout id (bytes 6..12 of the header)"""
        lid = struct.unpack_from('<I', hdr, 7)[0] & 0xffffff
        if lid >= base_nd:
            h = (hdr[6], lid - base_nd, hdr[10], hdr[11])
            if h not in new_hdrs:
                new_hdrs.append(h)
            return ('#new', new_hdrs.index(h))
        for (cat, name), (ci, ri, q, nf) in base.recs.items():
            if base.b[q + 6:q + 12] == hdr[6:12]:
                return cat, name
        raise SystemExit('no record with that layout')

    recs = []
    for key, (ci, ri, q, nf) in pat.recs.items():
        hdr = bytes(pat.b[q:q + 12])
        nfields = pat.fields(q, nf)
        types = pat.ftypes(q, nf)
        cat, name = key
        if key in base.recs:
            bci, bri, bq, bnf = base.recs[key]
            bhdr = bytes(base.b[bq:bq + 12])
            ofields = base.fields(bq, bnf)
            if hdr[4:] == bhdr[4:] and nfields == ofields:
                continue
            op = 'modify'
        else:
            bnf, ofields, bhdr = 0, [], b''
            op = 'new'
        hsrc = None
        if op == 'new' or hdr[4:] != bhdr[4:]:
            hsrc = layout_source(hdr)
        out = [None] * nf
        if op == 'modify':
            sm = difflib.SequenceMatcher(None, ofields, nfields, autojunk=False)
            for tag, i1, i2, j1, j2 in sm.get_opcodes():
                if tag == 'equal':
                    for k in range(i2 - i1):
                        out[j1 + k] = ['keep', i1 + k]
        for j in range(nf):
            if out[j] is None:
                out[j] = value(nfields[j], types[j], f'{cat}:{name}[{j}]')
        recs.append({'op': op, 'cat': S(cat), 'name': S(name), 'base_nf': bnf, 'nf': nf,
                     'layout_from': (['new', hsrc[1]] if hsrc[0] == '#new' else [S(hsrc[0]), S(hsrc[1])]) if hsrc else None,
                     'fields': out, '_name': f'{cat}:{name}'})
    # new struct entries: appended at the end of their struct block, everything before unchanged
    sgroups = []
    bS = {n: e for k, n, e in base.blocks if k == 'S'}
    for k, n, e in pat.blocks:
        if k != 'S' or n not in bS or len(e) == len(bS[n]):
            continue
        be = bS[n]
        if len(e) < len(be):
            raise SystemExit(f'struct block {n} shrank')
        a0, a1 = be[0][0], be[-1][0] + 8 + 4 * be[-1][1]
        c0 = e[0][0]
        if bytes(base.b[a0:a1]) != bytes(pat.b[c0:c0 + (a1 - a0)]):
            raise SystemExit(f'struct block {n}: existing entries changed')
        hdr_of = {}
        for i, (q, nf) in enumerate(be):
            hdr_of.setdefault(bytes(base.b[q:q + 8]), i)
        group = []
        for i in range(len(be), len(e)):
            q, nf = e[i]
            h = bytes(pat.b[q:q + 8])
            if h not in hdr_of:
                raise SystemExit(f'struct block {n}[{i}]: no base entry with that header')
            types = pat.stypes(q, nf)
            vals = list(struct.unpack_from(f'<{nf}I', pat.b, q + 8))
            group.append({'src': hdr_of[h], 'nf': nf, 'fields': [value(v, t, f'{n}[{i}][{j}]') for j, (v, t) in enumerate(zip(vals, types))]})
        sgroups.append({'block': S(n), 'entries': group})
    # new records must come in the patched order inside their category
    recs.sort(key=lambda r: (r['op'] == 'new', pat.recs[(strings[r['cat']], strings[r['name']])][:2]))
    # the new records' names are pool strings too
    for r in recs:
        if r['op'] == 'new':
            q = pat.recs[(strings[r['cat']], strings[r['name']])][2]
            pool_new(struct.unpack_from('<I', pat.b, q)[0], 'str')
    items = [pool_items[o] for o in sorted(pool_items)]
    item_of = {o: i for i, o in enumerate(sorted(pool_items))}
    for r in recs + [x for g in sgroups for x in g['entries']]:
        for f in r['fields']:
            if f[0] == 'pool':
                f[1] = item_of[f[1]]
    # check the pool tail is exactly these items, each string padded to 4
    tail = bytearray()
    for k, v in items:
        if k == 'str':
            raw = v.encode('latin1') + b'\0'; raw += b'\0' * ((-len(raw)) & 3)
        else:
            raw = v
        tail += raw
    tail += b'\0' * ((-len(new_desc)) & 3)       # keeps the data after a grown layout table 4-byte aligned
    if bytes(pat.b[base.POOL_END:pat.POOL_END]) != bytes(tail):
        raise SystemExit('pool tail does not match the item list')

    # ---- binary
    bb = bytearray(b'PSOP' + struct.pack('<I', 1))
    bb += struct.pack('<I', len(strings))
    for s in strings:
        e = s.encode('latin1'); bb += struct.pack('<H', len(e)) + e
    bb += struct.pack('<I', len(items))
    for k, v in items:
        if k == 'str':
            bb += struct.pack('<BI', 0, S(v)) if False else b''
    # (strings for pool items may have been added after the table was written: rebuild cleanly)
    for k, v in items:
        if k == 'str':
            S(v)
    ver = 2 if (new_desc or sgroups) else 1
    bb = bytearray(b'PSOP' + struct.pack('<I', ver))
    bb += struct.pack('<I', len(strings))
    for s in strings:
        e = s.encode('latin1'); bb += struct.pack('<H', len(e)) + e
    bb += struct.pack('<I', len(items))
    for k, v in items:
        if k == 'str':
            bb += struct.pack('<BI', 0, sidx[v])
        else:
            bb += struct.pack('<BH', 1, len(v)) + v
    bb += struct.pack('<I', len(recs))
    K = {'keep': 0, 'raw': 1, 'str': 2, 'ref': 3, 'sref': 4, 'pool': 5, 'vec': 6}
    for r in recs:
        lf = r['layout_from'] or [0xFFFFFFFF, 0xFFFFFFFF]
        if lf[0] == 'new':
            lf = [0xFFFFFFFE, lf[1]]
        bb += struct.pack('<IIBIIII', r['cat'], r['name'], 1 if r['op'] == 'new' else 0, lf[0], lf[1], r['base_nf'], r['nf'])
        for f in r['fields']:
            k = K[f[0]]
            if k in (0, 1, 2, 5):
                bb += struct.pack('<BI', k, f[1])
            elif k in (3, 4):
                bb += struct.pack('<BII', k, f[1], f[2])
            else:
                v = bytes.fromhex(f[1]); bb += struct.pack('<BH', k, len(v)) + v
    def put_fields(fields):
        out = bytearray()
        for f in fields:
            k = K[f[0]]
            if k in (0, 1, 2, 5):
                out += struct.pack('<BI', k, f[1])
            elif k in (3, 4):
                out += struct.pack('<BII', k, f[1], f[2])
            else:
                v = bytes.fromhex(f[1]); out += struct.pack('<BH', k, len(v)) + v
        return out
    if ver == 2:      # v2 sections: new layout descriptors, record headers using them, new struct entries
        bb += struct.pack('<I', len(new_desc) // 15) + new_desc
        bb += struct.pack('<I', len(new_hdrs))
        for nd, rel, b10, b11 in new_hdrs:
            bb += struct.pack('<BIBB', nd, rel, b10, b11)
        bb += struct.pack('<I', len(sgroups))
        for g in sgroups:
            bb += struct.pack('<II', g['block'], len(g['entries']))
            for x in g['entries']:
                if any(f[0] == 'keep' for f in x['fields']):
                    raise SystemExit('keep in a new struct entry')
                bb += struct.pack('<II', x['src'], x['nf']) + put_fields(x['fields'])
    open(sys.argv[3], 'wb').write(bb)
    if len(sys.argv) > 4:
        def pretty(f):
            if f[0] in ('str',):
                return ['str', strings[f[1]]]
            if f[0] == 'ref':
                return ['ref', strings[f[1]], strings[f[2]]]
            if f[0] == 'sref':
                return ['sref', strings[f[1]], f[2]]
            if f[0] == 'raw':
                return ['raw', hex(f[1])]
            return f
        js = {'pool_items': [[k, v if k == 'str' else v.hex()] for k, v in items],
              'records': [{'op': r['op'], 'record': r['_name'], 'base_nf': r['base_nf'], 'nf': r['nf'],
                           'layout_from': (r['layout_from'] if r['layout_from'] and r['layout_from'][0] == 'new' else [strings[x] for x in r['layout_from']]) if r['layout_from'] else None,
                           'fields': [pretty(f) for f in r['fields']]} for r in recs]}
        js['new_layouts'] = new_desc.hex()
        js['new_layout_headers'] = new_hdrs
        js['struct_appends'] = [{'block': strings[g['block']], 'entries': [{'src': x['src'], 'fields': [pretty(f) for f in x['fields']]} for x in g['entries']]} for g in sgroups]
        json.dump(js, open(sys.argv[4], 'w'), indent=1)
    nk = sum(1 for r in recs for f in r['fields'] if f[0] != 'keep')
    print(f'PSOP v{ver}: {len(new_desc) // 15} new layouts, {sum(len(g["entries"]) for g in sgroups)} new struct entries')
    print(f'{len(recs)} records ({sum(r["op"] == "new" for r in recs)} new), {nk} explicit fields, '
          f'{len(items)} pool items, {len(strings)} strings, {len(bb)} bytes')


if __name__ == '__main__':
    main()
