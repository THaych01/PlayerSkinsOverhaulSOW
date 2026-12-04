"""nz_oldwraith2.py - NZ9 version of nz_oldwraith.py: the old wraith body AND the old wraith hair with its faceplate.

The old wraith hair mesh (player_darktalionwraith_hair.mesh, 411162 bytes, found in the old embedded bundle
blackgates.arch06 playerskin_talionwraith.embb) has two containers: the hair and DarkTalion_Crown, the faceplate, which
uses the helmet wraith material. Both old files are shipped under new paths. New records (names sort last by hash):
  Model x2                 <- Smp_PlayerDarkTalionWraith_Armor (old body skel), Smp_DarkTalionWraith_Hair (old hair skel)
  Model/SimpleModelPieces x2, _StructuresMaterialSet x2 (hair + faceplate materials), SimpleModelHeads, entry, SimpleModel
usage: nz_oldwraith2.py in.gamedb out.gamedb
"""
import itertools, os, string, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from make_patch import DB

P = 'characters\\modelcharacters\\player\\'
OLD_SKEL = P + 'bodies\\body_darktalion_oldwraith\\player_body_darktalion_oldwraith.skel'
OLD_HAIR_SKEL = P + 'hair\\darktalionwraith_hair_old\\player_darktalionwraith_hair_old.skel'
HELM_W = P + 'armor\\blacknum_armor\\player_blacknumt4_armor_helmdkwraith.mat'
HELM_E = P + 'armor\\blacknum_armor\\player_blacknumt4_armor_helmetdkecho.mat'
HT = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hashtable.bin'), 'rb').read()
COMP = ('Combat/CompanionModel', os.environ.get('PSO_NZ_COMP_NAME', 'DarkTalionWraithRanger1'))
SM = ('Model/SimpleModel', 'DarkTalionWraith')
PIECE = ('Model/SimpleModelPieces', 'Player_DarkTalionWraith_Armor')
HPIECE = ('Model/SimpleModelPieces', 'DarkTalionWraith_Hair')
MODEL = ('Model', 'Smp_PlayerDarkTalionWraith_Armor')
HMODEL = ('Model', 'Smp_DarkTalionWraith_Hair')
HEADS_LIKE = ('Model/SimpleModelHeads', 'TalionWraith_Head')
ENTRY = '_StructuresModelSimpleModelEntry'
MSET = '_StructuresMaterialSet'
SKEL_FIELD, PIECE_MODEL_FIELD, ENTRY_PIECE_FIELD, SM_ENTRY_FIELD, COMP_SM_FIELD = 4, 4, 5, 19, 1


def name_hash(s):
    x = 0
    for c in s.encode():
        v = HT[c]; v = v - 256 if v > 127 else v
        x = (x * 0x397 + v) & 0xffffffff
    return x


def main(src, dst):
    db = DB(open(src, 'rb').read())
    b = db.b
    psize = struct.unpack_from('<I', b, 8)[0]
    # fx_prologue left a 1-byte pad at the pool end (its new layout table is 15 bytes); new pool data goes before it
    pad_old = psize % 4
    assert pad_old and all(x == 0 for x in b[db.POOL_END - pad_old:db.POOL_END])
    pbase = psize - pad_old
    pool_add = bytearray(); offs = {}
    def add_str(s):
        if s in offs: return offs[s]
        o = db.str_off(s)
        if o is None:
            o = pbase + len(pool_add); e = s.encode('latin1') + b'\0'; e += b'\0' * ((-len(e)) & 3)
            pool_add.extend(e)
        offs[s] = o; return o
    def add_vec(v8):
        o = pbase + len(pool_add); pool_add.extend(v8); return o

    def cat_info(cat):
        ci = [i for i, (k, n, _) in enumerate(db.cs) if k == 'C' and n == cat][0]
        ents = db.cs[ci][2]
        names = [db.name(struct.unpack_from('<I', b, q)[0]) for q, _ in ents]
        assert struct.unpack_from('<I', b, ents[0][0] - 8)[0] == len(ents)
        assert all(name_hash(names[i]) < name_hash(names[i + 1]) for i in range(len(names) - 1)), cat
        return ci, ents, names

    lasthash = {}
    def new_name(cat, stem):
        ci, ents, names = cat_info(cat)
        last = lasthash.get(cat, name_hash(names[-1]))
        # the hash mixes poorly (table values are small): only the leading characters move it far, so vary a prefix
        for k in range(1, 6):
            for t in itertools.product(string.ascii_uppercase + string.digits, repeat=k):
                c = ''.join(t) + stem
                if c not in names and name_hash(c) > last:
                    lasthash[cat] = name_hash(c)
                    return c
        raise SystemExit('no sorted name found for ' + cat)

    pend_rec, pend_str = {}, {}
    total_add = [0, 0, 0]      # records, fields, struct entries
    def new_record(cat, like, newname, fields_fn):
        ci, ents, names = cat_info(cat)
        _, _, q, nf = db.recs[like]
        f = fields_fn(db.fields(q, nf))
        rec = struct.pack('<I', add_str(newname)) + bytes(b[q + 4:q + 12]) + struct.pack(f'<{nf}I', *f)
        lst = pend_rec.setdefault(cat, []); lst.append(rec)
        total_add[0] += 1; total_add[1] += nf
        return (ci << 20) | (len(ents) + len(lst) - 1)
    def new_struct(block, hdr8, fields):
        ci = [i for i, (k, n, _) in enumerate(db.cs) if k == 'S' and n == block][0]
        ents = db.cs[ci][2]
        assert struct.unpack_from('<I', b, ents[0][0] - 12)[0] == len(ents)
        lst = pend_str.setdefault(block, []); lst.append(hdr8 + struct.pack(f'<{len(fields)}I', *fields))
        total_add[1] += len(fields); total_add[2] += 1
        return (ci << 20) | (len(ents) + len(lst) - 1)
    def sdesc(block, idx):
        ents = [e for k, n, e in db.cs if k == 'S' and n == block][0]
        return bytes(b[ents[idx][0]:ents[idx][0] + 8])

    n_model = new_name('Model', 'Smp_OldNazgulWraith_Armor_')
    n_hmodel = new_name('Model', 'Smp_OldNazgulWraith_Hair_')
    n_piece = new_name(PIECE[0], 'OldNazgulWraith_Armor_')
    n_hpiece = new_name(PIECE[0], 'OldNazgulWraith_Hair_')
    n_heads = new_name('Model/SimpleModelHeads', 'OldNazgulWraith_Head_')
    n_sm = new_name(SM[0], 'OldNazgulWraith_')

    # Model field 10/11 is a (0, 0) vec constant in the pool; the symbolic patch can only create pool data, so use a new one
    assert bytes(b[db.BASE + 0x70f0:db.BASE + 0x70f8]) == bytes(8)
    zero_off = add_vec(bytes(8))

    def f_model(f):
        assert db.str_at(f[SKEL_FIELD]).endswith('body_darktalion\\player_body_darktalion.skel')
        assert f[11] == 0x70f0
        f[SKEL_FIELD] = add_str(OLD_SKEL); f[11] = zero_off
        return f
    model_ref = new_record('Model', MODEL, n_model, f_model)

    # hair + faceplate materials: wraith set [hair proxy, wraith proxy, hair mat, faceplate mat, null] (5 fields) and
    # echo set [-, -, wraith proxy, hair echo, faceplate echo, Echo] (6 fields); headers copied from existing sets
    hh = ('Model', 'Smp_DarkTalionWraith_Hair')
    _, _, hq, hnf = db.recs[hh]
    hf = db.fields(hq, hnf)
    assert hnf == 13 and hf[10] == 0x70f0
    def sset(i):
        ents = [e for k, n, e in db.cs if k == 'S' and n == MSET][0]
        q, nf = ents[i]
        return list(struct.unpack_from(f'<{nf}I', b, q + 8))
    w_old, e_old = sset(hf[11] & 0xffff), sset(hf[12] & 0xffff)
    assert len(w_old) == 3 and len(e_old) == 4
    w_new = [w_old[0], add_str(P + 'shared\\wraith_proxy.mat'), w_old[1], add_str(HELM_W), 0xFFFFFFFF]
    e_new = [e_old[0], e_old[0], e_old[1], e_old[2], add_str(HELM_E), e_old[3]]
    ms_w = new_struct(MSET, sdesc(MSET, 9), w_new)
    ms_e = new_struct(MSET, sdesc(MSET, 15), e_new)
    def f_hmodel(f):
        assert db.str_at(f[SKEL_FIELD]).endswith('player_darktalionwraith_hair.skel')
        f[SKEL_FIELD] = add_str(OLD_HAIR_SKEL); f[10] = zero_off; f[11] = ms_w; f[12] = ms_e
        return f
    hmodel_ref = new_record('Model', hh, n_hmodel, f_hmodel)

    def f_piece(f):
        assert f[PIECE_MODEL_FIELD] == db.ref(*MODEL)
        f[PIECE_MODEL_FIELD] = model_ref
        return f
    piece_ref = new_record(PIECE[0], PIECE, n_piece, f_piece)
    def f_hpiece(f):
        assert f[PIECE_MODEL_FIELD] == db.ref(*HMODEL)
        f[PIECE_MODEL_FIELD] = hmodel_ref
        return f
    hpiece_ref = new_record(HPIECE[0], HPIECE, n_hpiece, f_hpiece)

    head_piece_ref = db.ref('Model/SimpleModelPieces', 'DarkTalionWraith_Head')
    def f_heads(f):
        assert len(f) == 6 and f[5] == 0xFFFFFFFF
        f[3], f[4] = hpiece_ref, head_piece_ref
        return f
    heads_ref = new_record('Model/SimpleModelHeads', HEADS_LIKE, n_heads, f_heads)

    # struct entry: copy of the entry the DarkTalionWraith SimpleModel uses, armour piece + head -> the new ones
    eci = [i for i, (k, n, _) in enumerate(db.cs) if k == 'S' and n == ENTRY][0]
    sents = db.cs[eci][2]
    _, _, smq, smnf = db.recs[SM]
    smf = db.fields(smq, smnf)
    old_entry = smf[SM_ENTRY_FIELD]
    assert old_entry >> 20 == eci
    eq, enf = sents[old_entry & 0xffff]
    ef = list(struct.unpack_from(f'<{enf}I', b, eq + 8))
    assert ef[ENTRY_PIECE_FIELD] == db.ref(*PIECE)
    ef[ENTRY_PIECE_FIELD] = piece_ref
    assert ef[6] == db.ref('Model/SimpleModelHeads', 'DarkTalionWraith_Head')
    ef[6] = heads_ref
    assert bytes(b[db.BASE + ef[2]:db.BASE + ef[2] + 8]) == struct.pack('<2f', 0.0, 1.0), ef[2]
    ef[2] = add_vec(struct.pack('<2f', 0.0, 1.0))
    entry_ref = new_struct(ENTRY, bytes(b[eq:eq + 8]), ef)

    def f_sm(f):
        assert f[SM_ENTRY_FIELD] == old_entry
        f[SM_ENTRY_FIELD] = entry_ref
        return f
    sm_ref = new_record(SM[0], SM, n_sm, f_sm)

    # companion: Old Nazgul's wraith -> the new SimpleModel (in place, same size)
    _, _, cq, cnf = db.recs[COMP]
    cf = db.fields(cq, cnf)
    assert db.describe(cf[COMP_SM_FIELD]) == 'Model/SimpleModel:TalionWraith', db.describe(cf[COMP_SM_FIELD])
    edits = [(cq + 12 + 4 * COMP_SM_FIELD, 4, struct.pack('<I', sm_ref))]

    # voice: Prologue Talion's dash mute (a hook that switches the Dark Talion audio mix on for the dash keys when the
    # player wears the Prologue model; it silences Celebrimbor's wraith grunts so Talion's own are heard) gets a second
    # model name: Old Nazgul Talion's model. The test record grows from 7 to 8 fields (names in slots 4 and 5), with
    # the header of CharModel_PlayerCelebrimbor, which has exactly that layout.
    dash_gc = ('AudioHooks/GameConditions', 'CharModel_PlayerOrcBerserker')
    ref_gc = ('AudioHooks/GameConditions', 'CharModel_PlayerCelebrimbor')
    _, _, gq, gnf = db.recs[dash_gc]
    _, _, rq, rnf = db.recs[ref_gc]
    gf = db.fields(gq, gnf)
    assert gnf == 7 and rnf == 8 and db.name(gf[4]) == 'PlayerSkin_DarkTalion_Intro' and gf[3] == 0x4c and gf[5] == 0x4c, [db.describe(v) for v in gf]
    assert db.name(gf[6]) == 'CharacterModel' and db.name(db.fields(rq, rnf)[7]) == 'CharacterModel'
    gf8 = gf[:5] + [db.str_off('PlayerSkin_Baranor_Intro')] + gf[5:]
    assert gf8[5] is not None
    edits.append((gq, 12 + 4 * gnf, struct.pack('<I', struct.unpack_from('<I', b, gq)[0]) + bytes(b[rq + 4:rq + 12]) + struct.pack('<8I', *gf8)))
    total_add[1] += 1

    # voice: the Old Nazgul model name (the repurposed PlayerSkin_Baranor_Intro) must pass the same audio model tests as
    # Dark Talion's own model PlayerSkin_DarkTalion_ShadowWar (CharModel_PlayerTalion = Talion's voice lines, the
    # "other skin's endgame model" test CharModel_GraugOrCarnan = Dark Talion audio mix on / Celebrimbor grunts muted,
    # CharModel_OlogForVX) and must NOT pass the Baranor tests any more (CharModel_BaranorAny listed it).
    nz = 'PlayerSkin_Baranor_Intro'
    nz_off = db.str_off(nz)
    def gcrec(n):
        _, _, q, nf = db.recs[('AudioHooks/GameConditions', n)]
        return q, nf, db.fields(q, nf)
    q, nf, f = gcrec('CharModel_PlayerTalion')                      # dead name 'PlayerSkin02' (no such model) -> ours
    i = [k for k, v in enumerate(f) if db.name(v) == 'PlayerSkin02']
    assert len(i) == 1
    edits.append((q + 12 + 4 * i[0], 4, struct.pack('<I', nz_off)))
    q, nf, f = gcrec('CharModel_OlogForVX')                         # 'PlayerSkin_Talion_ShadowWar' is listed twice -> ours
    i = [k for k, v in enumerate(f) if db.name(v) == 'PlayerSkin_Talion_ShadowWar']
    assert len(i) == 2
    edits.append((q + 12 + 4 * i[1], 4, struct.pack('<I', nz_off)))
    q, nf, f = gcrec('CharModel_BaranorAny')                        # no longer a Baranor model -> dead name
    i = [k for k, v in enumerate(f) if db.name(v) == nz]
    assert len(i) == 1
    edits.append((q + 12 + 4 * i[0], 4, struct.pack('<I', db.str_off('PlayerSkin01'))))
    q, nf, f = gcrec('CharModel_GraugOrCarnan')                     # all 9 name slots used: grow to 10 (layout of CharModel_PlayerTalion)
    rq, rnf, rf = gcrec('CharModel_PlayerTalion')
    assert nf == 15 and rnf == 16 and f[3] == 0x4c and f[13] == 0x4c and db.name(f[14]) == 'CharacterModel' and db.name(rf[15]) == 'CharacterModel'
    f16 = f[:13] + [nz_off] + f[13:]
    edits.append((q, 12 + 4 * nf, bytes(b[q:q + 4]) + bytes(b[rq + 4:rq + 12]) + struct.pack('<16I', *f16)))
    total_add[1] += 1

    # menu description: own text key (the node copied the ranger Talion description key); the text "Old Nazgul Talion" is added
    # to every string table by the DLL (pso_files.h DESC)
    nq, nnf, nf_ = db.recs[('Interface/Menu/MenuTreeNode/Skin', 'Skin_TalionOldNazgul')][2:] + (None,)
    nfld = db.fields(nq, nnf)
    assert db.name(nfld[4]) == 'UI_MainMenu_Skin1_Desc', db.name(nfld[4])
    edits.append((nq + 12 + 4 * 4, 4, struct.pack('<I', add_str('UI_MainMenu_OldNazgulTalion_Desc'))))

    for cat, lst in pend_rec.items():
        ci, ents, names = cat_info(cat)
        lq, lnf = ents[-1]
        edits.append((lq + 12 + 4 * lnf, 0, b''.join(lst)))
        edits.append((ents[0][0] - 8, 4, struct.pack('<I', len(ents) + len(lst))))
    for block, lst in pend_str.items():
        ents = [e for k, n, e in db.cs if k == 'S' and n == block][0]
        lq, lnf = ents[-1]
        edits.append((lq + 8 + 4 * lnf, 0, b''.join(lst)))
        edits.append((ents[0][0] - 12, 4, struct.pack('<I', len(ents) + len(lst))))

    total0 = struct.unpack_from('<I', b, 0x18)[0]
    edits.append((db.POOL_END - pad_old, 0, bytes(pool_add)))
    edits.append((8, 4, struct.pack('<I', psize + len(pool_add))))
    edits.append((0x10, 4, struct.pack('<I', struct.unpack_from('<I', b, 0x10)[0] + total_add[0])))
    edits.append((0x14, 4, struct.pack('<I', struct.unpack_from('<I', b, 0x14)[0] + total_add[2])))
    edits.append((0x18, 4, struct.pack('<I', total0 + total_add[1])))
    edits.sort(key=lambda e: (e[0], e[1]))
    out = bytearray(); p = 0
    for at, dl, data in edits:
        assert at >= p, (hex(at), hex(p))
        out += b[p:at] + data; p = at + dl
    out += b[p:]
    open(dst, 'wb').write(out)
    print(f'new: Model {n_model}, {n_hmodel}; pieces {n_piece}, {n_hpiece}; heads {n_heads}; SimpleModel {n_sm}; '
          f'{total_add[0]} records, {total_add[2]} struct entries; pool +{len(pool_add)}')

    db2 = DB(bytes(out))
    _, _, q, nf = db2.recs[COMP]
    assert db2.describe(db2.fields(q, nf)[COMP_SM_FIELD]) == f'Model/SimpleModel:{n_sm}'
    _, _, q, nf = db2.recs[('Model', n_hmodel)]
    f2 = db2.fields(q, nf)
    assert db2.str_at(f2[SKEL_FIELD]) == OLD_HAIR_SKEL
    tot = sum(nf for x in db2.blocks for _, nf in x[2])
    tot0 = sum(nf for x in db.blocks for _, nf in x[2])
    assert struct.unpack_from('<I', db2.b, 0x18)[0] - tot == total0 - tot0
    print('verify ok')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
