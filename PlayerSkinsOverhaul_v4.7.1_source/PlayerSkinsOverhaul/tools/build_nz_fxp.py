"""build_nz_fxp.py - Old Nazgul Talion version of a Dark Talion flurry-finisher .fxp (_dt): the same file (timing, animation,
controller) with the ghost model swapped for the arms-only fxLOD (talion_nazgularms_fxlod.skel/.mesh from build_nz_mesh.py) so
only the arms glow; every translucent material except the hands one is cleared.
usage: build_nz_fxp.py in_dt.fxp out.fxp new_internal_path [--dump]"""
import struct, sys, os
B = 0x2e
HT = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hashtable.bin'), 'rb').read()
def h(s):
    x = 0
    for c in s.encode():
        v = HT[c]; v = v - 256 if v > 127 else v; x = (x * 0x397 + v) & 0xffffffff
    return x
P = 'characters\\modelcharacters\\player\\'
SKEL = P + 'unique\\fxlods\\talion_nazgularms_fxlod.skel'

def main(src, dst, newpath, dump=False):
    f = open(src, 'rb').read(); pre, b = f[:8], bytearray(f[8:])
    H = list(struct.unpack_from('<10I', b, 4))
    pool = bytearray(b[B:B + H[1]]); T = B + H[1]; nd = H[6]
    desc = [bytes(b[T + 15 * i:T + 15 * i + 15]) for i in range(nd)]
    p = T + 15 * nd; lead = b[p:p + 8]; nblk = struct.unpack_from('<I', lead, 4)[0]; p += 8
    blocks = []
    for _ in range(nblk):
        hdr = bytes(b[p:p + 24]); cnt = struct.unpack_from('<I', hdr, 16)[0]; p += 24; recs = []
        for _ in range(cnt):
            nf = struct.unpack_from('<H', b, p + 4)[0]
            recs.append([bytes(b[p:p + 12]), list(struct.unpack_from(f'<{nf}I', b, p + 12))]); p += 12 + 4 * nf
        blocks.append([hdr, recs])
    tail = b[p:]
    S = lambda o: pool[o:pool.index(0, o)].decode('latin1')
    def add(s):
        e = s.encode('latin1') + b'\0'; k = pool.find(b'\0' + e)
        if k >= 0: return k + 1
        o = len(pool); pool.extend(e); return o
    def fields(rh):
        lid = struct.unpack_from('<I', rh, 7)[0] & 0xffffff; n = rh[6]; out = {}
        for i in range(lid, lid + n):
            nh, h2, a, c, ty, cnt, pos = struct.unpack('<IIBBBHH', desc[i]); out[nh] = (pos, cnt)
        return out
    assert S(struct.unpack_from('<I', blocks[1][0], 0)[0]) == 'ClientFX.AnimatedModel' and len(blocks[1][1]) == 1
    mh, mf = blocks[1][1][0]; F = fields(mh)
    pos, _ = F[h('Model')]; assert S(mf[pos]).endswith('fxlod.skel'), S(mf[pos])
    empty = mf[F[h('AttachContexts')][0]]; assert S(empty) == ''
    keep = []
    for k in range(16):
        pos, _ = F[h(f'TranslucentMaterial{k}')]
        m = S(mf[pos])
        if m and 'hands' in m.lower():
            keep.append(k)
        if dump and m: print(k, m, '| proxy', end=' ')
        if dump and m:
            pp, pc = F[h('TranslucentDepthProxyMaterials')]
            print(S(mf[pp + k]) if k < pc else '')
    if dump:
        return keep
    if not keep:                   # the older ground-flurry files have no hands slot: add the Dark Talion hands wraith material at slot 3
        keep = [3]
        mf[F[h('TranslucentMaterial3')][0]] = add(P + 'hands\\talionbare\\player_talionbare_handsdkwraith.mat')
        pp, pc = F[h('TranslucentDepthProxyMaterials')]
        mf[pp + 3] = add(P + 'shared\\wraith_proxy.mat')
    assert keep == [3], keep
    mf[F[h('Model')][0]] = add(SKEL)
    for k in range(16):
        pos, _ = F[h(f'TranslucentMaterial{k}')]
        if k not in keep: mf[pos] = empty
    pos, cnt = F[h('TranslucentDepthProxyMaterials')]
    for i in range(cnt):
        if i not in keep: mf[pos + i] = empty
    gh, gf = blocks[0][1][0]
    pi = [i for i, v in enumerate(gf) if v < len(pool) and pool[v:v + 3] == b'fx\\']
    assert len(pi) == 1; gf[pi[0]] = add(newpath)
    while len(pool) % 4: pool.append(0)
    H[1] = len(pool)
    out = bytearray(b[:B]); struct.pack_into('<10I', out, 4, *H); out += pool
    for d in desc: out += d
    out += lead
    for hdr, recs in blocks:
        out += hdr
        for rh, rf in recs: out += rh + struct.pack(f'<{len(rf)}I', *rf)
    out += tail
    open(dst, 'wb').write(pre + out); print(dst, len(pre) + len(out), 'kept material slot', keep)

if __name__ == '__main__':
    if len(sys.argv) > 4 and sys.argv[4] == '--dump':
        print(main(sys.argv[1], None, sys.argv[3], True))
    else:
        main(*sys.argv[1:4])
