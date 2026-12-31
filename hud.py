"""bszzz Broadcast V4 companion HUD. No timing changes to the V2 signals."""
from PIL import Image, ImageColor, ImageDraw, ImageFont
from pathlib import Path
from functools import lru_cache
import numpy as np
assets = Path(__file__).parent / 'assets'
glyphs = {str(i): Image.open(assets / f'{i}.png').convert('L') for i in range(10)}
S = 3

def xy(*a):
    return tuple((round(x * S) for x in a))

@lru_cache(None)
def font(n):
    return ImageFont.truetype(str(assets / 'Montserrat_700Bold.ttf'), round(n * S))

def label(d, x, y, s, n, c='#f1f1f7', anc='mm'):
    d.text(xy(x, y), s, fill=c, font=font(n), anchor=anc)

def line(d, a, b, c, w=1):
    d.line(xy(*a, *b), fill=c, width=round(w * S))

def circ(d, x, y, r, color=None, stroke=None, w=1):
    d.ellipse(xy(x - r, y - r, x + r, y + r), fill=color, outline=stroke, width=round(w * S))

@lru_cache(None)
def digit(c, h):
    a = glyphs[c]
    return a.resize((round(S * h * a.width / a.height), round(h * S)), Image.Resampling.LANCZOS)

def number(im, x, y, s, h, c):
    widths = [h * (0.36 if a == '.' else 0.93) for a in s]
    x -= sum(widths) / 2
    for a, advance in zip(s, widths):
        if a == '.':
            circ(ImageDraw.Draw(im), x + advance / 2, y + h - h * 0.125, h * 0.125, c)
        else:
            mask = digit(a, h)
            origin = round((x + advance / 2) * S - mask.width / 2)
            im.paste(c, (origin, round(y * S), origin + mask.width, round(y * S) + mask.height), mask)
        x += advance
ice_blue = '#70D6FF'
white = '#fcfafa'
yellow = '#EAFF26'
dark = '#14141d'
body = '#181822'
blue = '#5789cd'
cx, cy, unit = (62, 64, 28)

# Only the G digits change color. Use the unrounded, already filtered
# reading for a continuous response without extra latency or threshold jumps.
G_STOPS = (
    (0.0, '#C1CFDC'),
    (0.5, '#A4D3F2'),
    (0.8, ice_blue),
    (1.0, '#44C0FF'),
    (1.3, '#239FFF'),
    (1.5, '#1594FF'),
)
_G_RGB = tuple((g, ImageColor.getrgb(color)) for g, color in G_STOPS)


def g_color(value):
    g0, c0 = _G_RGB[0]
    if value <= g0:
        return c0
    for g1, c1 in _G_RGB[1:]:
        if value <= g1:
            u = (value - g0) / (g1 - g0)
            return tuple(round(a + u * (b - a)) for a, b in zip(c0, c1))
        g0, c0 = g1, c1
    return c0


@lru_cache(maxsize=8)
def panel(driver):
    im = Image.new('RGB', xy(372, 128), body)
    d = ImageDraw.Draw(im)
    d.rectangle(xy(124, 0, 372, 38), fill=dark)
    line(d, (139, 39), (357, 39), blue, 1)
    # A paired dashboard leaves the driver's identity to the timer.
    if driver:
        with Image.open(assets / 'bszzz-bz.png') as src:
            mark = src.convert('RGBA').resize(xy(24, 16), Image.Resampling.LANCZOS)
        im.paste(mark, xy(139, 11), mark)
        if font(20).getlength(driver) > 185 * S:
            raise ValueError('车手名太长，请缩短昵称。')
        label(d, 171, 18, driver, 20, white, 'lm')
        label(d, 187, 93, 'KM/H', 10, '#d9d9e1')
        label(d, 309, 93, 'G AVG', 10, '#d9d9e1')
    else:
        label(d, 187, 19, 'KM/H', 14, '#e0e0eb')
        label(d, 309, 19, 'G AVG', 14, '#e0e0eb')
    line(d, (124, 15), (124, 113), '#383846', 0.7)
    line(d, (247, 52), (247, 81), '#3e3e4e', 0.8)
    for r, col in [(0.5, '#393947'), (1, '#505063'), (1.5, '#8e8e9f')]:
        circ(d, cx, cy, unit * r, None, col, 0.86 if r == 1.5 else 0.75)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        line(d, (cx + dx * 3, cy + dy * 3), (cx + dx * 42, cy + dy * 42), '#505063', 0.72)
    circ(d, cx, cy, 1.05, '#a0a0b2')
    label(d, cx, 11.5, 'BRAKE', 8.6, '#b6b6c6')
    label(d, cx, 115.5, 'ACCEL', 8.6, '#b6b6c6')
    return im
side = 11 * S
gx, gy = np.mgrid[-side:side + 1, -side:side + 1] / S
halo = Image.new('RGBA', (2 * side + 1, 2 * side + 1), yellow)
halo.putalpha(Image.fromarray(np.rint(64 * np.exp(-(gx ** 2 + gy ** 2) / 46)).astype('uint8')))
trail = []
for i in range(1, 91):
    u = i / 90
    trail.append((round(211 * u ** 1.3), round(S * (0.62 + 1.94 * u))))

def panel_mask(size=(698, 240)):
    mask = Image.new('L', (372 * 6, 128 * 6))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), radius=12 * 6, fill=255)
    return mask.resize(size, Image.Resampling.LANCZOS)

def draw(t, signals, driver=None):
    im = panel(driver).copy()
    d = ImageDraw.Draw(im)
    ts = t + np.arange(-90, 1) / 60
    xs = cx - unit * signals.sample('lateral', ts)
    ys = cy + unit * signals.sample('longitudinal', ts)
    # Keep the dot on the dial even when the measured load exceeds the scale.
    scale = np.maximum(1.0, np.hypot(xs - cx, ys - cy) / (1.5 * unit))
    xs = cx + (xs - cx) / scale
    ys = cy + (ys - cy) / scale
    layer = Image.new('L', xy(124, 128))
    ld = ImageDraw.Draw(layer)
    last = xy(xs[0], ys[0])
    for i, (alpha, width) in enumerate(trail, 1):
        pt = xy(xs[i], ys[i])
        ld.line((last, pt), alpha, width)
        if width >= 4:
            x, y = pt
            r = (width - 1) / 2
            ld.ellipse((x - r, y - r, x + r, y + r), fill=alpha)
        last = pt
    im.paste(yellow, (0, 0, *layer.size), layer)
    px, py = last
    im.paste(halo, (px - side, py - side), halo)
    circ(d, xs[-1], ys[-1], 6.1, body)
    circ(d, xs[-1], ys[-1], 5.05, yellow)
    number(im, 187, 51, f"{signals.sample('kmh', t):.0f}", 31, white)
    avg = signals.sample('average', t)
    number(im, 309, 51, f"{avg:.2f}", 31, g_color(avg))
    xx = np.linspace(139, 357, 221)
    yy = 119 - (9 if driver else 15) * np.clip(signals.sample('average', t + np.linspace(-5, 0, 221)), 0, 1.75)
    d.line([xy(a, b) for a, b in zip(xx, yy)], fill=ice_blue, width=round(S * 1.55), joint='curve')
    circ(d, 357, yy[-1], 2.5, white)
    return im
