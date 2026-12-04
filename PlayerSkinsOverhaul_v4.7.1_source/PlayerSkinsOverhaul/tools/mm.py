import sys,struct,os
# MONSTEY_ENGINE = the 'engine' folder of Monstey-Mesh-Publisher (github.com/LordMonstey)
sys.path.insert(0,os.environ.get('MONSTEY_ENGINE','Monstey-Mesh-Publisher/engine'))
from monstey_converter.native_mesh import Monstey_ReadMesh, Monstey_ReadParts, Monstey_BuildMesh
from monstey_converter import native_rig
M=os.environ.get('PSO_MESH_DIR','mesh')+os.sep   # folder with the retail meshes named below (extracted from your own game install)
FILES={'dt':M+'Patch_DLC3_talion_darktalionwraith_fxlod.mesh','body':M+'Patch_DLC1_player_body_talion.mesh','head':M+'Patch_DLC3_player_head01_g.mesh','hair':M+'Patch_DLC1_player_darktalionwraith_hair.mesh'}
def bones(m):
    n=m['fields'][16]; out=[]
    for i in range(n):
        bid,parent,cc=struct.unpack_from('<IhH',m['bones'],4+40*i); out.append((bid,parent))
    return out
def hk_order(m):
    b=bones(m); n=len(b); ch={i:[] for i in range(-1,n)}
    for i,(bid,p) in enumerate(b): ch[p].append(i)
    order=list(ch[-1])
    def walk(i):
        order.extend(ch[i])
        for c in ch[i]: walk(c)
    for r in ch[-1]: walk(r)
    return [b[i][0] for i in order]   # bone ids in HK order
