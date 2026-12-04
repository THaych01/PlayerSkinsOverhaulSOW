// pso_files.h - in-memory edits of string.strdb (SKDB v9) and ingame_tex.bndl (BNDL v6); needs gdbpatch.h first.
#ifndef N
#define N(a) (sizeof(a) / sizeof((a)[0]))
#endif
typedef unsigned long long u64f;
// ---------------------------------------------------------------- string table (SKDB v9): add the two descriptions
static const struct { const char *key; const char *text; } DESC[] = {
    { "UI_MainMenu_PrologueTalion_Desc", "Prologue Talion" },
    { "UI_MainMenu_PreRingTalion_Desc", "Celebrimbor Talion" },
    { "UI_MainMenu_OldNazgulTalion_Desc", "Old Nazgul Talion" },
};
static int skdb_has(const unsigned char *d, u64f n, gp_u32 key) {
    gp_u32 ic = gp_rd32(d + 12);
    gp_u32 lo = 0, hi = ic;
    while (lo < hi) { gp_u32 m = (lo + hi) / 2, h = gp_rd32(d + 0x1c + 8ull * m); if (h == key) return 1; if (h < key) lo = m + 1; else hi = m; }
    (void)n; return 0;
}
static unsigned char *skdb_patch(const unsigned char *d, u64f n, u64f *outlen) {
    if (n < 0x1c || memcmp(d, "SKDB", 4) || gp_rd32(d + 4) != 9 || gp_rd32(d + 8) != 0x1c || gp_rd32(d + 16) != 0 || gp_rd32(d + 24) != 0) return 0;
    gp_u32 ic = gp_rd32(d + 12), sc = gp_rd32(d + 20);
    if (0x1cull + 8ull * ic + 2ull * sc != n) return 0;
    if (!skdb_has(d, n, gp_hash("UI_MainMenu_Skin1_Desc"))) return 0;          // not the menu text table
    gp_u32 add = 0, chars = 0; gp_u32 keys[N(DESC)];
    for (unsigned i = 0; i < N(DESC); i++) {
        keys[i] = gp_hash(DESC[i].key);
        if (!skdb_has(d, n, keys[i])) { add++; chars += (gp_u32)gp_strlen(DESC[i].text) + 1; }
    }
    if (!add) return 0;
    u64f on = n + 8ull * add + 2ull * chars;
    unsigned char *o = gp_alloc(on);
    if (!o) return 0;
    memcpy(o, d, 0x1c);
    gp_wr32(o + 12, ic + add); gp_wr32(o + 20, sc + chars);
    // merged index: existing entries + new ones, sorted by key hash
    unsigned char *oi = o + 0x1c; gp_u32 k = 0, ni = 0;
    gp_u32 nk[N(DESC)], nc[N(DESC)], cpos = sc;
    for (unsigned i = 0; i < N(DESC); i++) if (!skdb_has(d, n, keys[i])) { nk[ni] = keys[i]; nc[ni] = cpos; cpos += (gp_u32)gp_strlen(DESC[i].text) + 1; ni++; }
    for (gp_u32 a = 0; a < ni; a++) for (gp_u32 b = a + 1; b < ni; b++) if (nk[b] < nk[a]) { gp_u32 t = nk[a]; nk[a] = nk[b]; nk[b] = t; t = nc[a]; nc[a] = nc[b]; nc[b] = t; }
    gp_u32 j = 0;
    for (gp_u32 i = 0; i < ic; i++) {
        gp_u32 h = gp_rd32(d + 0x1c + 8ull * i);
        while (j < ni && nk[j] < h) { gp_wr32(oi + 8ull * k, nk[j]); gp_wr32(oi + 8ull * k + 4, nc[j]); k++; j++; }
        memcpy(oi + 8ull * k, d + 0x1c + 8ull * i, 8); k++;
    }
    while (j < ni) { gp_wr32(oi + 8ull * k, nk[j]); gp_wr32(oi + 8ull * k + 4, nc[j]); k++; j++; }
    unsigned char *os = oi + 8ull * k;
    memcpy(os, d + 0x1c + 8ull * ic, 2ull * sc);
    unsigned char *w = os + 2ull * sc;
    for (unsigned i = 0; i < N(DESC); i++) {
        if (skdb_has(d, n, keys[i])) continue;
        for (const char *t = DESC[i].text; *t; t++) { *w++ = (unsigned char)*t; *w++ = 0; }
        *w++ = 0; *w++ = 0;
    }
    *outlen = on;
    return o;
}

// ---------------------------------------------------------------- bundles (BNDL v6): list the mod's new files
// A new file is only used when a loaded bundle lists it (path + uncompressed size). Each entry is added to every
// bundle that lists its anchor: the stock skin icon (UI texture bundle) for the icons, the Talion version of the
// same effect for Prologue Talion's flurry-finisher effects.
typedef struct { const char *path; gp_u32 size; const char *anchor; } bnadd;
static const bnadd BNADD[] = {
    { "interface\\textures\\hud\\questicons\\new\\kraken\\prologuetalion.tex", 16616, "interface\\textures\\hud\\skillscrest.tex" },
    { "interface\\textures\\hud\\questicons\\new\\kraken\\pretalion.tex", 16611, "interface\\textures\\hud\\skillscrest.tex" },
    { "interface\\textures\\hud\\questicons\\new\\kraken\\talionnazgulold.tex", 16617, "interface\\textures\\hud\\skillscrest.tex" },
    { "fx\\characters\\player\\wraithability\\shatterkill\\flurry_ender_1_pt.fxp", 5813, "fx\\characters\\player\\wraithability\\shatterkill\\flurry_ender_1.fxp" },
    { "fx\\characters\\player\\wraithability\\shatterkill\\flurry_ender_3_pt.fxp", 5813, "fx\\characters\\player\\wraithability\\shatterkill\\flurry_ender_3.fxp" },
    { "fx\\characters\\player\\wraithability\\shatterkill\\flurry_ender_5_pt.fxp", 5813, "fx\\characters\\player\\wraithability\\shatterkill\\flurry_ender_5.fxp" },
    { "fx\\characters\\player\\wraithability\\gtd_flurry\\gtd_flurry_ender_1_pt.fxp", 4160, "fx\\characters\\player\\wraithability\\gtd_flurry\\gtd_flurry_ender_1.fxp" },
    { "fx\\characters\\player\\wraithability\\gtd_flurry\\gtd_flurry_ender_2_pt.fxp", 4140, "fx\\characters\\player\\wraithability\\gtd_flurry\\gtd_flurry_ender_2.fxp" },
    { "fx\\characters\\player\\wraithability\\gtd_flurry\\gtd_flurry_ender_3_pt.fxp", 4160, "fx\\characters\\player\\wraithability\\gtd_flurry\\gtd_flurry_ender_3.fxp" },
    { "fx\\characters\\player\\wraithability\\gtd_flurry\\gtd_flurry_ender_4_pt.fxp", 4140, "fx\\characters\\player\\wraithability\\gtd_flurry\\gtd_flurry_ender_4.fxp" },
    { "fx\\characters\\player\\wraithability\\gtd_flurry\\gtd_flurry_ender_5_pt.fxp", 4160, "fx\\characters\\player\\wraithability\\gtd_flurry\\gtd_flurry_ender_5.fxp" },
    { "fx\\characters\\player\\wraithability\\gtd_flurry\\gtd_flurry_ender_6_pt.fxp", 4140, "fx\\characters\\player\\wraithability\\gtd_flurry\\gtd_flurry_ender_6.fxp" },
    { "characters\\modelcharacters\\player\\unique\\fxlods\\talion_prologuewraith_fxlod.skel", 231006, "characters\\modelcharacters\\player\\unique\\fxlods\\talion_celebrimborwraith_fxlod.skel" },
    { "characters\\modelcharacters\\player\\unique\\fxlods\\talion_prologuewraith_fxlod.mesh", 3912365, "characters\\modelcharacters\\player\\unique\\fxlods\\talion_celebrimborwraith_fxlod.skel" },
    // Old Nazgul Talion: the pre-1.18 Dark Talion wraith body, listed next to the retail body it replaces
    { "characters\\modelcharacters\\player\\bodies\\body_darktalion_oldwraith\\player_body_darktalion_oldwraith.skel", 6971, "characters\\modelcharacters\\player\\bodies\\body_darktalion\\player_body_darktalion.skel" },
    { "characters\\modelcharacters\\player\\bodies\\body_darktalion_oldwraith\\player_body_darktalion_oldwraith.mesh", 2169735, "characters\\modelcharacters\\player\\bodies\\body_darktalion\\player_body_darktalion.skel" },
    // ... and the old wraith hair with its faceplate (second container) plus the faceplate's helmet materials and textures
#define NZH "characters\\modelcharacters\\player\\hair\\darktalionwraith_hair\\player_darktalionwraith_hair.skel"
    { "characters\\modelcharacters\\player\\hair\\darktalionwraith_hair_old\\player_darktalionwraith_hair_old.skel", 6876, NZH },
    { "characters\\modelcharacters\\player\\hair\\darktalionwraith_hair_old\\player_darktalionwraith_hair_old.mesh", 411162, NZH },
    { "characters\\modelcharacters\\player\\armor\\blacknum_armor\\player_blacknumt4_armor_helmdkwraith.mat", 1432, NZH },
    { "characters\\modelcharacters\\player\\armor\\blacknum_armor\\player_blacknumt4_armor_helmetdkecho.mat", 1444, NZH },
    { "characters\\modelcharacters\\player\\armor\\blacknum_armor\\player_blacknumt4_armor_helmet_d.tex", 699325, NZH },
    { "characters\\modelcharacters\\player\\armor\\blacknum_armor\\player_blacknumt4_armor_helmet_n.tex", 1398389, NZH },
    { "characters\\modelcharacters\\player\\armor\\blacknum_armor\\player_blacknumt4_armor_helmet_s.tex", 175037, NZH },
    // ... and the arms-only flurry ghost (replaces Dark Talion's hooded ghost for Old Nazgul Talion's own FX key)
#define NZF "fx\\characters\\player\\wraithability\\"
    { "characters\\modelcharacters\\player\\unique\\fxlods\\talion_nazgularms_fxlod.skel", 220557, "characters\\modelcharacters\\player\\unique\\fxlods\\talion_darktalionwraith_fxlod.skel" },
    { "characters\\modelcharacters\\player\\unique\\fxlods\\talion_nazgularms_fxlod.mesh", 1404976, "characters\\modelcharacters\\player\\unique\\fxlods\\talion_darktalionwraith_fxlod.skel" },
    { "characters\\modelcharacters\\player\\unique\\fxlods\\talion_nazgulwraith_fxlod.skel", 220557, "characters\\modelcharacters\\player\\unique\\fxlods\\talion_darktalionwraith_fxlod.skel" },
    { "characters\\modelcharacters\\player\\unique\\fxlods\\talion_nazgulwraith_fxlod.mesh", 3830234, "characters\\modelcharacters\\player\\unique\\fxlods\\talion_darktalionwraith_fxlod.skel" },
    { NZF "shatterkill\\flurry_ender_1_nz.fxp", 3186, NZF "shatterkill\\flurry_ender_1_dt.fxp" },
    { NZF "shatterkill\\flurry_ender_3_nz.fxp", 3186, NZF "shatterkill\\flurry_ender_3_dt.fxp" },
    { NZF "shatterkill\\flurry_ender_5_nz.fxp", 3186, NZF "shatterkill\\flurry_ender_5_dt.fxp" },
    { NZF "gtd_flurry\\gtd_flurry_ender_1_nz.fxp", 4725, NZF "gtd_flurry\\gtd_flurry_ender_1_dt.fxp" },
    { NZF "gtd_flurry\\gtd_flurry_ender_2_nz.fxp", 4705, NZF "gtd_flurry\\gtd_flurry_ender_2_dt.fxp" },
    { NZF "gtd_flurry\\gtd_flurry_ender_3_nz.fxp", 4725, NZF "gtd_flurry\\gtd_flurry_ender_3_dt.fxp" },
    { NZF "gtd_flurry\\gtd_flurry_ender_4_nz.fxp", 4705, NZF "gtd_flurry\\gtd_flurry_ender_4_dt.fxp" },
    { NZF "gtd_flurry\\gtd_flurry_ender_5_nz.fxp", 4725, NZF "gtd_flurry\\gtd_flurry_ender_5_dt.fxp" },
    { NZF "gtd_flurry\\gtd_flurry_ender_6_nz.fxp", 4705, NZF "gtd_flurry\\gtd_flurry_ender_6_dt.fxp" },
};
static unsigned char *bndl_patch(const unsigned char *d, u64f n, u64f *outlen) {
    if (n < 0x14 || memcmp(d, "BNDL", 4) || gp_rd32(d + 4) != 6) return 0;
    gp_u32 A = gp_rd32(d + 8), B = gp_rd32(d + 12), cnt = gp_rd32(d + 16);
    u64f base = 0x14 + 4ull * cnt;
    if (base + B + 4ull * cnt > n || base + A >= n) return 0;
    const char *typ = (const char *)d + base + A;
    int have[N(BNADD)] = { 0 }, anch[N(BNADD)] = { 0 };
    int is_ui = gp_endswith(typ, "UI_Textures");
    for (gp_u32 i = 0; i < cnt; i++) {
        const char *nm = (const char *)d + base + gp_rd32(d + base + B + 4ull * i);
        for (unsigned k = 0; k < N(BNADD); k++) {
            if (gp_streq(nm, BNADD[k].path)) have[k] = 1;
            if (gp_streq(nm, BNADD[k].anchor)) anch[k] = 1;
        }
    }
    gp_u32 add = 0, addfx = 0;
    for (unsigned k = 0; k < N(BNADD); k++) {
        if (k < 3 && !is_ui) anch[k] = 0;                  // icons: only the UI texture bundle
        if (anch[k] && !have[k]) { add++; if (k >= 3) addfx++; }
    }
    if (!add) return 0;
    if (addfx) gp_log("bundle gets Prologue Talion effects:", typ, addfx);
    // rebuild: header, sizes, names (each padded to 4), type string (padded), offsets
    u64f on = n + 4ull * add + 4ull * add + 256ull * add;
    unsigned char *o = gp_alloc(on);
    if (!o) return 0;
    gp_u32 nc = cnt + add; u64f nbase = 0x14 + 4ull * nc;
    unsigned char *blob = o + nbase; u64f bl = 0;
    gp_u32 *offs = gp_alloc(4ull * nc);
    if (!offs) { gp_free(o); return 0; }
    for (gp_u32 i = 0; i < cnt; i++) {
        const char *nm = (const char *)d + base + gp_rd32(d + base + B + 4ull * i);
        u64f l = gp_strlen(nm) + 1; offs[i] = (gp_u32)bl;
        memcpy(blob + bl, nm, l); bl += l; while (bl & 3) blob[bl++] = 0;
        gp_wr32(o + 0x14 + 4ull * i, gp_rd32(d + 0x14 + 4ull * i));
    }
    gp_u32 i = cnt;
    for (unsigned k = 0; k < N(BNADD); k++) {
        if (!anch[k] || have[k]) continue;
        u64f l = gp_strlen(BNADD[k].path) + 1; offs[i] = (gp_u32)bl;
        memcpy(blob + bl, BNADD[k].path, l); bl += l; while (bl & 3) blob[bl++] = 0;
        gp_wr32(o + 0x14 + 4ull * i, BNADD[k].size); i++;
    }
    gp_u32 nA = (gp_u32)bl; u64f tl = gp_strlen(typ) + 1;
    memcpy(blob + bl, typ, tl); bl += tl; while (bl & 3) blob[bl++] = 0;
    gp_u32 nB = (gp_u32)bl;
    for (gp_u32 x = 0; x < nc; x++) { gp_wr32(blob + bl, offs[x]); bl += 4; }
    memcpy(o, "BNDL", 4); gp_wr32(o + 4, 6); gp_wr32(o + 8, nA); gp_wr32(o + 12, nB); gp_wr32(o + 16, nc);
    gp_free(offs);
    *outlen = nbase + bl;
    return o;
}
