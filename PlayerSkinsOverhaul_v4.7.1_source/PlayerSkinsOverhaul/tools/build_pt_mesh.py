"""build_pt_mesh.py - Prologue Talion ghost fxLOD mesh: Dark Talion's fxLOD mesh (full 128-bone player rig) as the
template, its containers replaced by the TalionWraith pieces' geometry (body armour/belt/hands, hair, head + eyes),
bone indices remapped by bone id (facial head bones -> nearest ancestor in the template rig)."""
import sys, struct, json, numpy as np
from mm import *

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
    return ids, par, order          # order[hk] = source index

T = Monstey_ReadMesh(FILES['dt'])
tids, tpar, torder = rig(T)
t_hk_of_id = {tids[s]: hk for hk, s in enumerate(torder)}

def parts_remapped(key, containers):
    m = Monstey_ReadMesh(FILES[key])
    ids, par, order = rig(m)
    src_of_hk = order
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
                    print('fixed', key, c, k, int(bad.sum()))
            lst.append(a)
        out.append(lst)
    return out, fallback

body, fb1 = parts_remapped('body', [2, 0, 1])     # armour, belt, hands
hair, fb2 = parts_remapped('hair', [0])
head, fb3 = parts_remapped('head', [8, 5, 7])     # Talion_Head, Talion_Eyes, Talion_Teeth
print('bones mapped to an ancestor: body', fb1, 'hair', fb2, 'head', fb3)
rep = {0: body[0], 1: body[1], 2: body[2], 3: hair[0], 4: head[0], 5: head[1], 6: head[2], 7: []}
enc, report = Monstey_BuildMesh(FILES['dt'], rep)
open(sys.argv[1], 'wb').write(enc)
json.dump(report, open(sys.argv[1] + '.json', 'w'), indent=1, default=str)
print(len(enc), 'bytes ->', sys.argv[1])
