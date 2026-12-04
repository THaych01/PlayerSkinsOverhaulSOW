from PIL import Image, ImageDraw, ImageFilter, ImageChops
S=512
def finish(mask, name):
    # silver gradient fill + soft dark shadow, like the game's skin icons
    grad=Image.new('RGBA',(S,S))
    gd=ImageDraw.Draw(grad)
    for y in range(S):
        t=y/S; c=(int(242-40*t),int(245-30*t),int(248-28*t),255); gd.line([(0,y),(S,y)],fill=c)
    shadow=mask.filter(ImageFilter.GaussianBlur(14)).point(lambda v:int(v*0.8))
    out=Image.new('RGBA',(S,S),(0,0,0,0)); sh=Image.new('RGBA',(S,S),(4,6,8,0)); sh.putalpha(shadow)
    out.alpha_composite(sh)
    fill=grad.copy(); fill.putalpha(mask); out.alpha_composite(fill)
    small=out.resize((128,128),Image.LANCZOS); small.save(name+'.png'); return small

def sword():
    m=Image.new('L',(S,S),0); d=ImageDraw.Draw(m)
    cx=256
    # blade
    d.polygon([(cx-22,150),(cx+22,150),(cx+20,400),(cx,462),(cx-20,400)],fill=255)
    # fuller (dark groove) cut
    d.polygon([(cx-5,165),(cx+5,165),(cx+4,380),(cx-4,380)],fill=0)
    # crossguard with downturned ends
    d.polygon([(cx-120,128),(cx+120,128),(cx+132,150),(cx+100,146),(cx+40,152),(cx-40,152),(cx-100,146),(cx-132,150)],fill=255)
    d.ellipse([cx-24,118,cx+24,160],fill=255)
    # grip with wrap gaps
    d.rectangle([cx-13,52,cx+13,120],fill=255)
    for y in (66,82,98): d.rectangle([cx-13,y,cx+13,y+4],fill=0)
    # pommel
    d.ellipse([cx-26,14,cx+26,58],fill=255); d.ellipse([cx-9,27,cx+9,45],fill=0)
    return m
def ranger():
    m=Image.new('L',(S,S),0); d=ImageDraw.Draw(m)
    # hood and shoulders
    d.polygon([(256,40),(330,95),(355,190),(345,260),(430,300),(470,470),(42,470),(82,300),(167,260),(157,190),(182,95)],fill=255)
    # face opening (shadow)
    d.polygon([(256,120),(300,165),(305,235),(256,275),(207,235),(212,165)],fill=0)
    # glinting eyes? keep human: no glow. cloak clasp
    d.ellipse([236,300,276,340],fill=0); d.ellipse([244,308,268,332],fill=255)
    # cloak folds
    for x in (150,205,307,362): d.line([(x,350),(x-10 if x<256 else x+10,468)],fill=0,width=7)
    return m
def tower():
    m=Image.new('L',(S,S),0); d=ImageDraw.Draw(m)
    # two gate towers + gate
    for cx in (150,362):
        d.polygon([(cx-55,470),(cx-42,140),(cx+42,140),(cx+55,470)],fill=255)
        d.polygon([(cx-55,140),(cx,40),(cx+55,140)],fill=255)
        d.rectangle([cx-10,190,cx+10,240],fill=0)
    d.rectangle([195,230,317,470],fill=255)
    for x in range(195,317,24): d.rectangle([x,212,x+14,232],fill=255)
    d.polygon([(220,470),(220,340),(256,300),(292,340),(292,470)],fill=0)
    return m
ims=[finish(sword(),'opt_sword'),finish(ranger(),'opt_ranger'),finish(tower(),'opt_gate')]
refs=[Image.open(f+'.png').convert('RGBA') for f in ('skillscrest','talion')]
sheet=Image.new('RGBA',(256*5,256),(40,40,48,255))
for k,x in enumerate(refs+ims):
    bg=Image.new('RGBA',(128,128),(40,40,48,255)); bg.alpha_composite(x); sheet.paste(bg.resize((256,256),Image.NEAREST),(256*k,0))
sheet.save('options.png')
