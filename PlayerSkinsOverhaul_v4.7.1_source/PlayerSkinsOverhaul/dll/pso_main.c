// PlayerSkinsOverhaul.dll v4.13c-TEST - Player Skins Overhaul as a plugin (Shadow of War DLL Loader, x64\plugins\).
//
// Instead of shipping replacement copies of game.gamedb, string.strdb and ingame_tex.bndl (which clash with every other
// mod that ships those files), this plugin edits whatever copies the game loads, in memory, while they are read:
//   * game.gamedb      - the v3.7 record edits, from a symbolic patch (records by name, values by meaning), so they apply
//                        on top of another mod's database too (gdbpatch.h, data made by make_patch.py)
//   * string.strdb     - adds the two skin descriptions ("Prologue Talion", "Celebrimbor Talion") to every string table
//                        that has the skin menu texts (so other languages show them too)
//   * ingame_tex.bndl  - lists the two skin icons
// The icons themselves are two new files (no other mod has them) in PlayerSkinsOverhaul.arch06.
// It also contains the New Ring plugin (formerly PSO_RingSwap.dll, v22), unchanged.
//
// How: the game reads these files through stream objects (vtable: +8 read, +0x28 tell, +0x30 size, ...). The four
// loader functions below are detoured; the hook reads the whole stream, patches the bytes and hands the original loader
// a small memory stream with the result. Log: PlayerSkinsOverhaul.txt (shared with the ring part) next to the DLL.
#define DllMain ring_DllMain
#include "ringswap_pso.c"
#undef DllMain

#include "pso_patch_data.h"      // const unsigned char PSO_PATCH[]; PSO_PATCH_LEN

static void *gp_alloc(unsigned long long n) { return HeapAlloc(GetProcessHeap(), 0, (SIZE_T)n); }
static void gp_free(void *p) { HeapFree(GetProcessHeap(), 0, p); }
static void gp_log(const char *m, const char *a, long long n) { logx(m, a, n < 0 ? NONE : (u64)n, 0); }
#include "gdbpatch.h"

// ---------------------------------------------------------------- memory stream with the game's stream interface
typedef struct mstream { void **vt; const unsigned char *buf; u64 len, pos; u64 pad[2]; unsigned char err; unsigned char pad2[15]; } mstream;
static void *g_vt[16];
static void ms_release(mstream *s) { (void)s; }
static int ms_read(mstream *s, void *dst, unsigned int n) {
    if (s->err || s->pos + n > s->len) { memset(dst, 0, n); s->err = 1; return 1; }
    memcpy(dst, s->buf + s->pos, n); s->pos += n; return 0;
}
static unsigned char ms_error(mstream *s) { return s->err; }
static unsigned char ms_valid(mstream *s) { (void)s; return 1; }
static int ms_seek(mstream *s, u64 pos) { if (pos > s->len) { s->err = 1; return 1; } s->pos = pos; return 0; }
static u64 ms_tell(mstream *s) { return s->pos; }
static u64 ms_size(mstream *s) { return s->len; }
static void *ms_dtor(mstream *s, int flags) { (void)flags; return s; }
static int ms_write(mstream *s, const void *src, unsigned int n) { (void)src; (void)n; logx("memory stream: unexpected write", NULL, NONE, 0); s->err = 1; return 1; }
static u64 ms_unknown(mstream *s) { (void)s; logx("memory stream: unexpected call", NULL, NONE, 0); return 0; }

typedef u64 (*vt_u64)(void *);
typedef int (*vt_read)(void *, void *, unsigned int);
// Reads the rest of a game stream into a new buffer. 0 if the stream does not look like one we understand.
static unsigned char *slurp(void *stream, u64 *outlen) {
    void **vt = *(void ***)stream;
    u64 size = ((vt_u64)vt[6])(stream), pos = ((vt_u64)vt[5])(stream);
    if (size <= pos || size - pos > (512ull << 20)) { logx("stream: unexpected size", NULL, size, 0); return 0; }
    u64 n = size - pos;
    unsigned char *b = gp_alloc(n + 16);
    if (!b) return 0;
    for (u64 at = 0; at < n;) {
        unsigned int k = (unsigned int)(n - at > (16u << 20) ? (16u << 20) : n - at);
        if (((vt_read)vt[1])(stream, b + at, k)) {
            logx("stream: read failed at", NULL, at, 0);
            ((int (*)(void *, u64))vt[4])(stream, pos);      // seek back so the game can still read it itself
            gp_free(b); return 0;
        }
        at += k;
    }
    *outlen = n;
    return b;
}
static void ms_init(mstream *s, const unsigned char *b, u64 n) { memset(s, 0, sizeof *s); s->vt = g_vt; s->buf = b; s->len = n; }

#include "pso_files.h"

// ---------------------------------------------------------------- hooks
typedef void *(*fn4)(void *, void *, void *, void *);
typedef void *(*fn5)(void *, void *, void *, void *, void *);
static fn4 o_gdb_parse, o_strdb, o_bndl;
static fn5 o_gdb_blob;

typedef unsigned char *(*patcher)(const unsigned char *, u64, u64 *);
static unsigned char *gdb_patch(const unsigned char *d, u64 n, u64 *outlen) {
    unsigned char *o = 0; u64 on = 0;
    if (n < 8 || memcmp(d, "GADB", 4)) return 0;
    if (n < (16ull << 20)) return 0;     // small GADB-format files the game also loads: not game.gamedb, pass through quietly
    DWORD t = GetTickCount();
    int r = gp_apply(d, n, PSO_PATCH, PSO_PATCH_LEN, &o, &on);
    logx(r == 1 ? "game.gamedb patched in ms:" : r == -1 ? "game.gamedb already has the mod's records; left as it is" :
         "game.gamedb NOT patched (see above); the game runs without the mod's database changes", NULL, r == 1 ? GetTickCount() - t : NONE, 0);
    if (r != 1) return 0;
    *outlen = on;
    return o;
}

// common body: read the stream, patch, call the original with a memory stream (or the original data on any failure)
static void *run(const char *what, patcher p, void *stream, void *(*call)(void *, void *), void *ctx) {
    u64 n = 0, on = 0;
    unsigned char *b = slurp(stream, &n);
    if (!b) { logx(what, "could not be read ahead; loading it unchanged", NONE, 0); return call(ctx, stream); }
    unsigned char *o = p(b, n, &on);
    mstream ms;
    if (o) { ms_init(&ms, o, on); logx(what, "patched, bytes:", on, 0); }
    else ms_init(&ms, b, n);
    void *r = call(ctx, &ms);
    if (o) gp_free(o);
    gp_free(b);
    return r;
}
typedef struct { void *a, *b, *c, *d, *e; int which; } args;
static void *call_parse(void *ctx, void *s) { args *a = ctx; return o_gdb_parse(s, a->b, a->c, a->d); }
static void *call_blob(void *ctx, void *s) { args *a = ctx; return o_gdb_blob(s, a->b, a->c, a->d, a->e); }
static void *call_strdb(void *ctx, void *s) { args *a = ctx; return o_strdb(a->a, s, a->c, a->d); }
static void *call_bndl(void *ctx, void *s) { args *a = ctx; return o_bndl(a->a, s, a->c, a->d); }

static void *h_gdb_parse(void *stream, void *patch, void *r8, void *r9) {
    args a = { stream, patch, r8, r9, 0, 0 };
    return run("game.gamedb (stream parse)", gdb_patch, stream, call_parse, &a);
}
static void *h_gdb_blob(void *stream, void *rdx, void *r8, void *r9, void *s5) {
    args a = { stream, rdx, r8, r9, s5, 0 };
    return run("game.gamedb (blob load)", gdb_patch, stream, call_blob, &a);
}
static void *h_strdb(void *self, void *stream, void *r8, void *r9) {
    args a = { self, stream, r8, r9, 0, 0 };
    if (!stream) return o_strdb(self, stream, r8, r9);
    return run("string table", skdb_patch, stream, call_strdb, &a);
}
static void *h_bndl(void *self, void *stream, void *r8, void *r9) {
    args a = { self, stream, r8, r9, 0, 0 };
    if (!stream) return o_bndl(self, stream, r8, r9);
    return run("bundle", bndl_patch, stream, call_bndl, &a);
}

// 15-byte prologues of the four loaders (no RIP-relative instructions): copied to a trampoline, replaced by a jump.
// Two game builds are known: Steam (2018, image 117 MB) and GOG (2022 re-link, image 44 MB). Same code, other
// addresses; the build is recognised by all four prologues matching at that build's addresses.
#define STOLEN 15
enum { H_PARSE, H_BLOB, H_STRDB, H_BNDL, NHOOK };
static const unsigned char HOOK_CODE[NHOOK][STOLEN] = {
    { 0x48,0x8b,0xc4,0x48,0x89,0x58,0x10,0x4c,0x89,0x48,0x20,0x4c,0x89,0x40,0x18 },
    { 0x48,0x8b,0xc4,0x4c,0x89,0x48,0x20,0x4c,0x89,0x40,0x18,0x48,0x89,0x50,0x10 },
    { 0x48,0x89,0x5c,0x24,0x18,0x55,0x56,0x57,0x41,0x56,0x41,0x57,0x48,0x8b,0xec },
    { 0x48,0x8b,0xc4,0x48,0x89,0x58,0x08,0x48,0x89,0x70,0x18,0x48,0x89,0x78,0x20 },
};
static void *const HOOK_FN[NHOOK] = { h_gdb_parse, h_gdb_blob, h_strdb, h_bndl };
static void **const HOOK_ORIG[NHOOK] = { (void **)&o_gdb_parse, (void **)&o_gdb_blob, (void **)&o_strdb, (void **)&o_bndl };
static const char *const HOOK_NAME[NHOOK] = { "gamedb parse", "gamedb blob", "strdb", "bndl" };
typedef struct { const char *name; DWORD hook[NHOOK]; DWORD gen_w, gen_s, post, rip1, rip2; } gamebuild;
static const gamebuild BUILDS[] = {
    { "Steam", { 0x503694, 0x17662b0, 0x1d23228, 0x504c70 }, 0x11a363c, 0x503628, 0x3AD54C, 0x27877f, 0x4d6aad },
    { "GOG",   { 0x232624, 0x1791628, 0x1d3d9f4, 0x233c00 }, 0x11ea19c, 0x2325b8, 0x3DC4FC, 0x2b5d1f, 0x4fcbad },
};
static const gamebuild *g_build;
static const gamebuild *find_build(void) {
    unsigned char *exe = (unsigned char *)GetModuleHandleA(NULL);
    IMAGE_NT_HEADERS64 *nt = (IMAGE_NT_HEADERS64 *)(exe + ((IMAGE_DOS_HEADER *)exe)->e_lfanew);
    DWORD size = nt->OptionalHeader.SizeOfImage;
    for (unsigned b = 0; b < N(BUILDS); b++) {
        int ok = 1;
        for (int i = 0; i < NHOOK && ok; i++)
            ok = BUILDS[b].hook[i] + STOLEN < size && !memcmp(exe + BUILDS[b].hook[i], HOOK_CODE[i], STOLEN);
        if (ok) return &BUILDS[b];
    }
    return 0;
}
static void absjmp(unsigned char *at, void *to) {
    at[0] = 0xFF; at[1] = 0x25; at[2] = at[3] = at[4] = at[5] = 0;
    u64 v = (u64)to; for (int i = 0; i < 8; i++) at[6 + i] = (unsigned char)(v >> (8 * i));
}
static int install_hooks(void) {
    unsigned char *exe = (unsigned char *)GetModuleHandleA(NULL);
    if (!g_build) {
        logx("game code differs from every known build (Steam, GOG)", NULL, NONE, 0);
        logx("database hooks NOT installed (different game version, or already hooked)", NULL, NONE, 0);
        return 0;
    }
    logx("game build:", g_build->name, NONE, 0);
    unsigned char *tramp = VirtualAlloc(NULL, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
    if (!tramp) return 0;
    void *gen_w = exe + g_build->gen_w, *gen_s = exe + g_build->gen_s;      // the game's own wide/narrow string readers (use +8 read)
    g_vt[0] = ms_release; g_vt[1] = ms_read; g_vt[2] = ms_error; g_vt[3] = ms_valid; g_vt[4] = ms_seek; g_vt[5] = ms_tell;
    g_vt[6] = ms_size; g_vt[7] = gen_w; g_vt[8] = gen_s; g_vt[9] = ms_dtor; g_vt[10] = ms_write;
    for (int k = 11; k < 16; k++) g_vt[k] = ms_unknown;
    for (int i = 0; i < NHOOK; i++) {
        unsigned char *t = tramp + 64 * i, *f = exe + g_build->hook[i];
        memcpy(t, f, STOLEN); absjmp(t + STOLEN, f + STOLEN);
        *HOOK_ORIG[i] = t;
        DWORD old;
        VirtualProtect(f, 16, PAGE_EXECUTE_READWRITE, &old);
        absjmp(f, HOOK_FN[i]); f[14] = 0x90;
        VirtualProtect(f, 16, old, &old);
        (void)HOOK_NAME;
    }
    FlushInstructionCache(GetCurrentProcess(), exe, 0x2000000);
    logx("PlayerSkinsOverhaul v4.7-NAZGUL-TEST16: database hooks installed; patch bytes", NULL, PSO_PATCH_LEN, 0);
    return 1;
}


#ifdef PSO_AUDIOLOG
// ---------------------------------------------------------------- diagnostic: Wwise PostEvent log (test builds only)
// PlayerSkinsOverhaul_audio.txt: "<ms> POST ev=<event id> obj=<game object> r=<playing id, 0 = rejected> ext=<n>"
// then one line per external source (dialogue lines are external sources): cookie, file id and file name.
typedef unsigned (*post_t)(unsigned, u64, unsigned, void *, void *, unsigned, void *, unsigned);
static post_t o_post;
static HANDLE g_af = INVALID_HANDLE_VALUE;
static CRITICAL_SECTION g_acs;
static DWORD g_at0;
static char g_ab[1 << 15]; static int g_al;
static void a_put(const char *t) { while (*t) { if (g_al >= (int)sizeof g_ab - 1) { DWORD w; WriteFile(g_af, g_ab, g_al, &w, 0); g_al = 0; } g_ab[g_al++] = *t++; } }
static void a_hex(char *o, u64 v, int n) { static const char h[] = "0123456789abcdef"; for (int i = n - 1; i >= 0; i--) { o[i] = h[v & 15]; v >>= 4; } o[n] = 0; }
static void a_dec(char *o, unsigned v) { char t[12]; int n = 0; do { t[n++] = '0' + v % 10; v /= 10; } while (v); for (int i = 0; i < n; i++) o[i] = t[n - 1 - i]; o[n] = 0; }
static unsigned h_post(unsigned id, u64 obj, unsigned fl, void *cb, void *ck, unsigned next, void *ext, unsigned pid) {
    unsigned r = o_post(id, obj, fl, cb, ck, next, ext, pid);
    char t[40];
    EnterCriticalSection(&g_acs);
    a_dec(t, GetTickCount() - g_at0); a_put(t); a_put(" POST ev="); a_hex(t, id, 8); a_put(t);
    a_put(" obj="); a_hex(t, obj, 16); a_put(t); a_put(" r="); a_hex(t, r, 8); a_put(t);
    a_put(" ext="); a_dec(t, next < 100 ? next : 999); a_put(t); a_put("\r\n");
    if (ext && next && next < 8) {
        unsigned char *e = ext;
        for (unsigned i = 0; i < next; i++, e += 32) {
            a_put("     src cookie="); a_hex(t, *(unsigned *)(e + 0), 8); a_put(t);
            a_put(" file="); a_hex(t, *(unsigned *)(e + 28), 8); a_put(t);
            const unsigned short *w = *(const unsigned short **)(e + 8);
            if (w && (u64)w > 0x10000 && (u64)w < 0x7ff000000000ull) {
                char nm[128]; int k = 0;
                for (; k < 127 && w[k]; k++) nm[k] = (char)(w[k] < 128 ? w[k] : '?');
                nm[k] = 0; a_put(" name="); a_put(nm);
            }
            a_put("\r\n");
        }
    }
    LeaveCriticalSection(&g_acs);
    return r;
}
static DWORD WINAPI a_flusher(LPVOID p) { (void)p; for (;;) { Sleep(1000); EnterCriticalSection(&g_acs); if (g_al) { DWORD w; WriteFile(g_af, g_ab, g_al, &w, 0); g_al = 0; } LeaveCriticalSection(&g_acs); } return 0; }
static void install_audiolog(HINSTANCE inst) {
    static const unsigned char SIG[15] = { 0x48,0x89,0x5c,0x24,0x08,0x48,0x89,0x6c,0x24,0x10,0x48,0x89,0x74,0x24,0x18 };
    unsigned char *exe = (unsigned char *)GetModuleHandleA(NULL), *f = exe + (g_build ? g_build->post : 0x3AD54C);
    if (memcmp(f, SIG, 15)) { logx("audio log: PostEvent differs; not hooked", NULL, NONE, 0); return; }
    char path[MAX_PATH]; DWORD n = GetModuleFileNameA(inst, path, MAX_PATH);
    while (n && path[n - 1] != '\\') n--;
    const char *fn = "PlayerSkinsOverhaul_audio.txt"; for (int i = 0; fn[i] && n < MAX_PATH - 1; i++) path[n++] = fn[i]; path[n] = 0;
    g_af = CreateFileA(path, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (g_af == INVALID_HANDLE_VALUE) return;
    InitializeCriticalSection(&g_acs); g_at0 = GetTickCount();
    unsigned char *t = VirtualAlloc(NULL, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
    if (!t) return;
    memcpy(t, f, 15); absjmp(t + 15, f + 15); o_post = (post_t)t;
    DWORD old; VirtualProtect(f, 16, PAGE_EXECUTE_READWRITE, &old); absjmp(f, h_post); f[14] = 0x90; VirtualProtect(f, 16, old, &old);
    FlushInstructionCache(GetCurrentProcess(), f, 16);
    CreateThread(NULL, 0, a_flusher, NULL, 0, NULL);
    logx("audio log: PostEvent hooked -> PlayerSkinsOverhaul_audio.txt", NULL, NONE, 0);
}
#endif

BOOL WINAPI DllMain(HINSTANCE inst, DWORD reason, LPVOID res) {
    if (reason == DLL_PROCESS_ATTACH && (g_build = find_build()) != 0) { g_rip1 = g_build->rip1; g_rip2 = g_build->rip2; }
    BOOL r = ring_DllMain(inst, reason, res);
    if (reason == DLL_PROCESS_ATTACH) {
        install_hooks();
#ifdef PSO_AUDIOLOG
        install_audiolog(inst);
#endif
    }
    return r;
}

// ---------------------------------------------------------------- ReaperAnon's Middle-Earth Mod Loader (optional)
// The plugin is a normal DLL for both loaders. This only registers a display name, version and description in the
// Middle-Earth Mod Loader's F10 menu; the Shadow of War DLL Loader ignores the export. modloaderapi.h passes
// std::string / std::vector<int> by reference, so the MSVC x64 layouts are built by hand here.
typedef struct { union { char buf[16]; char *ptr; } u; unsigned long long size, cap; } msvc_str;
typedef struct { int *first, *last, *end; } msvc_vec;
typedef struct { void (*RegisterPlugin)(void *self, const msvc_str *name, const msvc_str *shortName, const msvc_vec *ver, const msvc_str *desc); } ml_plugin_vt;

static void ml_str(msvc_str *s, const char *t) {
    unsigned long long n = 0; while (t[n]) n++;
    s->size = n;
    if (n < 16) { for (unsigned long long i = 0; i <= n; i++) s->u.buf[i] = t[i]; s->cap = 15; }
    else { s->u.ptr = (char *)t; s->cap = n; }   // the loader copies it; never frees it
}

__declspec(dllexport) void OnPluginLoad(void **pluginAPI) {
    static int ver[3] = { 4, 7, 0 };
    msvc_str name, shortn, desc; msvc_vec v = { ver, ver + 3, ver + 3 };
    ml_str(&name, "Player Skins Overhaul");
    ml_str(&shortn, "PlayerSkins");
    ml_str(&desc, "Adds Celebrimbor, Prologue Talion, Celebrimbor Talion and Old Nazgul Talion as skins, with their own wraith effects, voices and New Ring. Pick them in the normal skin menu - no settings here. Disabling this entry does not undo the skins; remove PlayerSkinsOverhaul.dll to uninstall.");
    ((ml_plugin_vt *)(*pluginAPI))->RegisterPlugin(pluginAPI, &name, &shortn, &v, &desc);
}
__declspec(dllexport) void OnPluginUnload(void) {}
