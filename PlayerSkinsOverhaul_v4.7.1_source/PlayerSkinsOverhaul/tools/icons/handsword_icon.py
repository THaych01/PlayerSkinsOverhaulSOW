# Pre-Ring Talion icon v2: Celebrimbor's hand (the game's own kraken\talion.tex, decoded to cb_hand.png from a game
# install) behind Prologue Talion's ranger sword, separated by a dark cut-out halo; same silver style as the game icons.
from PIL import Image, ImageDraw, ImageFilter, ImageChops
exec(open('draw.py').read().split('def sword')[0])          # S = 512, finish()
exec(open('sword2.py').read().split('img=finish')[0].split("exec(open('draw.py')")[1].split('\n',1)[1])   # sword()
hand = Image.open('cb_hand.png').convert('RGBA').resize((S, S), Image.LANCZOS)
hand_mask = hand.getchannel('A').point(lambda v: 255 if v > 110 else 0)
# the hand's own dark details (the slit in the palm) stay cut out
lum = hand.convert('L')
hand_mask = ImageChops.multiply(hand_mask, lum.point(lambda v: 255 if v > 90 else 0))
# hand a little smaller and lower, sword on top, centred, tilted slightly
hand_mask = hand_mask.resize((int(S * 0.94), int(S * 0.94)), Image.LANCZOS)
hm = Image.new('L', (S, S), 0); hm.paste(hand_mask, (int(S * 0.0), int(S * 0.05)))
sw = sword().rotate(-8, resample=Image.BICUBIC, center=(256, 256)).resize((int(S * 0.84), int(S * 0.84)), Image.LANCZOS)
sm = Image.new('L', (S, S), 0); sm.paste(sw, (int(S * 0.13), int(S * 0.06)))
halo = sm.filter(ImageFilter.MaxFilter(17))                      # gap around the sword where it crosses the hand
mask = ImageChops.subtract(hm, halo)
mask = ImageChops.lighter(mask, sm)
mask = mask.point(lambda v: 255 if v > 127 else 0)
img = finish(mask, 'pretalion_icon')
refs = [Image.open(f).convert('RGBA') for f in ('cb_hand.png', 'prologue_talion_icon.png')]
sheet = Image.new('RGBA', (256 * 3, 256), (40, 40, 48, 255))
for k, x in enumerate(refs + [img]):
    bg = Image.new('RGBA', (128, 128), (40, 40, 48, 255)); bg.alpha_composite(x); sheet.paste(bg.resize((256, 256), Image.LANCZOS), (256 * k, 0))
sheet.save('handsword_preview.png')
