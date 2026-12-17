import base64
import io
import os
import re

from PIL import Image, ImageDraw, ImageFont

from validators import NAME_TOKEN, display_name

W, H = 320, 80
PAD_X, PAD_Y, LINE_H = 8, 4, 16

CODE = re.compile(
    r'\\[nN]\[\\[vV]\[\d+\]\]|\\[nN]\[\d+\]|\[\\[vV]\[\d+\]\]|'
    r'\\[A-Za-z]+\[\d+\]|\\[\\|.!<>^]|\\[A-Za-z]|\$[A-Za-z]'
)


def preview_text(s):
    s = NAME_TOKEN.sub(lambda m: display_name(m) or '[名字]', s)
    s = re.sub(r'\[\\[vV]\[\d+\]\]', '[值]', s)
    s = re.sub(r'\\[vV]\[\d+\]', '[值]', s)
    s = CODE.sub('', s)
    s = s.replace('\\n', ' ')
    return s


_FONT_CACHE = None
_GLYPH_CACHE = {}


def _load_fonts():
    global _FONT_CACHE
    if _FONT_CACHE is not None:
        return _FONT_CACHE
    loaded = []
    for path in (
        r'C:\Windows\Fonts\simsun.ttc',
        r'C:\Windows\Fonts\msgothic.ttc',
        r'C:\Windows\Fonts\msyh.ttc',
    ):
        if os.path.exists(path):
            try:
                loaded.append(ImageFont.truetype(path, 12))
            except Exception:
                pass
    if not loaded:
        loaded.append(ImageFont.load_default())
    _FONT_CACHE = loaded
    return _FONT_CACHE


def font():
    return _load_fonts()[0]


def _pick_font(ch, fonts):
    if ch.isspace() or len(fonts) == 1:
        return fonts[0]
    cached = _GLYPH_CACHE.get(ch)
    if cached is not None:
        return cached
    chosen = fonts[0]
    for f in fonts:
        try:
            if f.getmask(ch).getbbox() is not None:
                chosen = f
                break
        except Exception:
            pass
    _GLYPH_CACHE[ch] = chosen
    return chosen


def _draw_line(d, x, y, line, fonts, fill):
    if len(fonts) == 1:
        d.text((x, y), line, font=fonts[0], fill=fill)
        return
    cur_x = x
    run = []
    run_font = None
    for ch in line:
        f = _pick_font(ch, fonts)
        if run_font is None or f is run_font:
            run.append(ch)
            run_font = f
        else:
            seg = ''.join(run)
            d.text((cur_x, y), seg, font=run_font, fill=fill)
            cur_x += d.textlength(seg, font=run_font)
            run = [ch]
            run_font = f
    if run:
        seg = ''.join(run)
        d.text((cur_x, y), seg, font=run_font, fill=fill)


def render(tr, face=''):
    text = preview_text(tr)
    lines = text.split('\n')
    if not lines:
        lines = ['']
    pages = [lines[i:i + 4] for i in range(0, len(lines), 4)]
    fonts = _load_fonts()
    f = fonts[0]
    pad_x = 64 if face else PAD_X
    out = []
    for page in pages:
        im = Image.new('RGB', (W, H), (8, 8, 64))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, W - 1, H - 1), outline=(180, 180, 200))
        d.rectangle((2, 2, W - 3, H - 3), outline=(60, 60, 120))
        if face:
            d.rectangle((8, 16, 55, 63), fill=(24, 32, 96), outline=(150, 170, 220))
            d.text((19, 34), '头像', font=f, fill=(180, 200, 240))
        for i, line in enumerate(page[:4]):
            _draw_line(d, pad_x, PAD_Y + i * LINE_H, line, fonts, (255, 255, 255))
        buf = io.BytesIO()
        im.save(buf, format='PNG')
        out.append('data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode('ascii'))
    return out
