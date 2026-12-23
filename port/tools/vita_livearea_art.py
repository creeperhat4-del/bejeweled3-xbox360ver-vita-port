#!/usr/bin/env python3
"""LiveArea art for the Vita build, composed from the game's own art (no image generator, no drawing by hand).

Sources (the player's or packager's own copy of the game):
  main.rsb   the flattened level backdrop, the "Bejeweled 3" title logo and the big blue gem of the start screen
  intro.wmv  the PopCap badge (the last frame of the boot movie, cut out with a round mask)
Text: the game's own FlareGothic Bold 42 (its compiled font, layers glow / outline / main), as the menus use it.

Outputs (sce_sys layout):
  icon0.png                          128x128  the bubble: blue gem with the gold "3"
  pic0.png                           960x544  the boot / info picture
  livearea/contents/bg0.png           840x500  LiveArea background
  livearea/contents/startup.png      280x158  the gate: the exact part of bg0.png under it, so the gate shows no
                                              picture of its own (the scene runs through it without a seam)
  livearea/contents/template.xml

Gate position (style a1): 280x158 at (280, 139) of the 840x500 background (Vita3K's live_area_widget.cpp: screen
960x544, background at (60, 44), gate at (960-620, 544-361)).
The user's exception of 2026-12-16 lets this game-derived art ship in the VPK and the public release.

usage: vita_livearea_art.py MAIN_RSB INTRO_WMV OUT_SCE_SYS --credit "Ported by NAME" [--scene NAME]
"""
import argparse, os, re, subprocess, sys, tempfile, zlib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rsb_vita_repack import be, align, read_filelist  # noqa: E402

GATE = (280, 139, 280, 158)


def rsb_textures(path, want, files=()):
    """{file name: RGBA image} for the 32-bit textures whose file name matches one of the regexes in `want`, and
    {file name: bytes} for the other files matching one of `files` (from the group's part 0)."""
    src = open(path, 'rb').read()
    hdr = src[:be(src, 0x0C)]
    ngrp, gbeg, geach = be(hdr, 0x28), be(hdr, 0x2C), be(hdr, 0x30)
    xbeg, xeach = be(hdr, 0x58), be(hdr, 0x5C)
    out = {}
    for gi in range(ngrp):
        e = gbeg + gi * geach
        w = [be(hdr, e + 128 + 4 * k) for k in range((geach - 128) // 4)]
        g = src[w[0]:w[0] + w[1]]
        p1off, p1z, p1size = be(g, 0x28), be(g, 0x2C), be(g, 0x30)
        cnt, before = w[17], w[18]
        if not cnt or not p1size:
            continue
        listing = read_filelist(g, be(g, 0x4C), be(g, 0x48))
        names = {be(g, p + 12): f.replace('\\', '_') for (p, t, f) in listing if t == 1}
        for (p, t, f) in listing:
            f = f.replace('\\', '_')
            if t == 0 and any(re.search(r, f) for r in files):
                z0 = g[be(g, 0x18):be(g, 0x18) + be(g, 0x1C)]  # part 0: offset, packed size, size
                part0 = zlib.decompressobj().decompress(z0) if be(g, 0x1C) != be(g, 0x20) else z0
                out[f] = part0[be(g, p + 4):be(g, p + 4) + be(g, p + 8)]
        hits = [li for li, f in names.items() if any(re.search(r, f) for r in want)]
        if not hits:
            continue
        z = g[p1off:p1off + p1z]
        part = zlib.decompressobj().decompress(z) if p1z != p1size else z
        pos = 0
        for li in range(cnt):
            x = xbeg + (before + li) * xeach
            tw, th, pp, pf = (be(hdr, x + 4 * k) for k in range(4))
            off = align(pos, 4096)
            pos = off + pp * th
            if li in hits:
                assert pf == 0, f'{names[li]}: format {pf} (give the original main.rsb, not the Vita repack)'
                a = np.frombuffer(part[off:off + pp * th], np.uint8).reshape(th, pp // 4, 4)[:, :tw]
                out[names[li]] = Image.fromarray(np.ascontiguousarray(a[..., [1, 2, 3, 0]]), 'RGBA')
    return out


def find(tex, pattern):
    keys = [k for k in tex if re.search(pattern, k)]
    assert len(keys) == 1, (pattern, keys)
    return tex[keys[0]]


def trim(im, box=None, pad=0):
    if box:
        im = im.crop(box)
    l, t, r, b = im.getchannel('A').point(lambda v: 255 if v > 6 else 0).getbbox()
    return im.crop((max(0, l - pad), max(0, t - pad), min(im.width, r + pad), min(im.height, b + pad)))


def resize(im, w=None, h=None):
    """Premultiplied Lanczos resize (no dark fringes around soft edges)."""
    if w is None:
        w = round(im.width * h / im.height)
    if h is None:
        h = round(im.height * w / im.width)
    a = np.asarray(im.convert('RGBA'), np.float32) / 255
    a[..., :3] *= a[..., 3:4]
    ch = [np.asarray(Image.fromarray(a[..., k], 'F').resize((w, h), Image.LANCZOS)) for k in range(4)]
    o = np.clip(np.stack(ch, -1), 0, 1)
    rgb = np.where(o[..., 3:4] > 1e-4, o[..., :3] / np.maximum(o[..., 3:4], 1e-4), 0)
    return Image.fromarray((np.concatenate([np.clip(rgb, 0, 1), o[..., 3:4]], -1) * 255 + 0.5).astype(np.uint8), 'RGBA')


def shadow(im, radius, opacity, offset=(0, 0)):
    """A soft drop shadow layer for `im`, the size of `im` plus a margin of 3*radius."""
    m = 3 * radius
    a = Image.new('L', (im.width + 2 * m, im.height + 2 * m))
    a.paste(im.getchannel('A'), (m + offset[0], m + offset[1]))
    a = a.filter(ImageFilter.GaussianBlur(radius)).point(lambda v: int(v * opacity))
    s = Image.new('RGBA', a.size, (0, 0, 0, 0))
    s.putalpha(a)
    return s, m


def place(canvas, im, x, y, shade=None):
    if shade:
        s, m = shadow(im, *shade)
        canvas.alpha_composite(s, (x - m, y - m))
    canvas.alpha_composite(im, (x, y))


def popcap_badge(wmv):
    with tempfile.TemporaryDirectory() as d:
        png = os.path.join(d, 'last.png')
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-sseof', '-0.3', '-i', wmv, '-frames:v', '1', png],
                       check=True)
        im = Image.open(png).convert('RGB')
    a = np.asarray(im).astype(int)
    ink = (765 - a.sum(2)) > 60
    ys, xs = np.nonzero(ink)
    # The badge is the round part; the TM sign sits outside it at the lower right. Its height is the circle's size.
    d = ys.max() - ys.min() + 1
    cy = (ys.min() + ys.max()) / 2
    cx = xs.min() + d / 2
    r = d / 2 - 0.5
    ss = 4
    yy, xx = np.mgrid[0:im.height * ss, 0:im.width * ss] / ss
    m = (((xx - cx) ** 2 + (yy - cy) ** 2) <= r * r).astype(np.float32)
    mask = Image.fromarray((m * 255).astype(np.uint8)).resize(im.size, Image.BOX)
    out = im.convert('RGBA')
    out.putalpha(mask)
    return out.crop((int(cx - r - 2), int(cy - r - 2), int(cx + r + 3), int(cy + r + 3)))


def cfw2_layers(data, chars_expected=None):
    """PopCap's compiled font (.TXT.CFW2): the layers in file order as dicts {name, chars, kerning}. A layer is a
    kerning list (u32 count; u16 char, s16 offset each) followed by its glyphs (u32 count; 38 bytes each: u16 char,
    rect x y w h, offset x y (i32 each), u16 kerning first, u16 kerning count, i32 advance, i32 order), then its
    colour, draw mode and atlas path. Layers are found by their glyph table: a count of 1..2000 right after a
    kerning list whose entries are all printable characters."""
    import struct
    layers = []
    o = 0
    while o + 8 < len(data):
        nk = struct.unpack_from('<I', data, o)[0]
        c = o + 4 + nk * 4
        if 0 < nk < 5000 and c + 4 <= len(data):
            n = struct.unpack_from('<I', data, c)[0]
            end = c + 4 + n * 38
            if 0 < n < 2000 and end + 52 <= len(data) and all(
                    32 <= struct.unpack_from('<H', data, o + 4 + 4 * k)[0] < 0x3000 for k in range(min(nk, 8))) \
                    and all(32 <= struct.unpack_from('<H', data, c + 4 + 38 * k)[0] < 0x3000 for k in range(min(n, 8))):
                kern = [struct.unpack_from('<Hh', data, o + 4 + 4 * k) for k in range(nk)]
                chars = {}
                for k in range(n):
                    r = struct.unpack_from('<H6i2H2i', data, c + 4 + 38 * k)
                    chars[chr(r[0])] = dict(rect=r[1:5], off=r[5:7], kf=r[7], kn=r[8], adv=r[9])
                plen = struct.unpack_from('<I', data, end + 32)[0]
                path = data[end + 36:end + 36 + plen].decode('latin1')
                layers.append(dict(chars=chars, kern=kern, path=path))
                o = end
                continue
        o += 1
    return layers


def font_text(text, layers, atlases, colours):
    """Draw `text` the way the game draws a layered font: every layer at the same pen positions (glyph offset +
    the font's kerning), each atlas (white) tinted by its colour; colours entries are RGBA or a (top, bottom) pair
    for a vertical gradient."""
    main = layers[-1]
    xs, x = [], 0
    for i, ch in enumerate(text):
        g = main['chars'].get(ch) or main['chars'][' ']
        xs.append(x)
        k = 0
        if i + 1 < len(text):
            for (kc, kv) in main['kern'][g['kf']:g['kf'] + g['kn']]:
                if chr(kc) == text[i + 1]:
                    k = kv
        x += g['adv'] + k
    pad = 40
    lh = max(gl['rect'][3] + gl['off'][1] for L in layers for gl in L['chars'].values())
    canvas = Image.new('RGBA', (x + 2 * pad, lh + 2 * pad))
    for L, atlas, col in zip(layers, atlases, colours):
        for ch, px in zip(text, xs):
            g = L['chars'].get(ch)
            if not g or g['rect'][2] <= 0 or g['rect'][3] <= 0:
                continue
            rx, ry, rw, rh = g['rect']
            glyph = atlas.crop((rx, ry, rx + rw, ry + rh))
            a = np.asarray(glyph, np.float32) / 255
            if isinstance(col[0], tuple):
                top, bot = (np.array(c, np.float32) / 255 for c in col)
                ys = np.arange(rh, dtype=np.float32)[:, None, None]
                gy = np.clip((ys + g['off'][1]) / max(lh, 1), 0, 1)
                tint = top * (1 - gy) + bot * gy
            else:
                tint = np.array(col, np.float32) / 255
            t = np.empty_like(a)
            t[..., :3] = a[..., :3] * tint[..., :3]
            t[..., 3] = a[..., 3] * tint[..., 3]
            canvas.alpha_composite(Image.fromarray((t * 255 + 0.5).astype(np.uint8), 'RGBA'),
                                   (pad + px + g['off'][0], pad + g['off'][1]))
    return trim(canvas, None, 1)


def scene_fill(scene, w, h, focus_y=0.5):
    s = max(w / scene.width, h / scene.height)
    im = resize(scene, round(scene.width * s), round(scene.height * s)).convert('RGB')
    x = (im.width - w) // 2
    y = int((im.height - h) * focus_y)
    return im.crop((x, y, x + w, y + h)).convert('RGBA')


def bottom_shade(w, h, start, strength):
    g = np.zeros((h, w), np.float32)
    ys = np.arange(h, dtype=np.float32)
    t = np.clip((ys - start) / (h - start), 0, 1)
    g[:] = (t * t * (3 - 2 * t) * strength)[:, None]
    s = Image.new('RGBA', (w, h), (8, 6, 24, 0))
    s.putalpha(Image.fromarray((g * 255).astype(np.uint8)))
    return s


def compose(scene, logo, gem, badge, credit_im, w, h, gate):
    """One layout for both the 840x500 background and the 960x544 picture (scaled by height)."""
    k = h / 500
    c = scene_fill(scene, w, h, 0.45)
    c.alpha_composite(bottom_shade(w, h, int(h * 0.62), 0.62))
    gx, gy, gw, gh = gate
    # The gem stands in the gate, its glow reaching past it; the title BELOW it: the system draws its buttons over
    # the top of the LiveArea (they hid a title placed there), and style a1's gate is already the lowest centred one.
    g = resize(gem, h=round(gh * 1.06))
    place(c, g, gx + (gw - g.width) // 2, gy + (gh - g.height) // 2 + round(4 * k), (round(10 * k), 0.45, (0, round(6 * k))))
    lg = resize(logo, h=round((h - (gy + gh) - 14 * k) * 0.97))
    if lg.width > round(400 * k):
        lg = resize(logo, w=round(400 * k))
    place(c, lg, (w - lg.width) // 2, gy + gh + round(4 * k), (round(6 * k), 0.55, (0, round(4 * k))))
    m = round(16 * k)
    b = resize(badge, h=round(78 * k))
    place(c, b, m, h - m - b.height, (round(5 * k), 0.6, (0, round(3 * k))))
    t = resize(credit_im, h=round(30 * k))
    place(c, t, w - m - t.width, h - m - t.height - round(10 * k), (round(3 * k), 0.5, (0, round(2 * k))))
    return c


def save8(im, path):
    """LiveArea images as 8-bit indexed PNGs (what the Vita's shell takes; 24-bit ones can fail to show)."""
    from PIL import features
    method = Image.Quantize.LIBIMAGEQUANT if features.check('libimagequant') else Image.Quantize.MEDIANCUT
    q = im.convert('RGB').quantize(256, method=method, dither=Image.Dither.FLOYDSTEINBERG)
    q.save(path, optimize=True)
    return q


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('rsb')
    ap.add_argument('wmv')
    ap.add_argument('out')
    ap.add_argument('--credit', required=True)
    ap.add_argument('--scene', default='ROCK_CITY_LAKE')
    args = ap.parse_args()

    tex = rsb_textures(args.rsb, [rf'BACKGROUNDS_{args.scene}_FLATTENEDPAM\.PTX$', r'ATLASES_INIT_720_00\.PTX$',
                                  r'ATLASES_INIT_720_ENUS_00\.PTX$', r'EN-US_FONTS_720_FLAREGOTHICBOLD42_LAYER[012]\.PTX$'],
                       [r'EN-US_FONTS_720_FLAREGOTHICBOLD42\.TXT\.CFW2$'])
    fl = cfw2_layers(find(tex, r'FLAREGOTHICBOLD42\.TXT\.CFW2$'))
    base = {}
    for L in fl:  # the plain layers (the __MOD ones repeat them for the game's highlight state)
        base.setdefault(L['path'][-1], L)
    layers = [base[k] for k in '012']
    atlases = [find(tex, rf'EN-US_FONTS_720_FLAREGOTHICBOLD42_LAYER{k}\.PTX$') for k in '012']
    credit = font_text(args.credit, layers, atlases,
                       [(10, 4, 30, 200), (58, 16, 74, 255), ((255, 255, 250, 255), (255, 206, 92, 255))])
    scene = find(tex, rf'{args.scene}_FLATTENEDPAM')
    init = find(tex, r'INIT_720_00\.PTX$')
    title = find(tex, r'INIT_720_ENUS_00\.PTX$')
    gem = trim(init, (0, 0, init.width, int(init.height * 0.62)), 2)
    logo = trim(title, None, 2)
    # The gold "3" alone (for the bubble): the title's lower middle, below the word.
    three = trim(title, (int(title.width * 0.30), int(title.height * 0.42), int(title.width * 0.46), title.height), 2)
    badge = popcap_badge(args.wmv)

    live = os.path.join(args.out, 'livearea', 'contents')
    os.makedirs(live, exist_ok=True)
    bg = compose(scene, logo, gem, badge, credit, 840, 500, GATE)
    q = save8(bg, os.path.join(live, 'bg0.png'))
    x, y, w, h = GATE
    q.crop((x, y, x + w, y + h)).save(os.path.join(live, 'startup.png'), optimize=True)  # the same pixels: no seam
    # pic0: the same picture at the screen's size; the gate area scaled the same way (no gate is drawn there).
    k = 544 / 500
    pg = (round((960 - 280 * k) / 2), round(139 * k), round(280 * k), round(158 * k))
    save8(compose(scene, logo, gem, badge, credit, 960, 544, pg), os.path.join(args.out, 'pic0.png'))

    # icon0: a disc of the scene's sky, the gem, the "3" over it.
    ic = scene_fill(scene, 256, 256, 0.15)
    g = resize(gem, h=210)
    place(ic, g, (256 - g.width) // 2, 10, (6, 0.4, (0, 4)))
    t3 = resize(three, h=150)
    place(ic, t3, (256 - t3.width) // 2, 256 - t3.height - 6, (6, 0.7, (0, 4)))
    save8(resize(ic, 128, 128), os.path.join(args.out, 'icon0.png'))

    with open(os.path.join(live, 'template.xml'), 'w') as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n\n'
                '<livearea style="a1" format-ver="01.00" content-rev="1">\n'
                '\t<livearea-background>\n\t\t<image>bg0.png</image>\n\t</livearea-background>\n\n'
                '\t<gate>\n\t\t<startup-image>startup.png</startup-image>\n\t</gate>\n'
                '</livearea>\n')
    print('wrote', args.out)


if __name__ == '__main__':
    main()
