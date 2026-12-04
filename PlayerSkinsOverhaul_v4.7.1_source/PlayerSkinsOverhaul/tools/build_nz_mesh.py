"""build_nz_mesh.py - Old Nazgul Talion flurry ghost: Dark Talion's fxLOD mesh (full 128-bone player rig) as the template with
every container emptied except the hands/arms (container 1), which gets the retail Dark Talion body's hands container (c2),
bone indices remapped by bone id. Only the arms glow during the flurry finishers.
usage: build_nz_mesh.py engine_dir template_fxlod.mesh dt_body.mesh out.mesh"""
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
    return ids, par, order          # order[hk] = source index

TPL, BODY, OUT = sys.argv[2], sys.argv[3], sys.argv[4]
T = Monstey_ReadMesh(TPL)
tids, tpar, torder = rig(T)
t_hk_of_id = {tids[s]: hk for hk, s in enumerate(torder)}
m = Monstey_ReadMesh(BODY)
ids, par, order = rig(m)
remap = np.zeros(len(order), dtype=np.int64); fallback = 0
for hk, s in enumerate(order):
    j = s
    while j >= 0 and ids[j] not in t_hk_of_id:
        j = par[j]
    if j != s: fallback += 1
    remap[hk] = t_hk_of_id[ids[j]] if j >= 0 else t_hk_of_id[tids[torder[0]]]
P = Monstey_ReadParts(m)
hands = []
for a in P[2]:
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
            print('fixed', k, int(bad.sum()))
    hands.append(a)
print('bones mapped to an ancestor:', fallback, 'hands verts', sum(len(a['POSITION']) for a in hands))
rep = {0: [], 1: hands, 2: [], 3: [], 4: [], 5: [], 6: [], 7: []}
enc, report = Monstey_BuildMesh(TPL, rep)
open(OUT, 'wb').write(enc)
json.dump(report, open(OUT + '.json', 'w'), indent=1, default=str)
print(len(enc), 'bytes ->', OUT)
