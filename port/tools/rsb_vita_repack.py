#!/usr/bin/env python3
"""Repacks the user's own main.rsb for the Vita: textures as DXT5 instead of 32-bit ARGB (1/4 of the memory).

Run on the user's machine on their own copy of the game; the output is derived game data and never goes into a repo
or the VPK (port rules). Usage:
    python3 rsb_vita_repack.py <main.rsb> <out main.rsb> [--only GROUP_REGEX] [--keep GROUP_REGEX] [--jobs N]

Why this works without touching the game (port/OPTIMIZATIONS.md, O2b):
- The bundle is a big-endian PopCap RSB v3. Its texture table (ptx: width, height, pitch, format) feeds the game's
  loader, which maps format 0 -> D3DFMT_LIN_A8R8G8B8 (0x18280086), 1 -> LIN_A4R4G4B4, 2 -> LIN_R5G6B5 and
  256 -> LIN_DXT4_5 (0x1A200054, endian 8in16) (sub_8254C718), and sizes a texture as pitch * height, or for 256 as
  align4(height) * pitch / 4 (sub_8254C2A0). All 699 textures ship as format 0 (596 MB unpacked).
- Width and height stay the same, so the manifest, atlas rectangles and layout are untouched; only each texture's
  bytes, its group's file-list offset/size, the ptx pitch/format, the group and pool sizes and the file layout change.
- DXT5 pitch: one row of 4x4 blocks padded to 32 blocks (512 bytes), the Xenos linear pitch unit (32 texels; for
  DXT 32 blocks). Textures go in texture-index order: the game places them by index, not by file-list order.

The encoder is numpy only: per block, the principal axis of the alpha-weighted colours gives the endpoints, then two
least-squares refinements; alpha tries both DXT5 modes (8 levels, or 6 levels plus explicit 0 and 255).
"""
import argparse
import concurrent.futures as cf
import os
import re
import struct
import sys
import zlib

import numpy as np

ALIGN = 0x1000


def be(b, o):
    return struct.unpack_from('>I', b, o)[0]


def put(b, o, v):
    struct.pack_into('>I', b, o, v)


def align(v, a):
    return (v + a - 1) // a * a


# ---------------------------------------------------------------- DXT5 encoder

def _alpha_blocks(a):
    """a: (N,16) float alpha 0..255 -> (N,8) uint8 DXT5 alpha block."""
    n = a.shape[0]
    amin, amax = a.min(1), a.max(1)
    best_err = np.full(n, np.inf)
    best = np.zeros((n, 8), np.uint8)
    # mode 8: a0 > a1, palette a0, a1, 6 interpolants
    a0 = np.round(amax).astype(np.int32)
    a1 = np.round(amin).astype(np.int32)
    eq = a0 == a1
    a0 = np.where(eq & (a0 < 255), a0 + 1, a0)
    a1 = np.where(eq & (a0 == 255) & (a1 == 255), 254, a1)
    pal = np.stack([a0, a1] + [((7 - i) * a0 + i * a1) / 7.0 for i in range(1, 7)], 1).astype(np.float64)
    for mode in (8, 6):
        if mode == 6:
            # a0 <= a1: 4 interpolants plus 0 and 255; endpoints from the values that are not 0 or 255
            mid = np.where((a > 0) & (a < 255), a, np.nan)
            lo = np.nanmin(np.where(np.isnan(mid).all(1, keepdims=True), 0, mid), 1)
            hi = np.nanmax(np.where(np.isnan(mid).all(1, keepdims=True), 0, mid), 1)
            b0 = np.round(lo).astype(np.int32)
            b1 = np.round(hi).astype(np.int32)
            pal6 = np.stack([b0, b1] + [((5 - i) * b0 + i * b1) / 5.0 for i in range(1, 5)] +
                            [np.zeros(n), np.full(n, 255.0)], 1).astype(np.float64)
            p, e0, e1 = pal6, b0, b1
        else:
            p, e0, e1 = pal, a0, a1
        d = np.abs(a[:, :, None] - p[:, None, :])
        idx = d.argmin(2)
        err = (d.min(2) ** 2).sum(1)
        better = err < best_err
        if better.any():
            bits = np.zeros(n, np.uint64)
            for i in range(16):
                bits |= idx[:, i].astype(np.uint64) << np.uint64(3 * i)
            blk = np.zeros((n, 8), np.uint8)
            blk[:, 0] = e0
            blk[:, 1] = e1
            for k in range(6):
                blk[:, 2 + k] = ((bits >> np.uint64(8 * k)) & np.uint64(0xFF)).astype(np.uint8)
            best[better] = blk[better]
            best_err = np.where(better, err, best_err)
    return best


def _to565(c):
    r = np.clip(np.round(c[..., 0] * 31 / 255), 0, 31).astype(np.int32)
    g = np.clip(np.round(c[..., 1] * 63 / 255), 0, 63).astype(np.int32)
    b = np.clip(np.round(c[..., 2] * 31 / 255), 0, 31).astype(np.int32)
    return (r << 11) | (g << 5) | b


def _from565(v):
    r = (v >> 11) & 31
    g = (v >> 5) & 63
    b = v & 31
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1).astype(np.float64)


def _palette(c0, c1):
    p0, p1 = _from565(c0), _from565(c1)
    return np.stack([p0, p1, (2 * p0 + p1) / 3, (p0 + 2 * p1) / 3], 1)  # (N,4,3)


def _fit(rgb, w, c0, c1):
    pal = _palette(c0, c1)
    d = (((rgb[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1))  # (N,16,4)
    idx = d.argmin(2)
    err = (d.min(2) * w).sum(1)
    return idx, err


def _color_blocks(rgb, alpha):
    """rgb: (N,16,3) float, alpha (N,16) -> (N,8) uint8 DXT colour block (4-colour mode)."""
    n = rgb.shape[0]
    w = alpha / 255.0 * 0.95 + 0.05  # transparent texels still count a little (filtering bleeds them)
    ws = w.sum(1, keepdims=True)
    mean = (rgb * w[:, :, None]).sum(1) / ws
    x = rgb - mean[:, None, :]
    cov = np.einsum('nki,nkj,nk->nij', x, x, w)
    axis = np.ones((n, 3)) / np.sqrt(3)
    for _ in range(8):
        axis = np.einsum('nij,nj->ni', cov, axis)
        nrm = np.linalg.norm(axis, axis=1, keepdims=True)
        axis = np.where(nrm > 1e-9, axis / np.maximum(nrm, 1e-12), np.ones((n, 3)) / np.sqrt(3))
    t = np.einsum('nki,ni->nk', x, axis)
    e0 = mean + axis * t.max(1, keepdims=True)
    e1 = mean + axis * t.min(1, keepdims=True)
    c0, c1 = _to565(e0), _to565(e1)
    idx, err = _fit(rgb, w, c0, c1)
    # least-squares refinement of the endpoints for the chosen indices
    wt = np.array([[1, 0], [0, 1], [2 / 3, 1 / 3], [1 / 3, 2 / 3]])
    for _ in range(2):
        f = wt[idx]  # (N,16,2)
        fw = f * w[:, :, None]
        ata = np.einsum('nki,nkj->nij', fw, f)
        atb = np.einsum('nki,nkc->nic', fw, rgb)
        det = ata[:, 0, 0] * ata[:, 1, 1] - ata[:, 0, 1] * ata[:, 1, 0]
        ok = np.abs(det) > 1e-9
        inv = np.zeros_like(ata)
        inv[:, 0, 0] = ata[:, 1, 1]
        inv[:, 1, 1] = ata[:, 0, 0]
        inv[:, 0, 1] = -ata[:, 0, 1]
        inv[:, 1, 0] = -ata[:, 1, 0]
        inv /= np.where(ok, det, 1)[:, None, None]
        ends = np.einsum('nij,njc->nic', inv, atb)
        n0, n1 = _to565(ends[:, 0]), _to565(ends[:, 1])
        idx2, err2 = _fit(rgb, w, n0, n1)
        better = ok & (err2 < err)
        c0 = np.where(better, n0, c0)
        c1 = np.where(better, n1, c1)
        idx = np.where(better[:, None], idx2, idx)
        err = np.where(better, err2, err)
    # 4-colour mode needs c0 > c1: swap (indices 0<->1, 2<->3); equal endpoints -> all index 0
    swap = c0 < c1
    c0, c1 = np.where(swap, c1, c0), np.where(swap, c0, c1)
    idx = np.where(swap[:, None], idx ^ 1, idx)
    idx = np.where((c0 == c1)[:, None], 0, idx)
    bits = np.zeros(n, np.uint64)
    for i in range(16):
        bits |= idx[:, i].astype(np.uint64) << np.uint64(2 * i)
    blk = np.zeros((n, 8), np.uint8)
    blk[:, 0] = c0 & 0xFF
    blk[:, 1] = c0 >> 8
    blk[:, 2] = c1 & 0xFF
    blk[:, 3] = c1 >> 8
    for k in range(4):
        blk[:, 4 + k] = ((bits >> np.uint64(8 * k)) & np.uint64(0xFF)).astype(np.uint8)
    return blk


def encode_dxt5_xenos(argb_be, w, h, pitch):
    """32-bit big-endian ARGB rows (pitch bytes) -> (bytes, new pitch): Xenos LIN_DXT4_5, 8in16."""
    src = np.frombuffer(argb_be, np.uint8)[:pitch * h].reshape(h, pitch)[:, :w * 4].reshape(h, w, 4)
    bw, bh = (w + 3) // 4, (h + 3) // 4
    img = np.zeros((bh * 4, bw * 4, 4), np.uint8)
    img[:h, :w] = src
    img[h:, :w] = src[h - 1:h]  # edge replicate into the padding (keeps edge blocks clean)
    img[:, w:] = img[:, w - 1:w]
    blocks = img.reshape(bh, 4, bw, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4).astype(np.float64)
    a = blocks[:, :, 0]
    rgb = blocks[:, :, 1:4]
    out = np.empty((blocks.shape[0], 16), np.uint8)
    step = 65536
    for s in range(0, blocks.shape[0], step):
        out[s:s + step, :8] = _alpha_blocks(a[s:s + step])
        out[s:s + step, 8:] = _color_blocks(rgb[s:s + step], a[s:s + step])
    out = out.reshape(bh, bw * 16)
    new_pitch = align(bw, 32) * 16  # rows of 32 blocks: Xenos linear pitch unit (32 texels; for DXT 32 blocks)
    rows = np.zeros((bh, new_pitch), np.uint8)
    rows[:, :bw * 16] = out
    raw = rows.reshape(-1, 2)[:, ::-1].tobytes()  # 8in16
    return raw, new_pitch


def decode_dxt5_xenos(data, w, h, pitch):
    """For the self-check: Xenos DXT5 (8in16) -> (h,w,4) ARGB uint8."""
    bw, bh = (w + 3) // 4, (h + 3) // 4
    b = np.frombuffer(data, np.uint8)[:bh * pitch].reshape(-1, 2)[:, ::-1].reshape(bh, pitch)[:, :bw * 16]
    b = b.reshape(-1, 16)
    a0 = b[:, 0].astype(np.float64)
    a1 = b[:, 1].astype(np.float64)
    abits = np.zeros(len(b), np.uint64)
    for k in range(6):
        abits |= b[:, 2 + k].astype(np.uint64) << np.uint64(8 * k)
    ai = np.stack([((abits >> np.uint64(3 * i)) & np.uint64(7)).astype(np.int64) for i in range(16)], 1)
    m8 = a0 > a1
    pal8 = np.stack([a0, a1] + [((7 - i) * a0 + i * a1) / 7 for i in range(1, 7)], 1)
    pal6 = np.stack([a0, a1] + [((5 - i) * a0 + i * a1) / 5 for i in range(1, 5)] +
                    [np.zeros(len(b)), np.full(len(b), 255.0)], 1)
    apal = np.where(m8[:, None], pal8, pal6)
    alpha = np.floor(np.take_along_axis(apal, ai, 1) + 0.5)
    c0 = b[:, 8].astype(np.int64) | (b[:, 9].astype(np.int64) << 8)
    c1 = b[:, 10].astype(np.int64) | (b[:, 11].astype(np.int64) << 8)
    cbits = np.zeros(len(b), np.uint64)
    for k in range(4):
        cbits |= b[:, 12 + k].astype(np.uint64) << np.uint64(8 * k)
    ci = np.stack([((cbits >> np.uint64(2 * i)) & np.uint64(3)).astype(np.int64) for i in range(16)], 1)
    pal = _palette(c0, c1)
    rgb = np.floor(np.take_along_axis(pal, ci[:, :, None].repeat(3, 2), 1) + 0.5)
    px = np.concatenate([alpha[:, :, None], rgb], 2).reshape(bh, bw, 4, 4, 4).transpose(0, 2, 1, 3, 4)
    return px.reshape(bh * 4, bw * 4, 4)[:h, :w].astype(np.uint8)


# ---------------------------------------------------------------- bundle

def read_filelist(hdr, off, size):
    """The RSG file list: entries in order as (word offset of the entry's data, type, name). Names are a trie: each
    word is char | (offset of a sibling branch, in words from the list start) << 8; a branch resumes with the prefix
    the name had where it was recorded."""
    out = []
    pending = {}
    p, end = off, off + size
    name = ''
    while p < end:
        name = pending.pop((p - off) // 4, name if not out else '')
        while True:
            w = be(hdr, p)
            ch, br = w & 0xFF, w >> 8
            if br:
                pending[br] = name
            p += 4
            if not ch:
                break
            name += chr(ch)
        typ = be(hdr, p)
        out.append((p, typ, name))
        p += 4 * (8 if typ == 1 else 3)
        name = ''
    return out


def block_error(ref, dec):
    """Worst-block error (0..255): per texel the larger of the alpha error and the premultiplied colour error, the
    max over each 4x4 block, then the 99.5th percentile over the blocks that are not fully transparent. Text and thin
    UI art fail on single blocks (the user saw a smeared "SELECT"), which a whole-texture PSNR averages away."""
    h, w = ref.shape[:2]
    bh, bw = (h + 3) // 4, (w + 3) // 4
    pad = lambda a: np.pad(a, ((0, bh * 4 - h), (0, bw * 4 - w), (0, 0)), mode='edge')
    r, d = pad(ref), pad(dec)
    ra, da = r[..., :1] / 255.0, d[..., :1] / 255.0
    e = np.maximum(np.abs(r[..., 0] - d[..., 0]), np.abs(r[..., 1:] * ra - d[..., 1:] * da).max(-1))
    e = e.reshape(bh, 4, bw, 4).max((1, 3))
    vis = r[..., 0].reshape(bh, 4, bw, 4).max((1, 3)) > 0
    return float(np.percentile(e[vis], 99.5)) if vis.any() else 0.0


def encode_4444_xenos(argb_be, w, h, pitch):
    """32-bit big-endian ARGB -> Xenos LIN_A4R4G4B4 (format 1), each 16-bit texel big-endian (8in16 swaps it)."""
    src = np.frombuffer(argb_be, np.uint8)[:pitch * h].reshape(h, pitch)[:, :w * 4].reshape(h, w, 4).astype(np.int32)
    q = (src * 15 + 127) // 255
    v = (q[..., 0] << 12) | (q[..., 1] << 8) | (q[..., 2] << 4) | q[..., 3]
    new_pitch = align(w * 2, 256)
    rows = np.zeros((h, new_pitch // 2), '>u2')
    rows[:, :w] = v
    dec = np.stack([(q[..., k] * 17) for k in range(4)], -1)
    return rows.tobytes(), new_pitch, dec


def at_view_scale(px, view):
    """The texture as the player sees it: the Vita shows the game's 1280x720 at 960x544, so both images are compared
    after a 0.75 Lanczos shrink (alpha-premultiplied); artefacts that vanish at that size do not count (the user's
    rule, 2026-12-15: judge at the Vita's resolution)."""
    if view >= 1.0:
        return px
    from PIL import Image
    h, w = px.shape[:2]
    nw, nh = max(1, round(w * view)), max(1, round(h * view))
    a = px[..., :1] / 255.0
    pm = np.concatenate([px[..., :1], px[..., 1:] * a], -1).astype(np.float32)
    out = np.stack([np.asarray(Image.fromarray(pm[..., k], 'F').resize((nw, nh), Image.LANCZOS)) for k in range(4)], -1)
    oa = np.clip(out[..., :1], 1e-3, 255) / 255.0
    rgb = np.where(out[..., :1] > 0.5, out[..., 1:] / oa, 0)
    return np.clip(np.concatenate([out[..., :1], rgb], -1), 0, 255).astype(np.float64)


def convert_texture(job):
    """DXT5 when its worst-block error stays under the limit, otherwise the original 32-bit."""
    gi, ti, raw, w, h, pitch, limit, force, view = job
    ref = np.frombuffer(raw, np.uint8)[:pitch * h].reshape(h, pitch)[:, :w * 4].reshape(h, w, 4).astype(np.float64)
    data, npitch = encode_dxt5_xenos(raw, w, h, pitch)
    assert len(data) == align(h, 4) * npitch // 4
    dec = decode_dxt5_xenos(data, w, h, npitch).astype(np.float64)
    err = block_error(*(at_view_scale(x, view) for x in (ref, dec)))
    if force == 'dxt5' or (force is None and err <= limit):
        return gi, ti, data, npitch, 256, err
    if force == '4444':
        data4, p4, dec4 = encode_4444_xenos(raw, w, h, pitch)
        return gi, ti, data4, p4, 1, block_error(ref, dec4.astype(np.float64))
    # No 16-bit fallback: 4444 banded the game's gradients (the user's verdict, 2026-12-15). What DXT5 cannot hold
    # stays 32-bit.
    return gi, ti, bytes(raw), pitch, 0, err


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('dst')
    ap.add_argument('--only', help='convert only groups whose name matches (others copied unchanged)')
    ap.add_argument('--keep', help='never convert groups whose name matches')
    ap.add_argument('--jobs', type=int, default=8)
    ap.add_argument('--view', type=float, default=0.75, help='judge errors at this display scale (Vita: 0.75)')
    ap.add_argument('--limit', type=float, default=24.0, help='worst-block error allowed (0..255), see block_error')
    ap.add_argument('--force', choices=['dxt5', '4444'], help='one format for every texture (testing)')
    ap.add_argument('--report', action='store_true', help='print each texture\'s choice and error')
    ap.add_argument('--keep-tex', help='keep 32-bit the textures whose file name matches (e.g. ATLASES\\\\X.PTX)')
    ap.add_argument('--dump', metavar='DIR', help='save each selected texture as a half-size PNG in DIR (derived game '
                    'data: a scratch folder only) and write nothing else')
    ap.add_argument('--tex-range', help='A:B: convert only textures whose index in their group is in [A, B) (bisecting)')
    args = ap.parse_args()
    src = open(args.src, 'rb').read()
    hdr = bytearray(src[:be(src, 0x0C)])
    assert hdr[:4] == b'rsb1' and be(hdr, 4) == 3, 'not a big-endian RSB v3'
    ngrp, gbeg, geach = be(hdr, 0x28), be(hdr, 0x2C), be(hdr, 0x30)
    npool, pbeg, peach = be(hdr, 0x48), be(hdr, 0x4C), be(hdr, 0x50)
    nptx, xbeg, xeach = be(hdr, 0x54), be(hdr, 0x58), be(hdr, 0x5C)
    groups = []
    jobs = []
    for gi in range(ngrp):
        e = gbeg + gi * geach
        name = bytes(hdr[e:e + 128]).split(b'\0')[0].decode()
        w = [be(hdr, e + 128 + 4 * k) for k in range((geach - 128) // 4)]
        goff, gsize = w[0], w[1]
        g = bytearray(src[goff:goff + gsize])
        assert g[:4] == b'rsgp', name
        p1off, p1z, p1size = be(g, 0x28), be(g, 0x2C), be(g, 0x30)
        ptx_count, ptx_before = w[17], w[18]
        convert = ptx_count > 0 and p1size > 0
        if args.only and not re.search(args.only, name):
            convert = False
        if args.keep and re.search(args.keep, name):
            convert = False
        part1 = None
        texes = []
        if convert:
            z = bytes(g[p1off:p1off + p1z])
            part1 = zlib.decompressobj().decompress(z) if p1z != p1size else z
            assert len(part1) == p1size, (name, len(part1), p1size)
            entries = {}
            names = {}
            for (p, typ, fname) in read_filelist(g, be(g, 0x4C), be(g, 0x48)):
                if typ == 1:
                    entries[be(g, p + 12)] = p
                    names[be(g, p + 12)] = fname
            # Every texture index of the group, in index order, as the game lays them out: each at the 4 KB-aligned
            # end of the one before, sized from the ptx table. An index may have no file-list entry and still own
            # its slot and bytes (LoadingThread_720 #239, 27x19): skipping it shifted every texture after it.
            pos = 0
            for li in range(ptx_count):
                x = xbeg + (ptx_before + li) * xeach
                tw, th, pp, pf = (be(hdr, x + 4 * k) for k in range(4))
                assert pf == 0, (name, li, pf)
                off, size = align(pos, ALIGN), pp * th
                p = entries.get(li)
                if p is not None:
                    assert (be(g, p + 4), be(g, p + 8), be(g, p + 24), be(g, p + 28)) == (off, size, tw, th), \
                        (name, li, hex(be(g, p + 4)), hex(off))
                pos = off + size
                conv = not (args.keep_tex and re.search(args.keep_tex, names.get(li, '')))
                if args.tex_range:
                    lo, hi = (int(v) for v in args.tex_range.split(':'))
                    conv = conv and lo <= li < hi
                texes.append((p, li, tw, th, pp, conv, off, size))
                if args.dump and conv:
                    from PIL import Image
                    a = np.frombuffer(part1[off:off + size], np.uint8).reshape(th, pp // 4, 4)[:, :tw]
                    im = Image.fromarray(np.ascontiguousarray(a[..., [1, 2, 3, 0]]), 'RGBA')
                    im.resize((max(1, tw // 2), max(1, th // 2))).save(
                        os.path.join(args.dump, f'{name}#{li}_{names.get(li, "").replace(chr(92), "_")}.png'))
                    conv = False
                if conv:
                    jobs.append((gi, len(texes) - 1, off, size, tw, th, pp))  # its bytes are copied when it is handed out
        groups.append(dict(name=name, e=e, g=g, w=w, convert=convert, texes=texes, p1z=p1z, p1size=p1size, part1=part1))
    if args.dump:
        return
    src_size = len(src)
    del src  # (2026-12-24, GitHub issue #4: the groups are copies; the file itself is not needed any more)
    print(f'{len(jobs)} textures to convert in {sum(g["convert"] for g in groups)} groups with {args.jobs} worker(s)',
          flush=True)
    results = {}
    # At most two textures per worker in flight (2026-12-24, GitHub issue #4): each texture's bytes are copied only when
    # it is handed out. Before, every texture was copied up front (about 600 MB more) and all of them were queued at once.
    # The results are the same: each texture is converted alone, and they are collected by (group, texture).
    with cf.ProcessPoolExecutor(args.jobs) as ex:
        todo = iter(jobs)
        busy = set()

        def hand_out():
            j = next(todo, None)
            if j is None:
                return False
            gi, ti, off, size, tw, th, pp = j
            busy.add(ex.submit(convert_texture, (gi, ti, groups[gi]['part1'][off:off + size], tw, th, pp, args.limit,
                                                 args.force, args.view)))
            return True
        for _ in range(2 * args.jobs):
            if not hand_out():
                break
        k = 0
        while busy:
            done, busy = cf.wait(busy, return_when=cf.FIRST_COMPLETED)
            for f in done:
                gi, ti, data, npitch, fmt, err = f.result()
                results[(gi, ti)] = (data, npitch, fmt, err)
                if k % 100 == 0:
                    print(f'  {k}/{len(jobs)}', flush=True)
                k += 1
                hand_out()
    counts = {0: 0, 1: 0, 256: 0}
    for (gi, ti), (data, npitch, fmt, err) in sorted(results.items()):
        counts[fmt] += 1
        if args.report:
            G = groups[gi]
            t = G['texes'][ti]
            print(f'  {G["name"]}#{t[1]} {t[2]}x{t[3]}: {dict([(0, "argb"), (1, "4444"), (256, "dxt5")])[fmt]} '
                  f'error {err:.1f}')
    print(f'formats: {counts[256]} DXT5, {counts[1]} 4444, {counts[0]} kept 32-bit (limit {args.limit})')
    # rebuild groups
    out_groups = []
    new_p1 = {}
    for gi, G in enumerate(groups):
        g = G['g']
        if not G['convert']:
            out_groups.append(bytes(g))
            new_p1[gi] = G['p1size']
            continue
        part = bytearray()
        # In texture-index order (texes is built that way): the game places textures by index, not by the file
        # list's order (file-list order swapped textures on the title screen; port/OPTIMIZATIONS.md O2b).
        for ti, (p, li, tw, th, pp, conv, ooff, osize) in enumerate(G['texes']):
            fmt = 0
            if conv:
                data, npitch, fmt, _ = results[(gi, ti)]
            else:
                data = G['part1'][ooff:ooff + osize]
            off = align(len(part), ALIGN)
            part += b'\0' * (off - len(part)) + data
            if p is not None:
                put(g, p + 4, off)
                put(g, p + 8, len(data))
            if conv and fmt != 0:
                x = xbeg + (G['w'][18] + li) * xeach
                put(hdr, x + 8, npitch)
                put(hdr, x + 12, fmt)
        part += b'\0' * (align(len(part), ALIGN) - len(part))
        p1off = be(g, 0x28)
        if G['p1z'] != G['p1size']:
            z = zlib.compress(bytes(part), 9)
            zpad = align(len(z), ALIGN)
            blob = z + b'\0' * (zpad - len(z))
        else:
            zpad = len(part)
            blob = bytes(part)
        put(g, 0x2C, zpad)
        put(g, 0x30, len(part))
        ng = bytes(g[:p1off]) + blob
        out_groups.append(ng)
        new_p1[gi] = len(part)
        e = G['e']
        put(hdr, e + 128 + 4 * 10, zpad)
        put(hdr, e + 128 + 4 * 11, len(part))
    # lay the groups out again, in their original order
    order = sorted(range(ngrp), key=lambda i: groups[i]['w'][0])
    pos = be(hdr, 0x0C)
    body = bytearray()
    for gi in order:
        data = out_groups[gi]
        put(hdr, groups[gi]['e'] + 128, pos)
        put(hdr, groups[gi]['e'] + 128 + 4, len(data))
        body += data
        body += b'\0' * (align(len(data), ALIGN) - len(data))
        pos = be(hdr, 0x0C) + len(body)
    # pools: the texture pool must hold the largest group that uses it
    for pi in range(npool):
        users = [gi for gi in range(ngrp) if groups[gi]['w'][2] == pi]
        e = pbeg + pi * peach + 128
        old = be(hdr, e + 4)
        if users and any(groups[gi]['convert'] for gi in users):
            put(hdr, e + 4, align(max(new_p1[gi] for gi in users), ALIGN))
        if be(hdr, e + 4) != old:
            pass
    open(args.dst, 'wb').write(bytes(hdr) + bytes(body))
    before = sum(G['p1size'] for G in groups) / 2 ** 20
    after = sum(new_p1.values()) / 2 ** 20
    print(f'textures unpacked: {before:.1f} -> {after:.1f} MB; file {src_size / 2 ** 20:.1f} -> '
          f'{(len(hdr) + len(body)) / 2 ** 20:.1f} MB; wrote {args.dst}')


if __name__ == '__main__':
    sys.exit(main())
