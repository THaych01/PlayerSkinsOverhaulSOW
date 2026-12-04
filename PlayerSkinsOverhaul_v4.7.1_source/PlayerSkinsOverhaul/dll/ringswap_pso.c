// v4.0 copy of ringswap.c (v22): only the log/state file names differ (PlayerSkinsOverhaul.txt/.state).
// PSO_RingSwap.dll v22 - Player Skins Overhaul companion plugin (ShadowOfWarDllLoader, x64\plugins\).
//
// Prologue Talion and Pre-Ring Talion (model PlayerSkin_Eltariel_NoModelPicker, spare record reused) should wear the New Ring. Saves that ever wore an endgame skin keep Isildur's
// ring item, and every Talion body takes the ring model from that item's appearance record
// (Inventory/ArmorData "AD_Talion_Isildur_Ring"). At runtime the game keeps each database record
// as an object of 8-byte fields (references become pointers to other objects) and finds objects
// through name tables: entry = [ptr][object][category][name][u32 category id][u32 hash].
//
// This plugin:
//   1. finds the record names in the resident string pool and the name-table entries pointing at
//      them, which give the objects;
//   2. in the ring appearance object, swaps the Isildur bundle definition and ring model pointers
//      for the New Ring ones (or back);
//   3. watches the Prologue Talion model object and the other Talion skin model objects with guard
//      pages: whichever the game reads last (menu preview or spawn) decides the ring.
// Log: PlayerSkinsOverhaul.txt next to the DLL (v4.0 file names). Excessive guard hits switch the watch off (logged).
#include <windows.h>

void *memcpy(void *d, const void *s, size_t n) { char *a = d; const char *b = s; while (n--) *a++ = *b++; return d; }
void *memset(void *d, int c, size_t n) { char *a = d; while (n--) *a++ = (char)c; return d; }
int memcmp(const void *x, const void *y, size_t n) { const unsigned char *a = x, *b = y; for (; n; n--, a++, b++) if (*a != *b) return *a - *b; return 0; }
#define N(a) (sizeof(a) / sizeof((a)[0]))
typedef unsigned long long u64;
#define TALION_BODY 6   // ESMCBodyType of every Talion skin; 8 = Baranor/Serka body (left alone)

// ---------------------------------------------------------------- log
static HANDLE g_file = INVALID_HANDLE_VALUE;
static char g_statepath[MAX_PATH];   // PlayerSkinsOverhaul.state: last ring choice, so the next spawn starts right
// game-build specific code addresses (RVAs) of the two ring-data reads we recognise; set by pso_main.c (Steam default)
static unsigned long long g_rip1 = 0x27877f, g_rip2 = 0x4d6aad;
static CRITICAL_SECTION g_cs;
static DWORD g_t0;
static void put(const char *s) { DWORD w; if (g_file != INVALID_HANDLE_VALUE) WriteFile(g_file, s, lstrlenA(s), &w, NULL); }
static void dec(char *o, u64 v) { char t[24]; int n = 0; do { t[n++] = '0' + v % 10; v /= 10; } while (v); for (int i = 0; i < n; i++) o[i] = t[n - 1 - i]; o[n] = 0; }
static void hex(char *o, u64 v) { static const char h[] = "0123456789abcdef"; o[0] = '0'; o[1] = 'x'; for (int i = 11; i >= 0; i--) { o[2 + i] = h[v & 15]; v >>= 4; } o[14] = 0; }
#define NONE ((u64)-1)
static void logx(const char *a, const char *b, u64 n, int hx) {
    char t[32];
    EnterCriticalSection(&g_cs);
    dec(t, GetTickCount() - g_t0); put(t); put(" "); put(a);
    if (b) { put(" "); put(b); }
    if (n != NONE) { put(" "); if (hx) hex(t, n); else dec(t, n); put(t); }
    put("\r\n");
    LeaveCriticalSection(&g_cs);
}

// ---------------------------------------------------------------- safe memory access
static HANDLE g_self;
static int rd(const void *p, void *out, SIZE_T n) { SIZE_T got = 0; return ReadProcessMemory(g_self, p, out, n, &got) && got == n; }
static u64 rq(const void *p) { u64 v = 0; rd(p, &v, 8); return v; }
static int readable(DWORD prot) { DWORD p = prot & 0xff; return p == PAGE_READWRITE || p == PAGE_READONLY || p == PAGE_WRITECOPY; }
static unsigned char g_chunk[1 << 20];
static void walk(void (*cb)(unsigned char *base, const unsigned char *buf, SIZE_T got)) {
    MEMORY_BASIC_INFORMATION mbi;
    unsigned char *p = (unsigned char *)0x10000;
    while ((ULONG_PTR)p < 0x7FFFFFFF0000ULL && VirtualQuery(p, &mbi, sizeof mbi)) {
        unsigned char *base = (unsigned char *)mbi.BaseAddress; SIZE_T sz = mbi.RegionSize;
        if (mbi.State == MEM_COMMIT && (mbi.Type == MEM_PRIVATE || mbi.Type == MEM_MAPPED) &&
            !(mbi.Protect & (PAGE_GUARD | PAGE_NOCACHE | PAGE_WRITECOMBINE)) && readable(mbi.Protect)) {
            for (SIZE_T at = 0; at < sz; at += sizeof g_chunk - 256) {
                SIZE_T want = sz - at < sizeof g_chunk ? sz - at : sizeof g_chunk, got = 0;
                if (base + at <= g_chunk && g_chunk < base + at + want) continue;
                if (!ReadProcessMemory(g_self, base + at, g_chunk, want, &got) || got < 16) break;
                cb(base + at, g_chunk, got);
            }
        }
        p = base + sz;
    }
}

static void dumpmem(const char *title, const void *p, int len) {
    unsigned char b[0x400]; char t[32];
    if (len > (int)sizeof b) len = sizeof b;
    hex(t, (u64)p); logx(title, t, NONE, 0);
    if (!rd(p, b, len)) { logx("   (unreadable)", NULL, NONE, 0); return; }
    for (int r = 0; r < len; r += 16) {
        char line[128]; int k = 0; static const char h[] = "0123456789abcdef";
        line[k++] = ' '; line[k++] = ' '; line[k++] = '+'; line[k++] = h[(r >> 8) & 15]; line[k++] = h[(r >> 4) & 15]; line[k++] = h[r & 15]; line[k++] = ' ';
        for (int c = 0; c < 16; c++) { line[k++] = h[b[r + c] >> 4]; line[k++] = h[b[r + c] & 15]; line[k++] = c == 7 ? '-' : ' '; }
        line[k] = 0; logx(line, NULL, NONE, 0);
    }
}

// ---------------------------------------------------------------- names
// The ring follows the combat profile (Combat/Tree) in use: the game reads the worn skin's profile
// all the time during play, while the skin menu only reads models.
enum { S_BNDL_I, S_BNDL_C, S_AD_I, S_RING_I, S_RING_C, S_T_PT, S_T_PC, S_T_LAST = S_T_PC + 16, S_T_PR, S_PRED, S_GP, S_OFF, S_X0, NS = S_X0 + 14 };
static const char *NAMES[NS] = {
    "bundles\\modelcharacters\\player\\ring\\talion_isildur_ring.bndl",
    "bundles\\modelcharacters\\player\\ring\\talion_celebrimbor_ring.bndl",
    "AD_Talion_Isildur_Ring",
    "Talion_Isildur_Ring",
    "Talion_Celebrimbor_Ring",
    "PlayerSkin_DarkTalion_Intro",          // Prologue Talion's profile (New Ring)
    "Player_Character",                     // every other player profile (Isildur's ring); first = trees-only name
    "Player_Character_NoCelebrimbor", "Player_Character_DarkTalion", "PlayerSkin_Talion_ShadowWar", "PlayerSkin_DarkTalion_Main",
    "PlayerSkin_Celebrimbor_Main", "PlayerSkin_Celebrimbor_ShadowWar",
    "PlayerGraft_Character_Eltariel", "PlayerGraft_Eltariel_ShadowWar", "PlayerGraft_Eltariel_NoCelebrimbor",
    "PlayerGraft_DarkEltariel_Main", "PlayerGraft_DarkEltariel_ShadowWar",
    "PlayerSkin_Baranor_Main", "PlayerSkin_Baranor_ShadowWar", "PlayerSkin_Serka_ShadowWar", "Player_Character_StatuesOfThePast",
    "PlayerSkin_Baranor_Intro",             // Old Nazgul Talion's profile (Isildur's ring)
    "PlayerSkin_Eltariel_NoModelPicker",    // Pre-Ring Talion's model (New Ring)
    "Is_Dark_Talion",                       // v4.6.2: skills menu predicate (Elven Rage / Ringwraith nodes) ...
    "GP_PlayerIsDarkTalion",                // ... tests this item (every skin owns it) ...
    "DLC4_Torvin_SitStool",                 // ... flipped to this never-owned item while Celebrimbor / Pre-Ring Talion is worn
    // models recognised for the skills menu only (Ringwraith side)
    "PlayerSkin_DarkTalion_ShadowWar", "DarkTalion", "PlayerSkin_Talion", "PlayerSkin_Baranor_Main", "PlayerSkin_Serka_Main",
    "PlayerSkin_Eltariel_Main", "PlayerSkin_DarkEltariel_Main", "PlayerSkin_LegendaryEltariel_Main", "PlayerSkin_Eltariel_ShadowWar",
    "PlayerSkin_LegendaryEltariel_ShadowWar", "PlayerSkin_DarkEltariel_ShadowWar", "PlayerSkin_Serka_Main_ShadowWar", "PlayerSkin_Talion_Main",
    "PlayerSkin_Baranor_Intro",             // Old Nazgul Talion's model (Ringwraith side)
};
#define MAXC 8
static unsigned char *g_str[NS][MAXC]; static int g_nstr[NS];
static void cb_strings(unsigned char *base, const unsigned char *buf, SIZE_T got) {
    static unsigned char first[256]; static int lens[NS], init;
    if (!init) { for (int s = 0; s < NS; s++) { first[(unsigned char)NAMES[s][0]] = 1; lens[s] = lstrlenA(NAMES[s]); } init = 1; }
    for (SIZE_T i = 1; i + 1 < got; i++) {
        if (!first[buf[i]] || buf[i - 1] != 0) continue;
        for (int s = 0; s < NS; s++) {
            int L = lens[s];
            if (i + L + 1 <= got && buf[i + L] == 0 && memcmp(buf + i, NAMES[s], L) == 0 && g_nstr[s] < MAXC) g_str[s][g_nstr[s]++] = base + i;
        }
    }
}

// name-table entries: qword pointing at a name, followed by a small category id
typedef struct { unsigned char *entry; unsigned char *obj; unsigned cat; int name; } Entry;
static Entry g_ent[512]; static int g_nent;
#define HS 2048
static u64 g_hs[HS]; static int g_hsn[HS];
static void hs_add(u64 v, int s) { unsigned h = (unsigned)((v >> 2) * 2654435761u) & (HS - 1); while (g_hs[h]) h = (h + 1) & (HS - 1); g_hs[h] = v; g_hsn[h] = s; }
static void cb_entries(unsigned char *base, const unsigned char *buf, SIZE_T got) {
    for (SIZE_T i = 0x18; i + 16 <= got; i += 8) {
        u64 v = *(const u64 *)(buf + i);
        if (v < 0x10000 || v > 0x7FFFFFFFFFFFULL) continue;
        unsigned h = (unsigned)((v >> 2) * 2654435761u) & (HS - 1);
        while (g_hs[h]) {
            if (g_hs[h] == v) {
                unsigned cat = *(const unsigned *)(buf + i + 8);
                u64 obj = *(const u64 *)(buf + i - 0x10);
                if (cat >= 0x200 && cat < 0x2000 && obj > 0x10000 && obj < 0x7FFFFFFFFFFFULL && g_nent < (int)N(g_ent)) {
                    g_ent[g_nent].entry = base + i - 0x20; g_ent[g_nent].obj = (unsigned char *)obj; g_ent[g_nent].cat = cat; g_ent[g_nent].name = g_hsn[h]; g_nent++;
                }
                break;
            }
            h = (h + 1) & (HS - 1);
        }
    }
}

// ---------------------------------------------------------------- ring patch state
typedef struct { u64 *addr; u64 off_val, on_val; } Patch;
static Patch g_patch[8]; static int g_npatch;
static volatile LONG g_state = -1;
static void set_state(LONG s, const char *why) {
    if (InterlockedExchange(&g_state, s) == s) return;
    for (int i = 0; i < g_npatch; i++) {
        DWORD old;
        VirtualProtect(g_patch[i].addr, 8, PAGE_READWRITE, &old);
        *g_patch[i].addr = s ? g_patch[i].on_val : g_patch[i].off_val;
        VirtualProtect(g_patch[i].addr, 8, old, &old);
    }
    logx(s ? "RING -> New Ring  for" : "RING -> Isildur   for", why, NONE, 0);
}

// ---------------------------------------------------------------- skills menu predicate (v4.6.2)
// The skills menu shows Ringwraith when predicate Is_Dark_Talion passes (it tests the endgame story item) and Elven Rage
// otherwise. Items persist in the save, so no item can tell the worn skin; instead the predicate's item reference is
// flipped here, from the same skin decision as the ring: Celebrimbor / Pre-Ring Talion -> an item nobody owns.
static u64 *g_mpred; static u64 g_mon, g_moff;
static volatile LONG g_mstate = -1;
static int streq(const char *a, const char *b) { while (*a && *a == *b) { a++; b++; } return *a == *b; }
static int is_elven_model(const char *n) {
    return streq(n, "PlayerSkin_Celebrimbor_ShadowWar") || streq(n, "PlayerSkin_Celebrimbor_Main") || streq(n, "PlayerSkin_Eltariel_NoModelPicker");
}
static void set_menu(LONG s, const char *why) {
    if (!g_mpred || InterlockedExchange(&g_mstate, s) == s) return;
    DWORD old;
    VirtualProtect(g_mpred, 8, PAGE_READWRITE, &old);
    *g_mpred = s ? g_moff : g_mon;
    VirtualProtect(g_mpred, 8, old, &old);
    logx(s ? "SKILLS MENU -> Elven Rage  for" : "SKILLS MENU -> Ringwraith  for", why, NONE, 0);
}

// ---------------------------------------------------------------- guard-page watch
typedef struct { unsigned char *lo, *hi; const char *name; int newring; } Range;
static Range g_rng[40]; static int g_nrng;
typedef struct { unsigned char *page; DWORD prot; } Page;
static Page g_pg[64]; static int g_npg;
static volatile LONG g_active, g_hits, g_ours, g_win, g_wint;
static DWORD g_tls = TLS_OUT_OF_INDEXES;
static void arm(void) { for (int i = 0; i < g_npg; i++) { DWORD o; VirtualProtect(g_pg[i].page, 4096, g_pg[i].prot | PAGE_GUARD, &o); } }
static void disarm(void) { for (int i = 0; i < g_npg; i++) { DWORD o; VirtualProtect(g_pg[i].page, 4096, g_pg[i].prot, &o); } }
// ---- diagnostics for ring builds (reads of the ring appearance object)
typedef struct { u64 v; const char *name; int isentry; int ismodel; } MRef;
static MRef g_mref[96]; static int g_nmref;
static volatile LONG g_adlogs;
static void diag_ad_read(PCONTEXT c, unsigned char *a) {
    if (InterlockedIncrement(&g_adlogs) > 40) return;
    char t[32];
    hex(t, c->Rip); logx("RING BUILD READ  rip", t, NONE, 0);
    hex(t, (u64)a); logx("   address", t, NONE, 0);
    u64 st[64]; if (rd((void *)c->Rsp, st, sizeof st))
        for (int i = 0; i < 64; i++) if (st[i] >= 0x140001000ULL && st[i] < 0x143000000ULL) { hex(t, st[i]); logx("   stack ret?", t, i, 0); }
    u64 regs[14] = { c->Rcx, c->Rdx, c->R8, c->R9, c->Rbx, c->Rsi, c->Rdi, c->Rbp, c->R12, c->R13, c->R14, c->R15, c->Rax, c->R10 };
    static const char *rn[14] = { "rcx", "rdx", "r8", "r9", "rbx", "rsi", "rdi", "rbp", "r12", "r13", "r14", "r15", "rax", "r10" };
    for (int r = 0; r < 14; r++) {
        u64 v = regs[r];
        for (int m = 0; m < g_nmref; m++) if (v == g_mref[m].v) { logx("   reg IS model", g_mref[m].name, r, 0); logx("      reg", rn[r], NONE, 0); }
        if (v < 0x10000 || v > 0x7FFFFFFFFFFFULL) continue;
        u64 buf[256]; if (!rd((void *)v, buf, sizeof buf)) continue;
        for (int j = 0; j < 256; j++)
            for (int m = 0; m < g_nmref; m++)
                if (buf[j] == g_mref[m].v) { logx("   model ref in object at reg", rn[r], NONE, 0); logx("      model", g_mref[m].name, 8 * j, 1); }
    }
}

static LONG CALLBACK veh(PEXCEPTION_POINTERS ep) {
    if (!g_active) return EXCEPTION_CONTINUE_SEARCH;
    if (ep->ExceptionRecord->ExceptionCode == STATUS_SINGLE_STEP) {
        // one instruction after a guarded access: put the guard straight back, so no access is ever missed
        int pi = (int)(LONG_PTR)TlsGetValue(g_tls);
        if (!pi) return EXCEPTION_CONTINUE_SEARCH;
        TlsSetValue(g_tls, 0);
        DWORD o; VirtualProtect(g_pg[pi - 1].page, 4096, g_pg[pi - 1].prot | PAGE_GUARD, &o);
        return EXCEPTION_CONTINUE_EXECUTION;
    }
    if (ep->ExceptionRecord->ExceptionCode != STATUS_GUARD_PAGE_VIOLATION) return EXCEPTION_CONTINUE_SEARCH;
    unsigned char *a = (unsigned char *)ep->ExceptionRecord->ExceptionInformation[1];
    int ours = 0;
    for (int i = 0; i < g_npg; i++) if (a >= g_pg[i].page && a < g_pg[i].page + 4096) { ours = i + 1; break; }
    if (!ours) return EXCEPTION_CONTINUE_SEARCH;
    TlsSetValue(g_tls, (LPVOID)(LONG_PTR)ours);
    ep->ContextRecord->EFlags |= 0x100;                       // trap after this one instruction
    // the guard flag is gone from this page now; the access just retries. The re-arm thread puts
    // it back within 100 ms, so each page costs at most ~10 exceptions per second.
    InterlockedIncrement(&g_hits);
    for (int i = 0; i < g_nrng; i++)
        if (a >= g_rng[i].lo && a < g_rng[i].hi) {
            InterlockedIncrement(&g_ours);
            if (g_rng[i].newring == 3) {                     // ring being built: [rdi+0xa0] = the model being built
                PCONTEXT c = ep->ContextRecord;
                if (c->Rip == (u64)GetModuleHandleA(NULL) + g_rip1) {
                    // the model being built: [rbp+0x280] / [r9+0x368] when a new look is being built
                    // (preview), otherwise [rdi+0xa0] (rdi can still hold the previous skin while previewing)
                    u64 src[3] = { c->Rbp + 0x280, c->R9 + 0x368, c->Rdi + 0xa0 };
                    int done = 0;
                    for (int k = 0; k < 3 && !done; k++) {
                        u64 mv = 0;
                        if (src[k] < 0x10000 || !rd((void *)src[k], &mv, 8)) continue;
                        for (int m = 0; m < g_nmref; m++)
                            if (g_mref[m].ismodel && g_mref[m].v == mv) { set_state((g_mref[m].name == NAMES[S_T_PT] || g_mref[m].name == NAMES[S_T_PR]) ? 1 : 0, g_mref[m].name); set_menu(is_elven_model(g_mref[m].name), g_mref[m].name); done = 1; break; }
                    }
                    if (!done) { static volatile LONG unk; if (InterlockedIncrement(&unk) <= 12) { char t[32]; for (int k = 0; k < 3; k++) { u64 mv = 0; rd((void *)src[k], &mv, 8); hex(t, mv); logx("  skills menu: unknown model pointer", t, k, 0); } } }
                }
                else if (c->Rip == (u64)GetModuleHandleA(NULL) + g_rip2) {
                    // earlier read (before the ring files are loaded, e.g. at spawn): the character's model is
                    // at [rcx+0x538] (and [rcx+0x4c0]) in this caller
                    u64 m1 = 0, m2 = 0; const char *n1 = 0, *n2 = 0;
                    if (c->Rcx > 0x10000) { rd((void *)(c->Rcx + 0x538), &m1, 8); rd((void *)(c->Rcx + 0x4c0), &m2, 8); }
                    for (int m = 0; m < g_nmref; m++) if (g_mref[m].ismodel) { if (g_mref[m].v == m1) n1 = g_mref[m].name; if (g_mref[m].v == m2) n2 = g_mref[m].name; }
                    static volatile LONG nl; if (InterlockedIncrement(&nl) <= 0) { logx("  early read: +538", n1 ? n1 : "-", NONE, 0); logx("              +4c0", n2 ? n2 : "-", NONE, 0); }
                    (void)n1; (void)n2;   // v20 decided here; that was wrong once (normal Talion got the New Ring files)
                    if (g_adlogs < 6) diag_ad_read(c, a);
                }
                else {
                    if (g_adlogs < 6) diag_ad_read(c, a);
                    static u64 seen[16]; static int nseen; int f = 0;
                    for (int k = 0; k < nseen; k++) if (seen[k] == c->Rip) f = 1;
                    if (!f && nseen < 16) { seen[nseen++] = c->Rip; char t[32]; hex(t, c->Rip - (u64)GetModuleHandleA(NULL)); logx("  ring data read elsewhere, exe+", t, g_state, 0); }
                }
                break;
            }
            if (g_rng[i].newring == 2) {                     // bundle definition read: log transitions only
                static const char *last; static DWORD lastt;
                DWORD now = GetTickCount();
                if (last != g_rng[i].name || now - lastt > 2000) logx("  bundle loaded:", g_rng[i].name, g_state, 0);
                last = g_rng[i].name; lastt = now;
            }
            break;
        }
    return EXCEPTION_CONTINUE_EXECUTION;
}
static DWORD WINAPI rearm_thread(LPVOID u) {
    (void)u;
    for (;;) { Sleep(100); if (g_active) arm(); }
    return 0;
}

// ---------------------------------------------------------------- setup
static unsigned char *obj_for(int name, unsigned cat) {
    for (int i = 0; i < g_nent; i++) if (g_ent[i].name == name && g_ent[i].cat == cat) return g_ent[i].obj;
    return 0;
}
static void try_slots(u64 p, const u64 *arr, int f, unsigned char *bd_i) {
    int n = f == -1 ? 1 : f >= 2000 ? 16 : f >= 1000 ? 32 : f >= 100 ? 4 : 16;
    for (int j = 0; j < n; j++)
        for (int i = 0; i < g_nent; i++) {
            if (g_ent[i].name != S_RING_I || g_ent[i].obj == bd_i || (u64)g_ent[i].obj != arr[j]) continue;
            unsigned char *smp_c = obj_for(S_RING_C, g_ent[i].cat);
            int dup = 0; for (int k = 0; k < g_npatch; k++) if ((u64)g_patch[k].addr == p + 8 * j) dup = 1;
            if (!smp_c || dup || g_npatch >= (int)N(g_patch)) continue;
            g_patch[g_npatch].addr = (u64 *)(p + 8 * j); g_patch[g_npatch].off_val = arr[j]; g_patch[g_npatch].on_val = (u64)smp_c; g_npatch++;
            logx("  ring model pointer: via AD field (100+ = nested)", NULL, f, 0);
            logx("     slot", NULL, j, 0);
            logx("     category", NULL, g_ent[i].cat, 1);
        }
}
static int setup(void) {
    for (int s = 0; s < NS; s++) g_nstr[s] = 0;
    walk(cb_strings);
    for (int s = 0; s < NS; s++) if (!g_nstr[s]) { logx("name not in memory yet:", NAMES[s], NONE, 0); if (s < S_X0) return 0; }
    for (int i = 0; i < HS; i++) g_hs[i] = 0;
    for (int s = 0; s < NS; s++) for (int k = 0; k < g_nstr[s]; k++) hs_add((u64)g_str[s][k], s);
    g_nent = 0;
    walk(cb_entries);
    logx("name-table entries found:", NULL, g_nent, 0);
    for (int i = 0; i < g_nent; i++) {
        char t[32]; hex(t, (u64)g_ent[i].obj);
        logx("  entry", NAMES[g_ent[i].name], g_ent[i].cat, 1);
        logx("     object", t, NONE, 0);
        hex(t, (u64)g_ent[i].entry); logx("     entry at", t, NONE, 0);
    }
    // category ids
    unsigned cat_model = 0, cat_ad = 0;
    // profile table: the category holding both Prologue Talion's profile name and Player_Character_NoCelebrimbor
    for (int i = 0; i < g_nent && !cat_model; i++) {
        if (g_ent[i].name != S_T_PT) continue;
        for (int k = 0; k < g_nent; k++) if (g_ent[k].name == S_T_PC + 1 && g_ent[k].cat == g_ent[i].cat) { cat_model = g_ent[i].cat; break; }
    }
    logx("profile category", NULL, cat_model, 1);
    for (int i = 0; i < g_nent; i++) if (g_ent[i].name == S_AD_I) cat_ad = g_ent[i].cat;          // AD_*: armor data only
    unsigned char *ad = obj_for(S_AD_I, cat_ad);
    if (!cat_model || !ad) { logx("model or armor-data table not found yet", NULL, NONE, 0); return 0; }
    // bundle definition objects: the object whose first field points at the bundle path string
    unsigned char *bd_i = 0, *bd_c = 0;
    for (int i = 0; i < g_nent; i++) {
        if (g_ent[i].name != S_RING_I && g_ent[i].name != S_RING_C) continue;
        u64 f0 = rq(g_ent[i].obj);
        for (int k = 0; k < g_nstr[S_BNDL_I]; k++) if (f0 == (u64)g_str[S_BNDL_I][k]) bd_i = g_ent[i].obj;
        for (int k = 0; k < g_nstr[S_BNDL_C]; k++) if (f0 == (u64)g_str[S_BNDL_C][k]) bd_c = g_ent[i].obj;
    }
    if (!bd_i || !bd_c) { logx("bundle definition objects not found", NULL, NONE, 0); return 0; }
    // references are pointers to name-table entries
    unsigned char *e_bd_i = 0, *e_bd_c = 0;
    for (int i = 0; i < g_nent; i++) { if (g_ent[i].obj == bd_i) e_bd_i = g_ent[i].entry; if (g_ent[i].obj == bd_c) e_bd_c = g_ent[i].entry; }
    dumpmem("armor-data object", ad, 0x60);
    g_npatch = 0;
    u64 adb[12]; rd(ad, adb, sizeof adb);
    for (int f = 0; f < 12; f++)
        if (adb[f] == (u64)e_bd_i) { g_patch[g_npatch].addr = (u64 *)(ad + 8 * f); g_patch[g_npatch].off_val = adb[f]; g_patch[g_npatch].on_val = (u64)e_bd_c; g_npatch++; logx("  bundle reference at AD +", NULL, 8 * f, 1); }
    // picker references: AD fields pointing at picker objects; inside each, a qword equal to the
    // table entry of the Isildur ring model (any category) gets swapped for the New Ring's entry
    for (int f = 0; f < 12; f++) {
        u64 po = adb[f];
        if (po < 0x10000 || po > 0x7FFFFFFFFFFFULL || po == (u64)e_bd_i) continue;
        u64 pb[8]; if (!rd((void *)po, pb, sizeof pb)) continue;
        int hit = 0;
        // struct handle [2][struct table][data][..]: the picker record [body type][ring model ref] is at data
        if (pb[0] == 2 && pb[2] > 0x10000 && pb[2] < 0x7FFFFFFFFFFFULL) {
            po = pb[2];
            if (!rd((void *)po, pb, sizeof pb)) continue;
            dumpmem("  picker record", (void *)po, 0x20);
        }
        for (int j = 0; j < 2; j++)
            for (int i = 0; i < g_nent; i++) {
                if (g_ent[i].name != S_RING_I || (u64)g_ent[i].entry != pb[j] || g_ent[i].obj == bd_i) continue;
                if (j != 1 || pb[0] != TALION_BODY) continue;      // [body type][ring model]: Talion body only
                unsigned char *ec = 0;
                for (int k = 0; k < g_nent; k++) if (g_ent[k].name == S_RING_C && g_ent[k].cat == g_ent[i].cat) ec = g_ent[k].entry;
                if (!ec || g_npatch >= (int)N(g_patch)) continue;
                g_patch[g_npatch].addr = (u64 *)(po + 8 * j); g_patch[g_npatch].off_val = pb[j]; g_patch[g_npatch].on_val = (u64)ec; g_npatch++; hit = 1;
                logx("  ring model reference: AD field", NULL, f, 0);
                logx("     qword", NULL, j, 0);
                logx("     category", NULL, g_ent[i].cat, 1);
            }
        if (hit) logx("  -> picker patched", NULL, NONE, 0);
    }
    {   // skills menu predicate: object of record Is_Dark_Talion, its field holding the table entry of GP_PlayerIsDarkTalion
        unsigned char *po = 0; u64 e_gp = 0, e_off = 0; unsigned cat_gp = 0;
        for (int i = 0; i < g_nent; i++) {
            if (g_ent[i].name == S_PRED) po = g_ent[i].obj;
            if (g_ent[i].name == S_GP) { e_gp = (u64)g_ent[i].entry; cat_gp = g_ent[i].cat; }
        }
        for (int i = 0; i < g_nent; i++) if (g_ent[i].name == S_OFF && g_ent[i].cat == cat_gp) e_off = (u64)g_ent[i].entry;
        logx("skills menu: predicate object", po ? "found" : "MISSING", NONE, 0);
        logx("             story item entry", e_gp ? "found" : "MISSING", NONE, 0);
        logx("             off item entry", e_off ? "found" : "MISSING", NONE, 0);
        if (po && e_gp && e_off) {
            u64 pb[12]; rd(po, pb, sizeof pb);
            dumpmem("  Is_Dark_Talion object", po, 0x60);
            for (int f = 0; f < 12; f++)
                if (pb[f] == e_gp) { g_mpred = (u64 *)(po + 8 * f); g_mon = e_gp; g_moff = e_off; logx("  predicate item field at +", NULL, 8 * f, 1); }
            if (!g_mpred) logx("  predicate item reference not found in the object", NULL, NONE, 0);
        }
    }
    logx("ring patch points:", NULL, g_npatch, 0);
    if (g_npatch != 2) { logx("ABORT: ring appearance object layout not as expected", NULL, NONE, 0); return -1; }
    // watched objects: every skin model (86 fields * 8 bytes) and, observe-only, both bundle definitions
    for (int m = S_T_PT; m < NS + 2; m++) {
        unsigned char *o; int len, kind; const char *nm;
        if (m < NS) { o = obj_for(m, cat_model); len = 0x400; kind = (m == S_T_PT); nm = NAMES[m]; }   // first 128 fields
        else { o = m == NS ? bd_i : bd_c; len = 24; kind = 2; nm = m == NS ? "Isildur ring bundle" : "New Ring bundle"; }
        if (!o) { logx("  object missing:", nm, NONE, 0); continue; }
        if (g_nrng >= (int)N(g_rng)) break;
        g_rng[g_nrng].lo = o; g_rng[g_nrng].hi = o + len; g_rng[g_nrng].name = nm; g_rng[g_nrng].newring = kind; g_nrng++;
        for (unsigned char *pg = (unsigned char *)((ULONG_PTR)o & ~(ULONG_PTR)4095); pg < o + len; pg += 4096) {
            int dup = 0; for (int k = 0; k < g_npg; k++) if (g_pg[k].page == pg) dup = 1;
            if (!dup && g_npg < (int)N(g_pg)) { MEMORY_BASIC_INFORMATION mi; VirtualQuery(pg, &mi, sizeof mi); g_pg[g_npg].page = pg; g_pg[g_npg].prot = mi.Protect & ~PAGE_GUARD; g_npg++; }
        }
    }
    // diagnostics: watch the ring appearance object; collect every model object/entry of the model table
    if (g_nrng < (int)N(g_rng)) {
        g_rng[g_nrng].lo = ad; g_rng[g_nrng].hi = ad + 0x60; g_rng[g_nrng].name = "AD"; g_rng[g_nrng].newring = 3; g_nrng++;
        unsigned char *pg = (unsigned char *)((ULONG_PTR)ad & ~(ULONG_PTR)4095);
        int dup = 0; for (int k = 0; k < g_npg; k++) if (g_pg[k].page == pg) dup = 1;
        if (!dup && g_npg < (int)N(g_pg)) { MEMORY_BASIC_INFORMATION mi; VirtualQuery(pg, &mi, sizeof mi); g_pg[g_npg].page = pg; g_pg[g_npg].prot = mi.Protect & ~PAGE_GUARD; g_npg++; }
    }
    unsigned cat_m = 0;
    for (int i = 0; i < g_nent; i++) if (g_ent[i].name == S_T_PT && g_ent[i].cat != cat_model) cat_m = g_ent[i].cat;
    logx("model category", NULL, cat_m, 1);
    for (int i = 0; i < g_nent && g_nmref + 2 <= (int)N(g_mref); i++) {
        if (g_ent[i].cat != cat_m && g_ent[i].cat != cat_model) continue;
        const char *nm = NAMES[g_ent[i].name];
        g_mref[g_nmref].v = (u64)g_ent[i].obj; g_mref[g_nmref].name = nm; g_mref[g_nmref].isentry = 0; g_mref[g_nmref].ismodel = g_ent[i].cat == cat_m; g_nmref++;
        g_mref[g_nmref].v = (u64)g_ent[i].entry; g_mref[g_nmref].name = nm; g_mref[g_nmref].isentry = 1; g_mref[g_nmref].ismodel = g_ent[i].cat == cat_m; g_nmref++;
    }
    logx("model/profile references for diagnostics:", NULL, g_nmref, 0);
    if (!g_nrng || g_rng[0].newring != 1) { logx("ABORT: Prologue Talion model object not found", NULL, NONE, 0); return -1; }
    {   // v19: only the ring object and the two bundle definitions are watched (skin is decided at ring build)
        int n = 0; Range keep[8]; for (int i = 0; i < g_nrng && n < 8; i++) if (g_rng[i].newring >= 2) keep[n++] = g_rng[i];
        g_nrng = n; for (int i = 0; i < n; i++) g_rng[i] = keep[i];
        int np = 0; Page kp[16];
        for (int i = 0; i < g_npg; i++) {
            int use = 0; for (int r = 0; r < n; r++) if (g_rng[r].lo < g_pg[i].page + 4096 && g_rng[r].hi > g_pg[i].page) use = 1;
            if (use && np < 16) kp[np++] = g_pg[i];
        }
        g_npg = np; for (int i = 0; i < np; i++) g_pg[i] = kp[i];
    }
    logx("watching ranges:", NULL, g_nrng, 0);
    logx("pages:", NULL, g_npg, 0);
    return 1;
}

static unsigned char *g_sel[4]; static int g_nsel;
static DWORD WINAPI sel_thread(LPVOID u) {
    (void)u;
    u64 last[4][6];
    for (int k = 0; k < g_nsel; k++) { rd(g_sel[k], last[k], sizeof last[k]); char t[32]; hex(t, (u64)g_sel[k]); logx("Skin_User_Selection object", t, NONE, 0); dumpmem("   initial", g_sel[k], 0x30); }
    for (;;) {
        Sleep(50);
        for (int k = 0; k < g_nsel; k++) {
            u64 cur[6]; if (!rd(g_sel[k], cur, sizeof cur)) continue;
            if (memcmp(cur, last[k], sizeof cur)) { dumpmem("Skin_User_Selection CHANGED", g_sel[k], 0x30); memcpy(last[k], cur, sizeof cur); }
        }
    }
    return 0;
}

static DWORD WINAPI init_thread(LPVOID u) {
    (void)u;
    logx("START New Ring part (v22)", NULL, NONE, 0);
    Sleep(15000);
    int r = 0;
    for (int tries = 0; tries < 60 && r == 0; tries++) { r = setup(); if (!r) Sleep(10000); }
    if (r != 1) { logx("not active", NULL, NONE, 0); return 0; }
    {   // the ring files load at spawn before the skin can be seen: start with the ring of the last session
        char cc[2] = { '0', '0' }; char c; DWORD got = 0;
        HANDLE h = CreateFileA(g_statepath, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL);
        if (h != INVALID_HANDLE_VALUE) { ReadFile(h, cc, 2, &got, NULL); CloseHandle(h); }
        c = cc[0];
        set_state(c == '1' ? 1 : 0, c == '1' ? "start (last session ended on a New Ring skin)" : "start");
        set_menu(cc[1] == '1' ? 1 : 0, "start (last session)");
    }
    AddVectoredExceptionHandler(1, veh);
    g_active = 1;
    arm();
    CreateThread(NULL, 0, rearm_thread, NULL, 0, NULL);

    LONG saved = -2, msaved = -2;
    for (int t = 1;; t++) {
        Sleep(1000);
        LONG st = g_state;
        LONG ms = g_mstate;
        if ((st != saved && st >= 0) || (ms != msaved && ms >= 0)) {
            HANDLE h = CreateFileA(g_statepath, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
            if (h != INVALID_HANDLE_VALUE) { char c[2] = { st > 0 ? '1' : '0', ms > 0 ? '1' : '0' }; DWORD w; WriteFile(h, c, 2, &w, NULL); CloseHandle(h); saved = st; msaved = ms; }
        }
        if (t % 30 == 0) { logx("status: guard hits", NULL, g_hits, 0); logx("        on watched models", NULL, g_ours, 0); }
    }
    return 0;
}

BOOL WINAPI DllMain(HINSTANCE inst, DWORD reason, LPVOID res) {
    (void)res;
    if (reason != DLL_PROCESS_ATTACH) return TRUE;
    DisableThreadLibraryCalls(inst);
    InitializeCriticalSection(&g_cs);
    g_t0 = GetTickCount(); g_self = GetCurrentProcess(); g_tls = TlsAlloc();
    char path[MAX_PATH]; DWORD n = GetModuleFileNameA(inst, path, MAX_PATH);
    while (n && path[n - 1] != '\\') n--;
    const char *fn = "PlayerSkinsOverhaul.txt"; int i = 0; while (fn[i] && n < MAX_PATH - 1) path[n++] = fn[i++]; path[n] = 0;
    for (int k = 0; k < (int)n; k++) g_statepath[k] = path[k];
    { const char *sf = "PlayerSkinsOverhaul.state"; int k = 0; DWORD m = n - 23; while (sf[k] && m < MAX_PATH - 1) g_statepath[m++] = sf[k++]; g_statepath[m] = 0; }
    g_file = CreateFileA(path, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
#ifdef PSO_NORING
    logx("TEST BUILD: New Ring part DISABLED (crash test)", NULL, NONE, 0);
#else
    CreateThread(NULL, 0, init_thread, NULL, 0, NULL);
#endif
    return TRUE;
}
