import sys
d = open(sys.argv[1], 'rb').read()
lines = [','.join(str(b) for b in d[i:i+28]) + ',' for i in range(0, len(d), 28)]
open(sys.argv[2], 'w').write('// generated from v462.psop (make_patch.py v2 output: v4.6 database + skills menu fix)\nstatic const unsigned char PSO_PATCH[] = {\n' + '\n'.join(lines) + '\n};\n#define PSO_PATCH_LEN sizeof(PSO_PATCH)\n')
