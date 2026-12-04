# Old Nazgul Talion skin icon, v3: ONE skull taken from the game's own skull glyph (the skull of blademelee_p1_child1, same glyph
# as the skulls in Dark Talion's menu icon), sparkles removed, scaled up to fill the icon. 128x128 DXT5 TEXR like the other icons.
# usage: python nazgul_icon_skull2.py <source blademelee_p1_child1.tex> <reference pretalion.tex> <out dir>
import io, struct, sys, os
import numpy as np
from collections import deque
from PIL import Image

def components(mask):
    h, w = mask.shape; lab = np.zeros((h, w), int); n = 0; sizes = {}
    for y in range(h):
        for x in range(w):
            if mask[y, x] and not lab[y, x]:
                n += 1; q = deque([(y, x)]); lab[y, x] = n; c = 0
                while q:
                    cy, cx = q.popleft(); c += 1
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            ny, nx = cy + dy, cx + dx
                            if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not lab[ny, nx]:
                                lab[ny, nx] = n; q.append((ny, nx))
                sizes[n] = c
    return lab, sizes

if __name__ == '__main__':
    src, ref, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    d = open(src, 'rb').read(); im = Image.open(io.BytesIO(d[d.find(b'DDS '):])).convert('RGBA')
    a = np.array(im)
    lab, sizes = components(a[:, :, 3] > 200)
    big = max(sizes, key=sizes.get)
    keep = (lab == big)
    # soft edge pixels next to the kept skull stay (dilate by 2)
    k = keep.copy()
    for _ in range(4):
        k2 = k.copy(); k2[1:] |= k[:-1]; k2[:-1] |= k[1:]; k2[:, 1:] |= k[:, :-1]; k2[:, :-1] |= k[:, 1:]; k = k2
    a[:, :, 3] = np.where(k, a[:, :, 3], 0)
    sk = Image.fromarray(a)
    bb = sk.getbbox(); sk = sk.crop(bb)
    scale = 112 / max(sk.size); sk = sk.resize((max(1, round(sk.width * scale)), max(1, round(sk.height * scale))), Image.LANCZOS)
    res = Image.new('RGBA', (128, 128), (0, 0, 0, 0)); res.alpha_composite(sk, ((128 - sk.width) // 2, (128 - sk.height) // 2))
    res.save(os.path.join(out, 'talionnazgulold.png'))
    res.save(os.path.join(out, 'talionnazgulold.dds'), format='DDS', pixel_format='DXT5')
    old = open(ref, 'rb').read()
    plen = struct.unpack_from('<H', old, 16)[0]; dds_at = old.find(b'DDS '); pend = 18 + plen
    newp = b'interface\\textures\\hud\\questicons\\new\\kraken\\talionnazgulold.tex'
    dds = open(os.path.join(out, 'talionnazgulold.dds'), 'rb').read()
    assert dds[:4] == b'DDS ' and dds[84:88] == b'DXT5' and pend <= dds_at
    open(os.path.join(out, 'talionnazgulold.tex'), 'wb').write(old[:16] + struct.pack('<H', len(newp)) + newp + old[pend:dds_at] + dds)
    sheet = Image.new('RGBA', (256 * 2, 256), (40, 40, 48, 255))
    for kk, p in enumerate((os.path.join(os.path.dirname(os.path.abspath(__file__)), 'prologue_talion_icon.png'), os.path.join(out, 'talionnazgulold.png'))):
        x = Image.open(p).convert('RGBA'); bg = Image.new('RGBA', (128, 128), (40, 40, 48, 255)); bg.alpha_composite(x)
        sheet.paste(bg.resize((256, 256), Image.LANCZOS), (256 * kk, 0))
    sheet.save(os.path.join(out, 'preview.png'))
    print('TEXR size', os.path.getsize(os.path.join(out, 'talionnazgulold.tex')), '(must stay 16617)')
