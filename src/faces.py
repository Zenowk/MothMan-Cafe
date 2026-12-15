"""Original flat facial decals. Use the eyes, brow angle and mouth silhouette to act."""
from functools import lru_cache
from PIL import Image, ImageDraw

INK='#160f18'
WHITE='#fffcf3'


def _curve(a,b,c):
    return [tuple(round((1-t)**2*x+2*t*(1-t)*y+t*t*z) for x,y,z in zip(a,b,c))
            for t in (i/28 for i in range(29))]


@lru_cache(maxsize=64)
def face(mood, feminine=False, serious=False):
    """The returned RGBA image is shared across roles. Copy before decorating."""
    im=Image.new('RGBA',(768,600))
    d=ImageDraw.Draw(im)
    def stroke(pts,w=21,color=INK):
        d.line(pts,fill=color,width=w,joint='curve')
        for x,y in (pts[0],pts[-1]):
            d.ellipse((x-w/2,y-w/2,x+w/2,y+w/2),color)
    def oval(x,y,rx,ry,fill,outline=None,w=1):
        d.ellipse((x-rx,y-ry,x+rx,y+ry),fill,outline,w)
    surprised=mood in ('shock','gasp','cry')
    tense=mood in ('sad','plead','fear')
    narrowed=mood in ('focus','smirk') or (serious and mood=='smile')
    for side in (-1,1):
        x=384+side*(166 if surprised else 171)
        if mood in ('rest','blink'):
            stroke(_curve((x-76,247),(x,312),(x+76,247)),22)
        elif mood=='grin':
            stroke([(x+side*69,165),(x-side*60,237),(x+side*65,275)],24)
        elif surprised:
            oval(x,248,129,131,WHITE,INK,16)
            oval(x-side*18,250,18 if mood=='shock' else 12,23 if mood=='shock' else 16,INK)
            stroke(_curve((x-side*86,71),(x+side*29,7),(x+side*115,80)),15)
        elif mood=='angry':
            inner,outer=x-side*97,x+side*101
            eye=[(inner,256),(outer,182)]
            d.polygon(eye+_curve(eye[-1],(x+side*62,379),eye[0]),WHITE)
            stroke(_curve(eye[-1],(x+side*62,379),eye[0]),16)
            oval(x-23,264,29,34,INK)
            stroke(eye,25)
            stroke([(inner-side*26,189),(outer+side*10,55)],38)
        elif narrowed:
            # A still, half-lidded stare is the neutral cultivation expression.
            slope=21 if mood=='focus' else -10*side
            stroke([(x-side*102,121+slope),(x+side*95,103-slope)],19)
            d.pieslice((x-56,151,x+56,303),0,180,fill=INK)
            stroke([(x-82,218),(x+82,218)],19)
        else:
            if tense:
                stroke(_curve((x-side*84,93),(x,148),(x+side*96,125)),20)
            oval(x,244,37 if not feminine else 42,78 if not tense else 67,INK)
            if feminine:
                oval(x-10,215,10,16,WHITE)
                stroke([(x+side*22,196),(x+side*54,173)],13)
            if mood=='plead':
                stroke(_curve((x-38,296),(x,313),(x+38,296)),18,'#42c8ff')
                oval(x+side*26,332,14,28,'#6bdbff')
    if mood in ('smile','blink'):
        stroke(_curve((202,377),(362,608),(570,368)),24)
    elif mood=='grin':
        rim=_curve((193,351),(389,377),(575,351))
        bottom=_curve(rim[-1],(391,705),rim[0])
        d.polygon(rim+bottom,'#511129')
        d.polygon(rim+_curve(rim[-1],(381,475),rim[0]),WHITE)
        d.polygon(_curve((284,478),(384,417),(495,478))+_curve((495,478),(388,562),(284,478)),'#ff6171')
        stroke(rim+bottom,17)
    elif mood in ('gasp','shock','cry'):
        top=_curve((250,503),(374,323),(522,503))
        bottom=_curve(top[-1],(388,485),top[0])
        d.polygon(top+bottom,INK)
        stroke(top+bottom,18)
    elif mood=='fear':
        d.rounded_rectangle((229,390,541,502),39,WHITE,INK,22)
        for x in (332,431): stroke([(x-5,404),(x+4,480)],12)
        d.polygon([(663,265),(631,357),(695,357)],'#74ddff')
        oval(663,354,32,34,'#74ddff')
    elif mood=='angry':
        stroke(_curve((240,503),(384,347),(528,503)),32)
    elif mood=='smirk':
        stroke(_curve((307,428),(389,465),(485,393)),22)
    elif mood=='plead':
        oval(384,456,77,49,'#511629',INK,19)
    elif mood in ('focus','rest','sad'):
        bend=378 if mood=='sad' else 413
        stroke(_curve((287,452),(384,bend),(481,452)),20)
    else:
        raise ValueError(f'Unknown mood {mood}')
    return im
