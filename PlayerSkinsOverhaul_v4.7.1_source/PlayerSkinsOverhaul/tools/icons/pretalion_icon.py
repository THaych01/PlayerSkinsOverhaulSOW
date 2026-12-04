# Pre-ring Talion skin icon: the New Ring with a ranger's blade through it, in the game's silver-on-shadow skin icon style
from PIL import Image, ImageDraw, ImageFilter
exec(open('draw.py').read().split('def sword')[0])      # S, finish()
def emblem():
    m=Image.new('L',(S,S),0); d=ImageDraw.Draw(m); cx=256; cy=262
    # ring (band with a raised bezel at the top for the stone)
    d.ellipse([cx-186,cy-186,cx+186,cy+186],fill=255)
    d.ellipse([cx-146,cy-146,cx+146,cy+146],fill=0)
    d.ellipse([cx-168,cy-168,cx+168,cy+168],outline=0,width=5)          # engraved line on the band
    d.polygon([(cx,34),(cx+46,92),(cx,150),(cx-46,92)],fill=255)        # stone setting
    d.polygon([(cx,62),(cx+20,92),(cx,122),(cx-20,92)],fill=0)          # stone
    # blade through the ring, with a dark halo where it crosses the band
    def blade(grow,fill):
        g=grow
        d.polygon([(cx-26-g,206),(cx+26+g,206),(cx+22+g,420),(cx,496+g),(cx-22-g,420)],fill=fill)           # blade
        d.polygon([(cx-124-g,206-g),(cx+124+g,206-g),(cx+136+g,226+g),(cx+98,222+g),(cx-98,222+g),(cx-136-g,226+g)],fill=fill)   # crossguard
        d.rectangle([cx-15-g,150,cx+15+g,206],fill=fill)                                                    # grip
    blade(10,0); blade(0,255)
    d.polygon([(cx-6,236),(cx+6,236),(cx+4,404),(cx-4,404)],fill=0)       # fuller
    for y in (162,176,190): d.rectangle([cx-15,y,cx+15,y+4],fill=0)       # grip wrap
    return m
img=finish(emblem(),'pretalion_icon')
refs=[Image.open(f+'.png').convert('RGBA') for f in ('prologue_talion_icon',)]
sheet=Image.new('RGBA',(256*2,256),(40,40,48,255))
for k,x in enumerate(refs+[img]):
    bg=Image.new('RGBA',(128,128),(40,40,48,255)); bg.alpha_composite(x); sheet.paste(bg.resize((256,256),Image.LANCZOS),(256*k,0))
sheet.save('pretalion_preview.png')
