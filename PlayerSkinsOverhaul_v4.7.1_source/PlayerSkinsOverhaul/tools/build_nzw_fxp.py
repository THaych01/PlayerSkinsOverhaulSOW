"""build_nzw_fxp.py - Old Nazgul Talion version of a Dark Talion shatterkill flurry-finisher .fxp (_dt): the same file with the ghost
model swapped for the full old wraith fxLOD (talion_nazgulwraith_fxlod.skel/.mesh from build_nzw_mesh.py) and its materials
(slot = connection index: 0 armour, 1 belt, 2 hands, 3 hair, 5 head, 6 eyes, 7 faceplate, 8 quiver).
usage: build_nzw_fxp.py in_dt.fxp out.fxp new_internal_path"""
import struct, sys, os
B = 0x2e
HT = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hashtable.bin'), 'rb').read()
def h(s):
    x = 0
    for c in s.encode():
        v = HT[c]; v = v - 256 if v > 127 else v; x = (x * 0x397 + v) & 0xffffffff
    return x
P = 'characters\\modelcharacters\\player\\'
SKEL = P + 'unique\\fxlods\\talion_nazgulwraith_fxlod.skel'
MATS = {0: P + 'armor\\blacknum_armor\\player_blacknumt2_armordkwraith.mat',
        1: P + 'armor\\blacknum_armor\\player_blacknumt1_armor_beltdkwraith.mat',
        2: P + 'hands\\talionbare\\player_talionbare_handsdkwraith.mat',
        3: P + 'heads\\talion_head\\talion_hairdkwraith.mat',
        5: P + 'heads\\darktalionwraith_head\\darktalion_headwraith.mat',
        6: P + 'heads\\darktalionwraith_head\\darktalion_eyeswraith.mat',
        7: P + 'armor\\blacknum_armor\\player_blacknumt4_armor_helmdkwraith.mat',
        8: P + 'bodies\\body_darktalion\\player_darktalion_quiverwraith.mat'}
PROXY = {i: P + 'shared\\wraith_proxy.mat' for i in MATS}
PROXY[3] = P + 'heads\\talion_head\\talion_hairwraithproxy.mat'
PROXY[6] = P + 'heads\\celebrimborwraith_head\\celebrimbor_head_eyes_proxy.mat'

def main(src, dst, newpath):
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
    pos, _ = F[h('Model')]; assert S(mf[pos]).endswith('fxlod.skel'), S(mf[pos]); mf[pos] = add(SKEL)
    empty = mf[F[h('AttachContexts')][0]]; assert S(empty) == ''
    for k in range(16):
        pos, _ = F[h(f'TranslucentMaterial{k}')]; mf[pos] = add(MATS[k]) if k in MATS else empty
        pos, _ = F[h(f'SolidMaterial{k}')]; assert S(mf[pos]) == ''
    pos, cnt = F[h('TranslucentDepthProxyMaterials')]
    for i in range(cnt): mf[pos + i] = add(PROXY[i]) if i in PROXY and i < cnt else empty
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
    open(dst, 'wb').write(pre + out); print(dst, len(pre) + len(out))

if __name__ == '__main__':
    main(*sys.argv[1:4])
