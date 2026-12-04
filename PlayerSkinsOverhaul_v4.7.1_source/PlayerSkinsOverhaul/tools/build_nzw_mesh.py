"""build_nzw_mesh.py - Old Nazgul Talion flurry ghost for frozen enemies: the full OLD wraith. Dark Talion's fxLOD mesh (128-bone
rig) as the template; containers replaced (container k pairs with material slot k, container 4/5/6/7 with slots 5/6/7/8):
  0 old armour, 1 old belt, 2 old hands, 3 old hair, 4 head, 5 eyes, 6 faceplate (old hair part 2), 7 old quiver.
Bone indices are remapped by bone id (facial bones -> nearest ancestor in the template rig).
usage: build_nzw_mesh.py engine_dir template_fxlod.mesh old_body.mesh old_hair.mesh head01_g.mesh out.mesh"""
import sys, struct, json, numpy as np
sys.path.insert(0, sys.argv[1])
from monstey_converter.native_mesh import Monstey_ReadMesh, Monstey_ReadParts, Monstey_BuildMesh

def rig(m):
    n = m['fields'][16]; ids = []; par = []
    for i in range(n):
        bid, p, cc = struct.unpack_from('<IhH', m['bones'], 4 + 40 * i); ids.append(bid); par.append(p)
    ch = {i: [] for i in range(-1, n)}
    for i, p in enumerate(par): ch[p].append(i)
    order = list(ch[-1])
    def walk(i):
        order.extend(ch[i])
        for c in ch[i]: walk(c)
    for r in ch[-1]: walk(r)
    return ids, par, order

TPL, BODY, HAIR, HEAD, OUT = sys.argv[2:7]
T = Monstey_ReadMesh(TPL)
tids, tpar, torder = rig(T)
t_hk_of_id = {tids[s]: hk for hk, s in enumerate(torder)}

def parts_remapped(path, containers):
    m = Monstey_ReadMesh(path)
    ids, par, order = rig(m)
    remap = np.zeros(len(order), dtype=np.int64); fallback = 0
    for hk, s in enumerate(order):
        j = s
        while j >= 0 and ids[j] not in t_hk_of_id:
            j = par[j]
        if j != s: fallback += 1
        remap[hk] = t_hk_of_id[ids[j]] if j >= 0 else t_hk_of_id[tids[torder[0]]]
    P = Monstey_ReadParts(m)
    out = []
    for c in containers:
        lst = []
        for a in P[c]:
            a = dict(a)
            a['JOINTS'] = remap[a['JOINTS'].astype(np.int64)]
            for k in ('TANGENT', 'BINORMAL'):          # a few retail rows are non-finite: rebuild from the normal
                bad = ~np.isfinite(a[k]).all(axis=1)
                if bad.any():
                    nrm = a['NORMAL'][bad]
                    if k == 'TANGENT':
                        ref = np.where(np.abs(nrm[:, :1]) < 0.9, [[1, 0, 0]], [[0, 1, 0]]).astype(np.float32)
                        t = np.cross(nrm, ref); t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-6)
                    else:
                        t = np.cross(nrm, a['TANGENT'][bad]); t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-6)
                    a[k] = a[k].copy(); a[k][bad] = t
                    print('fixed', path.split('\\')[-1], c, k, int(bad.sum()))
            lst.append(a)
        out.append(lst)
    return out, fallback

body, fb1 = parts_remapped(BODY, [0, 3, 1, 2])      # old armour, belt, hands, quiver
hair, fb2 = parts_remapped(HAIR, [0, 1])             # old hair, faceplate
head, fb3 = parts_remapped(HEAD, [8, 5])             # Talion_Head, Talion_Eyes
print('bones mapped to an ancestor: body', fb1, 'hair', fb2, 'head', fb3)
rep = {0: body[0], 1: body[1], 2: body[2], 3: hair[0], 4: head[0], 5: head[1], 6: hair[1], 7: body[3]}
enc, report = Monstey_BuildMesh(TPL, rep)
open(OUT, 'wb').write(enc)
json.dump(report, open(OUT + '.json', 'w'), indent=1, default=str)
print(len(enc), 'bytes ->', OUT)
