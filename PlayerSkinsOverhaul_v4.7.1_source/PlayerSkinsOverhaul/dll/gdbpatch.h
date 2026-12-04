// gdbpatch.h - applies a PSOP symbolic patch (made by make_patch.py) to a GADB v17 game.gamedb image in memory.
//
// The patch names every record by category + record name and every value by meaning (record reference by name,
// struct-array element, pool string by text, new pool data, plain number), so it can be applied to any game.gamedb,
// including one another mod has changed. Records the patch does not mention are copied unchanged.
//
// Needs from the includer: gp_alloc(size) / gp_free(p), gp_log(const char *msg, const char *arg, long long n)
// and memcpy/memcmp/memset.
#include "hashtab.h"

typedef unsigned char gp_u8;
typedef unsigned short gp_u16;
typedef unsigned int gp_u32;
typedef unsigned long long gp_u64;

static gp_u32 gp_rd32(const gp_u8 *p) { return p[0] | p[1] << 8 | p[2] << 16 | (gp_u32)p[3] << 24; }
static gp_u16 gp_rd16(const gp_u8 *p) { return (gp_u16)(p[0] | p[1] << 8); }
static void gp_wr32(gp_u8 *p, gp_u32 v) { p[0] = (gp_u8)v; p[1] = (gp_u8)(v >> 8); p[2] = (gp_u8)(v >> 16); p[3] = (gp_u8)(v >> 24); }
static gp_u64 gp_strlen(const char *s) { gp_u64 n = 0; while (s[n]) n++; return n; }
static gp_u32 gp_hash(const char *s) { gp_u32 x = 0; for (; *s; s++) x = x * 0x397 + (gp_u32)(int)HASH_T[(gp_u8)*s]; return x; }

// ------------------------------------------------------------------------------------------------ database walk
typedef struct { gp_u8 kind; gp_u32 name; gp_u32 hdr; gp_u32 count; gp_u32 first; } gp_block;   // kind 'S','D','C'
typedef struct {
    const gp_u8 *b; gp_u64 len;
    gp_u32 base, pool_end, psize;
    gp_block *blk; gp_u32 nblk;
    gp_u32 *cs; gp_u32 ncs;            // indices into blk of the non-D blocks (reference block numbers)
    gp_u32 *ent; gp_u32 nent;          // entry offsets, block by block
    gp_u32 *ent_at;                    // first index into ent per block
} gp_db;

static const char *gp_str(const gp_db *d, gp_u32 off) {      // printable non-empty pool string or 0
    gp_u64 a = (gp_u64)d->base + off;
    if (a >= d->pool_end) return 0;
    const char *s = (const char *)d->b + a;
    gp_u64 i = 0;
    for (; a + i < d->pool_end && s[i]; i++) if ((gp_u8)s[i] < 32 || (gp_u8)s[i] >= 127) return 0;
    return (i && a + i < d->pool_end) ? s : 0;
}
static int gp_startswith(const char *s, const char *p) { while (*p) if (*s++ != *p++) return 0; return 1; }
static int gp_endswith(const char *s, const char *p) { gp_u64 a = gp_strlen(s), b = gp_strlen(p); return a >= b && !memcmp(s + a - b, p, b); }
static int gp_streq(const char *a, const char *b) { while (*a && *a == *b) a++, b++; return *a == *b; }

static void gp_close(gp_db *d) {
    if (d->blk) gp_free(d->blk);
    if (d->cs) gp_free(d->cs);
    if (d->ent) gp_free(d->ent);
    if (d->ent_at) gp_free(d->ent_at);
    d->blk = 0; d->cs = 0; d->ent = 0; d->ent_at = 0;
}

static int gp_open(gp_db *d, const gp_u8 *b, gp_u64 len) {
    memset(d, 0, sizeof *d);
    d->b = b; d->len = len; d->base = 0x47;
    if (len < 0x100 || memcmp(b, "GADB", 4) || gp_rd32(b + 4) != 17) { gp_log("not a GADB v17 database", 0, -1); return 0; }
    d->psize = gp_rd32(b + 8);
    d->pool_end = d->base + d->psize;
    gp_u32 ndesc = gp_rd32(b + 0x1C);
    gp_u64 p = (gp_u64)d->pool_end + 15ull * ndesc;
    if (p + 8 > len || gp_rd32(b + p) != 0) { gp_log("unexpected data after the layout table", 0, -1); return 0; }
    gp_u32 want = gp_rd32(b + p + 4);           // number of category + struct blocks
    p += 8;
    // pass 1: count blocks and entries; pass 2: fill
    for (int pass = 0; pass < 2; pass++) {
        gp_u64 q = p; gp_u32 nb = 0, ne = 0;
        while (q + 24 <= len) {
            gp_u32 w0 = gp_rd32(b + q), w1 = gp_rd32(b + q + 4), w2 = gp_rd32(b + q + 8), w3 = gp_rd32(b + q + 12), w4 = gp_rd32(b + q + 16);
            const char *n0 = gp_str(d, w0);
            gp_u8 kind; gp_u32 cnt; gp_u64 r;
            if (n0 && w2 == 0x4C && gp_str(d, w1) && (w4 == 0 || w4 == 1)) { kind = 'S'; cnt = w3; r = q + 24; }
            else if (n0 && gp_startswith(n0, "DEFAULT_RECORD_NAME")) { kind = 'D'; cnt = 1; r = q; }
            else if (n0 && gp_str(d, w2) && gp_endswith(gp_str(d, w2), "gdb.category06")) { kind = 'C'; cnt = w4; r = q + 24; }
            else break;
            if (pass) { gp_block *k = &d->blk[nb]; k->kind = kind; k->name = w0; k->hdr = (gp_u32)q; k->count = cnt; k->first = (gp_u32)r; d->ent_at[nb] = ne; }
            for (gp_u32 i = 0; i < cnt; i++) {
                if (r + 12 > len) { gp_log("database walk ran past the end", 0, -1); return 0; }
                gp_u32 nf = kind == 'S' ? gp_rd16(b + r) : gp_rd16(b + r + 4);
                if (pass) d->ent[ne] = (gp_u32)r;
                ne++;
                r += (kind == 'S' ? 8 : 12) + 4ull * nf;
            }
            nb++; q = r;
        }
        if (!pass) {
            if (q > len || len - q > 16) { gp_log("database walk did not reach the end of the file", 0, (long long)(len - q)); return 0; }
            d->nblk = nb; d->nent = ne;
            d->blk = gp_alloc(sizeof(gp_block) * (nb + 1)); d->ent = gp_alloc(4ull * (ne + 1)); d->ent_at = gp_alloc(4ull * (nb + 1));
            d->cs = gp_alloc(4ull * (nb + 1));
            if (!d->blk || !d->ent || !d->ent_at || !d->cs) { gp_log("out of memory", 0, -1); gp_close(d); return 0; }
        }
    }
    for (gp_u32 i = 0; i < d->nblk; i++) if (d->blk[i].kind != 'D') d->cs[d->ncs++] = i;
    if (d->ncs != want) gp_log("note: block count differs from the table header", 0, d->ncs);
    return 1;
}

static gp_u32 gp_entry(const gp_db *d, gp_u32 bi, gp_u32 ri) { return d->ent[d->ent_at[bi] + ri]; }
static int gp_cat(const gp_db *d, const char *name, int want_kind) {     // -> cs index or -1
    for (gp_u32 c = 0; c < d->ncs; c++) {
        const gp_block *k = &d->blk[d->cs[c]];
        if (k->kind != want_kind) continue;
        const char *n = gp_str(d, k->name);
        if (n && gp_streq(n, name)) return (int)c;
    }
    return -1;
}
static int gp_rec(const gp_db *d, int ci, const char *name) {           // -> record index or -1
    const gp_block *k = &d->blk[d->cs[ci]];
    for (gp_u32 r = 0; r < k->count; r++) {
        const char *n = gp_str(d, gp_rd32(d->b + gp_entry(d, d->cs[ci], r)));
        if (n && gp_streq(n, name)) return (int)r;
    }
    return -1;
}
// first "\0s\0" in [from, pool_end) -> pool offset of s, or -1
static long long gp_find_str(const gp_db *d, const char *s, gp_u64 from) {
    gp_u64 n = gp_strlen(s);
    const gp_u8 *b = d->b;
    for (gp_u64 a = from; a + n + 2 <= d->pool_end; a++) {
        if (b[a] == 0 && b[a + n + 1] == 0 && b[a + 1] == (gp_u8)s[0] && !memcmp(b + a + 1, s, n)) {
            if (a + 1 < d->base) continue;
            return (long long)(a + 1 - d->base);
        }
    }
    return -1;
}

// ------------------------------------------------------------------------------------------------ patch reader
typedef struct { const gp_u8 *p, *end; int bad; } gp_rd;
static gp_u32 gp_g32(gp_rd *r) { if (r->p + 4 > r->end) { r->bad = 1; return 0; } gp_u32 v = gp_rd32(r->p); r->p += 4; return v; }
static gp_u32 gp_g16(gp_rd *r) { if (r->p + 2 > r->end) { r->bad = 1; return 0; } gp_u32 v = gp_rd16(r->p); r->p += 2; return v; }
static gp_u32 gp_g8(gp_rd *r) { if (r->p + 1 > r->end) { r->bad = 1; return 0; } return *r->p++; }
static const gp_u8 *gp_gbytes(gp_rd *r, gp_u32 n) { if (r->p + n > r->end) { r->bad = 1; return 0; } const gp_u8 *v = r->p; r->p += n; return v; }

typedef struct { gp_u64 at, del; const gp_u8 *data; gp_u64 n; } gp_edit;    // replace [at, at+del) with data[n]

#define GP_MAXSTR 2048
#define GP_MAXREC 1024
#define GP_MAXITEM 64

static int gp_cmp_edit(const gp_edit *a, const gp_edit *b) { return a->at < b->at ? -1 : a->at > b->at ? 1 : 0; }

static void gp_skip_fields(gp_rd *r, gp_u32 nf) {
    for (gp_u32 f = 0; f < nf && !r->bad; f++) {
        gp_u32 k = gp_g8(r);
        if (k == 0 || k == 1 || k == 2 || k == 5) gp_g32(r);
        else if (k == 3 || k == 4) { gp_g32(r); gp_g32(r); }
        else if (k == 6) { gp_u32 n = gp_g16(r); gp_gbytes(r, n); }
        else r->bad = 1;
    }
}

// Returns a new buffer (gp_alloc) with the patched database in *out / *outlen, or 0 (database left alone).
static int gp_apply(const gp_u8 *db, gp_u64 len, const gp_u8 *patch, gp_u64 plen, gp_u8 **out, gp_u64 *outlen) {
    static char strbuf[1 << 17];
    static const char *str[GP_MAXSTR];
    gp_db d; gp_rd r = { patch, patch + plen, 0 };
    *out = 0; *outlen = 0;
    gp_u32 pver = plen >= 8 ? gp_rd32(patch + 4) : 0;
    if (plen < 8 || memcmp(patch, "PSOP", 4) || (pver != 1 && pver != 2)) { gp_log("bad patch data", 0, -1); return 0; }
    r.p += 8;
    gp_u32 ns = gp_g32(&r), sb = 0;
    if (ns > GP_MAXSTR) return 0;
    for (gp_u32 i = 0; i < ns; i++) {
        gp_u32 n = gp_g16(&r); const gp_u8 *s = gp_gbytes(&r, n);
        if (r.bad || sb + n + 1 > sizeof strbuf) return 0;
        memcpy(strbuf + sb, s, n); strbuf[sb + n] = 0; str[i] = strbuf + sb; sb += n + 1;
    }
    if (!gp_open(&d, db, len)) return 0;

    int ok = 0;
    gp_edit *ed = 0; gp_u8 *heap = 0;
    static gp_u8 *blobs[GP_MAXREC]; int nblobs = 0;
    // pool items
    gp_u32 nitem = gp_g32(&r);
    if (nitem > GP_MAXITEM) goto done;
    static struct { int kind; gp_u32 s; const gp_u8 *bytes; gp_u32 n; long long off; } item[GP_MAXITEM];
    for (gp_u32 i = 0; i < nitem; i++) {
        item[i].kind = gp_g8(&r);
        if (item[i].kind == 0) { item[i].s = gp_g32(&r); if (item[i].s >= ns) r.bad = 1; }
        else { item[i].n = gp_g16(&r); item[i].bytes = gp_gbytes(&r, item[i].n); }
    }
    if (r.bad) goto done;
    // the pool tail: strings reused when already in the pool (search from the pool start), else appended padded to 4
    static gp_u8 tail[4096]; gp_u32 tl = 0;
    for (gp_u32 i = 0; i < nitem; i++) {
        if (item[i].kind == 0) {
            long long f = gp_find_str(&d, str[item[i].s], d.base - 1);
            if (f >= 0) { item[i].off = f; continue; }
            gp_u64 n = gp_strlen(str[item[i].s]) + 1, pad = (0 - n) & 3;
            if (tl + n + pad > sizeof tail) goto done;
            item[i].off = d.psize + tl;
            memcpy(tail + tl, str[item[i].s], n); memset(tail + tl + n, 0, pad); tl += (gp_u32)(n + pad);
        } else {
            if (tl + item[i].n > sizeof tail) goto done;
            item[i].off = d.psize + tl;
            memcpy(tail + tl, item[i].bytes, item[i].n); tl += item[i].n;
        }
    }
    gp_u32 nrec = gp_g32(&r);
    if (r.bad || nrec > GP_MAXREC) goto done;
    {   // a database that already has one of our new records was patched before (e.g. by the old .arch06): leave it alone
        gp_rd s = r;
        for (gp_u32 i = 0; i < nrec && !s.bad; i++) {
            gp_u32 c = gp_g32(&s), n = gp_g32(&s), isnew = gp_g8(&s);
            gp_g32(&s); gp_g32(&s); gp_g32(&s); gp_u32 nf = gp_g32(&s);
            for (gp_u32 f = 0; f < nf && !s.bad; f++) {
                gp_u32 k = gp_g8(&s);
                if (k == 0 || k == 1 || k == 2 || k == 5) gp_g32(&s);
                else if (k == 3 || k == 4) { gp_g32(&s); gp_g32(&s); }
                else if (k == 6) { gp_u32 m = gp_g16(&s); gp_gbytes(&s, m); }
            }
            if (isnew && c < ns && n < ns) {
                int ci = gp_cat(&d, str[c], 'C');
                if (ci >= 0 && gp_rec(&d, ci, str[n]) >= 0) { gp_log("already patched (record exists):", str[n], -1); ok = -1; goto done; }
            }
        }
    }
    // pass 1: locate records, count new ones per category, check field counts
    static struct { gp_u32 cat, name; int isnew; int lcat, lrec; gp_u32 base_nf, nf; const gp_u8 *fields; int ci, ri; } rec[GP_MAXREC];
    static int newcount[GP_MAXREC], newci[GP_MAXREC]; int nnewcat = 0, bad_nf = 0;
    for (gp_u32 i = 0; i < nrec; i++) {
        rec[i].cat = gp_g32(&r); rec[i].name = gp_g32(&r); rec[i].isnew = gp_g8(&r);
        gp_u32 lc = gp_g32(&r), ln = gp_g32(&r);
        rec[i].base_nf = gp_g32(&r); rec[i].nf = gp_g32(&r);
        if (r.bad || rec[i].cat >= ns || rec[i].name >= ns || rec[i].nf > 4096) goto done;
        rec[i].lcat = -1; rec[i].lrec = -1;
        if (lc == 0xFFFFFFFEu) { rec[i].lcat = -2; rec[i].lrec = (int)ln; }      // v2: a new layout (header index)
        else if (lc != 0xFFFFFFFFu) {
            if (lc >= ns || ln >= ns) goto done;
            rec[i].lcat = gp_cat(&d, str[lc], 'C');
            if (rec[i].lcat < 0 || (rec[i].lrec = gp_rec(&d, rec[i].lcat, str[ln])) < 0) { gp_log("missing layout record", str[ln], -1); goto done; }
        }
        rec[i].fields = r.p;
        for (gp_u32 f = 0; f < rec[i].nf; f++) {          // skip the field list for now
            gp_u32 k = gp_g8(&r);
            if (k == 0 || k == 1 || k == 2 || k == 5) gp_g32(&r);
            else if (k == 3 || k == 4) { gp_g32(&r); gp_g32(&r); }
            else if (k == 6) { gp_u32 n = gp_g16(&r); gp_gbytes(&r, n); }
            else r.bad = 1;
        }
        if (r.bad) goto done;
        rec[i].ci = gp_cat(&d, str[rec[i].cat], 'C');
        if (rec[i].ci < 0) { gp_log("missing category", str[rec[i].cat], -1); goto done; }
        int found = gp_rec(&d, rec[i].ci, str[rec[i].name]);
        if (rec[i].isnew) {
            if (found >= 0) { gp_log("already patched (record exists):", str[rec[i].name], -1); ok = -1; goto done; }
            int j = 0; while (j < nnewcat && newci[j] != rec[i].ci) j++;
            if (j == nnewcat) { newci[j] = rec[i].ci; newcount[j] = 0; nnewcat++; }
            const gp_block *k = &d.blk[d.cs[rec[i].ci]];
            if (k->count) {
                const char *last = gp_str(&d, gp_rd32(d.b + gp_entry(&d, d.cs[rec[i].ci], k->count - 1)));
                if (!last || gp_hash(str[rec[i].name]) <= gp_hash(last)) { gp_log("new record would not sort last:", str[rec[i].name], -1); goto done; }
            }
            rec[i].ri = (int)k->count + newcount[j]++;
            if (rec[i].lcat == -1) goto done;
        } else {
            if (found < 0) { gp_log("missing record", str[rec[i].name], -1); goto done; }
            rec[i].ri = found;
            gp_u32 q = gp_entry(&d, d.cs[rec[i].ci], (gp_u32)found);
            gp_u32 nf = gp_rd16(d.b + q + 4);
            if (nf != rec[i].base_nf) { gp_log("record has an unexpected field count:", str[rec[i].name], nf); bad_nf = 1; }
        }
    }
    if (bad_nf) goto done;
    // v2 sections: new layout descriptors, the record headers that use them, new struct entries
    gp_u32 nnd = 0, nnh = 0, nsg = 0; const gp_u8 *ndesc_b = 0;
    static struct { gp_u8 nd, b10, b11; gp_u32 rel; } nh[64];
    static struct { int ci; gp_u32 n; const gp_u8 *at; gp_u32 bytes; } sg[16];
    gp_u32 ndesc0 = gp_rd32(d.b + 0x1C), nsnew = 0; gp_u64 sgsz = 0;
    if (pver == 2) {
        nnd = gp_g32(&r); if (r.bad || nnd > 64) goto done;
        ndesc_b = gp_gbytes(&r, 15 * nnd);
        nnh = gp_g32(&r); if (r.bad || nnh > 64) goto done;
        for (gp_u32 i = 0; i < nnh; i++) { nh[i].nd = (gp_u8)gp_g8(&r); nh[i].rel = gp_g32(&r); nh[i].b10 = (gp_u8)gp_g8(&r); nh[i].b11 = (gp_u8)gp_g8(&r); if (nh[i].rel + nh[i].nd > nnd) r.bad = 1; }
        nsg = gp_g32(&r); if (r.bad || nsg > 16) goto done;
        for (gp_u32 g = 0; g < nsg; g++) {
            gp_u32 bn = gp_g32(&r); sg[g].n = gp_g32(&r);
            if (r.bad || bn >= ns) goto done;
            sg[g].ci = gp_cat(&d, str[bn], 'S');
            if (sg[g].ci < 0) { gp_log("missing struct block", str[bn], -1); goto done; }
            sg[g].at = r.p;
            for (gp_u32 e = 0; e < sg[g].n && !r.bad; e++) {
                gp_u32 src = gp_g32(&r), nf = gp_g32(&r);
                if (src >= d.blk[d.cs[sg[g].ci]].count || nf > 4096) r.bad = 1;
                gp_skip_fields(&r, nf);
                sgsz += 8 + 4ull * nf;
            }
            if (r.bad) goto done;
            nsnew += sg[g].n;
        }
        for (gp_u32 i = 0; i < nrec; i++) if (rec[i].lcat == -2 && (gp_u32)rec[i].lrec >= nnh) goto done;
    }
    // pass 2: build the replacement bytes of every record
    gp_u64 heapsz = 0;
    for (gp_u32 i = 0; i < nrec; i++) heapsz += 12 + 4ull * rec[i].nf;
    heap = gp_alloc(heapsz + 16);
    ed = gp_alloc(sizeof(gp_edit) * (nrec + nnewcat + 2 * nsg + 12));
    if (!heap || !ed) goto done;
    gp_u64 hp = 0; gp_u32 ne = 0; long long dfields = 0; gp_u32 nnew = 0;
    gp_u8 hdr[12];
    for (gp_u32 i = 0; i < nrec; i++) {
        gp_u8 *o = heap + hp;
        gp_u32 q = rec[i].isnew ? 0 : gp_entry(&d, d.cs[rec[i].ci], (gp_u32)rec[i].ri);
        if (!rec[i].isnew) memcpy(o, d.b + q, 12);
        if (rec[i].lcat == -2) {
            gp_u32 id = ndesc0 + nh[rec[i].lrec].rel;
            o[6] = nh[rec[i].lrec].nd; o[7] = (gp_u8)id; o[8] = (gp_u8)(id >> 8); o[9] = (gp_u8)(id >> 16);
            o[10] = nh[rec[i].lrec].b10; o[11] = nh[rec[i].lrec].b11;
        } else if (rec[i].lcat >= 0) {
            gp_u32 lq = gp_entry(&d, d.cs[rec[i].lcat], (gp_u32)rec[i].lrec);
            memcpy(o + 6, d.b + lq + 6, 6);
            if (gp_rd16(d.b + lq + 4) != rec[i].nf) { gp_log("layout record has a different field count:", str[rec[i].name], -1); goto done; }
        }
        o[4] = (gp_u8)rec[i].nf; o[5] = (gp_u8)(rec[i].nf >> 8);
        if (rec[i].isnew) {
            long long so = gp_find_str(&d, str[rec[i].name], d.base - 1);
            if (so < 0) for (gp_u32 k = 0; k < nitem; k++) if (item[k].kind == 0 && gp_streq(str[item[k].s], str[rec[i].name])) so = item[k].off;
            if (so < 0) { gp_log("new record name not in the pool", str[rec[i].name], -1); goto done; }
            gp_wr32(o, (gp_u32)so);
        }
        gp_rd fr = { rec[i].fields, patch + plen, 0 };
        for (gp_u32 f = 0; f < rec[i].nf; f++) {
            gp_u32 k = gp_g8(&fr), v = 0;
            if (k == 0) {                                   // keep the database's own value
                gp_u32 j = gp_g32(&fr);
                if (j >= rec[i].base_nf) goto done;
                v = gp_rd32(d.b + q + 12 + 4 * j);
            } else if (k == 1) v = gp_g32(&fr);
            else if (k == 2) {                              // pool string by text
                gp_u32 s = gp_g32(&fr);
                long long so = gp_find_str(&d, str[s], 0);
                if (so < 0) { gp_log("string not in the pool:", str[s], -1); goto done; }
                v = (gp_u32)so;
            } else if (k == 3 || k == 4) {                  // record / struct element reference
                gp_u32 c = gp_g32(&fr), n = gp_g32(&fr);
                int ci = gp_cat(&d, str[c], k == 3 ? 'C' : 'S'), ri = -1;
                if (ci < 0) { gp_log("missing block", str[c], -1); goto done; }
                if (k == 3) {
                    ri = gp_rec(&d, ci, str[n]);
                    if (ri < 0) for (gp_u32 x = 0; x < nrec; x++) if (rec[x].isnew && rec[x].ci == ci && gp_streq(str[rec[x].name], str[n])) ri = rec[x].ri;
                    if (ri < 0) { gp_log("missing record", str[n], -1); goto done; }
                } else {
                    ri = (int)n;
                    gp_u32 lim = d.blk[d.cs[ci]].count;
                    for (gp_u32 g = 0; g < nsg; g++) if (sg[g].ci == ci) lim += sg[g].n;
                    if (n >= lim) { gp_log("struct element out of range", str[c], n); goto done; }
                }
                if (ci > 0xfff || ri > 0xfffff) goto done;
                v = ((gp_u32)ci << 20) | (gp_u32)ri;
            } else if (k == 5) {                            // new pool data
                gp_u32 it = gp_g32(&fr);
                if (it >= nitem) goto done;
                v = (gp_u32)item[it].off;
            } else goto done;                               // (6: existing vec constant - not used by this patch)
            if (fr.bad) goto done;
            gp_wr32(o + 12 + 4 * f, v);
        }
        gp_u64 sz = 12 + 4ull * rec[i].nf;
        if (rec[i].isnew) {
            dfields += rec[i].nf; nnew++;
        } else {
            dfields += (long long)rec[i].nf - (long long)rec[i].base_nf;
            ed[ne].at = q; ed[ne].del = 12 + 4ull * rec[i].base_nf; ed[ne].data = o; ed[ne].n = sz; ne++;
        }
        hp += sz;
    }
    // v2: new struct entries go right after the last entry of their block; the block's count grows
    static gp_u8 *sgblob[16]; static gp_u32 sgcnt[16];
    for (gp_u32 g = 0; g < nsg; g++) sgblob[g] = 0;
    for (gp_u32 g = 0; g < nsg; g++) {
        const gp_block *k = &d.blk[d.cs[sg[g].ci]];
        gp_rd fr = { sg[g].at, patch + plen, 0 };
        gp_u64 tot = 0;
        { gp_rd t = fr; for (gp_u32 e = 0; e < sg[g].n; e++) { gp_g32(&t); gp_u32 nf = gp_g32(&t); gp_skip_fields(&t, nf); tot += 8 + 4ull * nf; } }
        gp_u8 *blob = gp_alloc(tot + 4);
        if (!blob) goto done;
        sgblob[g] = blob;
        gp_u64 bo = 0;
        for (gp_u32 e = 0; e < sg[g].n; e++) {
            gp_u32 src = gp_g32(&fr), nf = gp_g32(&fr);
            gp_u32 sq = gp_entry(&d, d.cs[sg[g].ci], src);
            if (gp_rd16(d.b + sq) != nf) { gp_log("struct entry source has a different field count", 0, src); goto done; }
            memcpy(blob + bo, d.b + sq, 8);
            for (gp_u32 f = 0; f < nf; f++) {
                gp_u32 kk = gp_g8(&fr), v = 0;
                if (kk == 1) v = gp_g32(&fr);
                else if (kk == 2) {
                    gp_u32 si = gp_g32(&fr);
                    long long so = gp_find_str(&d, str[si], 0);
                    if (so < 0) { gp_log("string not in the pool:", str[si], -1); goto done; }
                    v = (gp_u32)so;
                } else if (kk == 3 || kk == 4) {
                    gp_u32 c = gp_g32(&fr), n = gp_g32(&fr);
                    int ci = gp_cat(&d, str[c], kk == 3 ? 'C' : 'S'), ri = -1;
                    if (ci < 0) { gp_log("missing block", str[c], -1); goto done; }
                    if (kk == 3) {
                        ri = gp_rec(&d, ci, str[n]);
                        if (ri < 0) for (gp_u32 x = 0; x < nrec; x++) if (rec[x].isnew && rec[x].ci == ci && gp_streq(str[rec[x].name], str[n])) ri = rec[x].ri;
                        if (ri < 0) { gp_log("missing record", str[n], -1); goto done; }
                    } else {
                        gp_u32 lim = d.blk[d.cs[ci]].count;
                        for (gp_u32 h = 0; h < nsg; h++) if (sg[h].ci == ci) lim += sg[h].n;
                        if (n >= lim) { gp_log("struct element out of range", str[c], n); goto done; }
                        ri = (int)n;
                    }
                    if (ci > 0xfff || ri > 0xfffff) goto done;
                    v = ((gp_u32)ci << 20) | (gp_u32)ri;
                } else if (kk == 5) {
                    gp_u32 it = gp_g32(&fr);
                    if (it >= nitem) goto done;
                    v = (gp_u32)item[it].off;
                } else goto done;
                if (fr.bad) goto done;
                gp_wr32(blob + bo + 8 + 4 * f, v);
            }
            bo += 8 + 4ull * nf;
            dfields += nf;
        }
        gp_u32 lq = gp_entry(&d, d.cs[sg[g].ci], k->count - 1);
        ed[ne].at = lq + 8 + 4ull * gp_rd16(d.b + lq); ed[ne].del = 0; ed[ne].data = blob; ed[ne].n = tot; ne++;
        gp_wr32((gp_u8 *)&sgcnt[g], k->count + sg[g].n);
        ed[ne].at = k->hdr + 12; ed[ne].del = 4; ed[ne].data = (const gp_u8 *)&sgcnt[g]; ed[ne].n = 4; ne++;
    }
    // new records go right after the last record of their category; the category's count grows
    static gp_u32 cnt_bytes[GP_MAXREC];
    for (int j = 0; j < nnewcat; j++) {
        const gp_block *k = &d.blk[d.cs[newci[j]]];
        gp_u64 end = k->first;
        if (k->count) { gp_u32 lq = gp_entry(&d, d.cs[newci[j]], k->count - 1); end = lq + 12 + 4ull * gp_rd16(d.b + lq + 4); }
        // concatenate this category's new records (they are contiguous in heap only if listed together; copy)
        gp_u64 tot = 0;
        for (gp_u32 i = 0; i < nrec; i++) if (rec[i].isnew && rec[i].ci == newci[j]) tot += 12 + 4ull * rec[i].nf;
        gp_u8 *blob = gp_alloc(tot + 4);
        if (!blob) goto done;
        blobs[nblobs++] = blob;
        gp_u64 bo = 0, hp2 = 0;
        for (gp_u32 i = 0; i < nrec; i++) {
            gp_u64 sz = 12 + 4ull * rec[i].nf;
            if (rec[i].isnew && rec[i].ci == newci[j]) { memcpy(blob + bo, heap + hp2, sz); bo += sz; }
            hp2 += sz;
        }
        ed[ne].at = end; ed[ne].del = 0; ed[ne].data = blob; ed[ne].n = tot; ne++;
        gp_wr32((gp_u8 *)&cnt_bytes[j], k->count + (gp_u32)newcount[j]);
        ed[ne].at = k->hdr + 16; ed[ne].del = 4; ed[ne].data = (const gp_u8 *)&cnt_bytes[j]; ed[ne].n = 4; ne++;
    }
    // pool tail (+ zero padding so the data after a grown layout table stays 4-byte aligned) + header counts
    { gp_u32 pad = (0u - 15u * nnd) & 3; if (tl + pad > sizeof tail) goto done; memset(tail + tl, 0, pad); tl += pad; }
    ed[ne].at = d.pool_end; ed[ne].del = 0; ed[ne].data = tail; ed[ne].n = tl; ne++;
    static gp_u8 h14[4], h1c[4];
    if (nnd) {
        ed[ne].at = (gp_u64)d.pool_end + 15ull * ndesc0; ed[ne].del = 0; ed[ne].data = ndesc_b; ed[ne].n = 15ull * nnd; ne++;
        gp_wr32(h1c, ndesc0 + nnd);
        ed[ne].at = 0x1C; ed[ne].del = 4; ed[ne].data = h1c; ed[ne].n = 4; ne++;
    }
    if (nsnew) {
        gp_wr32(h14, gp_rd32(d.b + 0x14) + nsnew);
        ed[ne].at = 0x14; ed[ne].del = 4; ed[ne].data = h14; ed[ne].n = 4; ne++;
    }
    memcpy(hdr, d.b + 8, 4); gp_wr32(hdr, d.psize + tl);
    static gp_u8 h10[4], h18[4];
    gp_wr32(h10, gp_rd32(d.b + 0x10) + nnew);
    gp_wr32(h18, (gp_u32)((long long)gp_rd32(d.b + 0x18) + dfields));
    ed[ne].at = 8; ed[ne].del = 4; ed[ne].data = hdr; ed[ne].n = 4; ne++;
    ed[ne].at = 0x10; ed[ne].del = 4; ed[ne].data = h10; ed[ne].n = 4; ne++;
    ed[ne].at = 0x18; ed[ne].del = 4; ed[ne].data = h18; ed[ne].n = 4; ne++;
    // sort edits (insertion sort; few) and build the output
    for (gp_u32 i = 1; i < ne; i++) { gp_edit t = ed[i]; gp_u32 j = i; while (j && gp_cmp_edit(&ed[j - 1], &t) > 0) { ed[j] = ed[j - 1]; j--; } ed[j] = t; }
    gp_u64 olen = len;
    for (gp_u32 i = 0; i < ne; i++) { olen += ed[i].n; olen -= ed[i].del; if (i && ed[i].at < ed[i - 1].at + ed[i - 1].del) { gp_log("overlapping edits", 0, -1); goto done; } }
    if (((tl + 15u * nnd) & 3) != 0) { gp_log("pool growth not a multiple of 4", 0, tl); goto done; }
    gp_u8 *o = gp_alloc(olen);
    if (!o) { gp_log("out of memory for the patched database", 0, (long long)olen); goto done; }
    gp_u64 src = 0, dst = 0;
    for (gp_u32 i = 0; i < ne; i++) {
        memcpy(o + dst, d.b + src, ed[i].at - src); dst += ed[i].at - src;
        memcpy(o + dst, ed[i].data, ed[i].n); dst += ed[i].n;
        src = ed[i].at + ed[i].del;
    }
    memcpy(o + dst, d.b + src, len - src); dst += len - src;
    *out = o; *outlen = dst;
    ok = 1;
    gp_log("patched records:", 0, nrec);
done:
    while (nblobs) gp_free(blobs[--nblobs]);
    for (gp_u32 g = 0; g < 16; g++) if (sgblob[g]) { gp_free(sgblob[g]); sgblob[g] = 0; }
    gp_close(&d);
    if (heap) gp_free(heap);
    if (ed) gp_free(ed);
    return ok;
}
