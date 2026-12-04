// Linux test harness: test_apply base.gamedb patch.psop out.gamedb
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static void *gp_alloc(unsigned long long n) { return malloc(n); }
static void gp_free(void *p) { free(p); }
static void gp_log(const char *m, const char *a, long long n) { printf("%s %s %lld\n", m, a ? a : "", n); }
#include "gdbpatch.h"
static unsigned char *slurp(const char *p, unsigned long long *n) {
    FILE *f = fopen(p, "rb"); if (!f) { perror(p); exit(1); }
    fseek(f, 0, SEEK_END); *n = ftell(f); fseek(f, 0, SEEK_SET);
    unsigned char *b = malloc(*n); if (fread(b, 1, *n, f) != *n) exit(1); fclose(f); return b;
}
int main(int c, char **v) {
    unsigned long long n, pn, on; unsigned char *o;
    unsigned char *b = slurp(v[1], &n), *p = slurp(v[2], &pn);
    int r = gp_apply(b, n, p, pn, &o, &on);
    printf("result %d len %llu\n", r, on);
    if (r == 1) { FILE *f = fopen(v[3], "wb"); fwrite(o, 1, on, f); fclose(f); }
    return r == 1 ? 0 : 1;
}
