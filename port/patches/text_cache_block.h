// bejeweled3-vita (apply_vita_text_cache.py, 2026-12-18; second version 2026-12-19): replay of drawings that repeat.
//   strings: ImageFont::DrawString (sub_82414668) lays out every glyph of a string on every frame
//   boxes:   Graphics::DrawImageBox (sub_8240C730) covers a dialog or a button with hundreds of small tiles
// When the same drawing comes again with the same inputs (every one it reads: Graphics bytes, the colour stack top, the
// arguments, the target image's state), its images are put into the target's batch as finished vertices, with the
// game's state calls once per change.
// Position and scale are not part of the inputs: menu entries slide and grow. The corners are kept as they were before
// the position (whole pixels) and the target's matrix; both are applied when they change. That holds while nothing is
// cut off by the clip rectangle; otherwise a second entry with position and clip rectangle among its inputs is used.
// A drawing is recorded the 2nd time it is seen and replayed from the 3rd; entries unused for a while are dropped.
// Off: ux0:data/bejeweled3/notextcache.txt, only the boxes: noboxcache.txt. Check: textcheck.txt (the game draws; every
// replay is compared with what it drew).
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <memory>
#include <unordered_map>
#include <vector>
#include "bj3_blit_native.h"

REX_EXTERN(sub_8240BBA0);

void Bj3TextCacheStats(uint64_t hits, uint64_t misses, uint32_t entries, uint32_t kb);  // bejeweled3_frame_hooks.cpp: log
void Bj3TextCacheCheck(uint64_t strings, uint64_t boxes, uint64_t scaled, uint64_t moved, uint64_t images, uint64_t bad, double off);

namespace bejeweled3::textcache {
using ::bejeweled3::blit::LF;
using ::bejeweled3::blit::SF;
// Images that follow each other with the same states.
struct Run {
  uint32_t img, data, src, mode, v264, tex, first, count;
  int uv_state = -1;  // the texture-coordinate transform applied to the corners: -1 not yet, 0 none, 1 uv
  float uv[6];
};
struct Entry {
  std::vector<uint8_t> key;
  std::vector<std::pair<uint32_t, uint32_t>> g_end;  // Graphics words the drawing changes: offset, value as stored
  uint32_t width = 0;
  uint32_t last = 0;
  uint8_t state = 0;  // 0 seen once, 1 recorded, 2 not cacheable, 3 cut off by the clip rectangle: see the second entry
  uint32_t self = 0;
  int32_t area[4] = {};         // left, top, right, bottom of the drawing, from its position
  float sx = 0, sy = 0, m[6];   // the target's offset; the matrix and position the corners were made with
  std::vector<Run> runs;
  std::vector<uint8_t> verts;   // 4 corners of 32 bytes per image, as the game stores them
  std::vector<uint32_t> raw_uv; // 8 per image: the texture coordinates before the transform
  std::vector<float> local;     // 8 per image: the corners from the drawing's position, before the matrix
  size_t Bytes() const {
    return sizeof(Entry) + key.capacity() + g_end.capacity() * 8 + runs.capacity() * sizeof(Run) + verts.capacity() +
           4 * (raw_uv.capacity() + local.capacity()) + 32;
  }
  void Clear(uint8_t to) { runs = {}; verts = {}; raw_uv = {}; local = {}; g_end = {}; state = to; }
};
inline bool File(const char* name) {
#if defined(__vita__) || defined(__linux__)
  if (FILE* f = std::fopen(name, "rb")) { std::fclose(f); return true; }
#endif
  return false;
}
inline bool On() { static const bool on = !File("ux0:data/bejeweled3/notextcache.txt"); return on; }
inline bool BoxOn() { static const bool on = !File("ux0:data/bejeweled3/noboxcache.txt"); return on; }
inline bool Checking() { static const bool on = File("ux0:data/bejeweled3/textcheck.txt"); return on; }
inline std::unordered_map<uint64_t, std::unique_ptr<Entry>> g_map;
inline uint32_t g_clock = 0;
inline bool g_in_orig = false;  // the original body is running for Cached()
inline int32_t* g_rec = nullptr;  // the area of the string being recorded: left, top, right, bottom
inline uint64_t g_hits = 0, g_misses = 0;

// Guest bytes as they lie in memory (big-endian words kept as they are); one block copy unless the range crosses a
// 16 MB window granule.
inline void CopyGuest(uint8_t* base, uint8_t* out, uint32_t a, uint32_t n) {
  if ((a >> 24) == ((a + n - 1) >> 24)) { std::memcpy(out, REX_RAW_ADDR(a), n); return; }
  for (uint32_t i = 0; i < n; ++i) out[i] = REX_LOAD_U8(a + i);
}
inline float GetF(const uint8_t* p) { uint32_t w; float f; std::memcpy(&w, p, 4); w = __builtin_bswap32(w); std::memcpy(&f, &w, 4); return f; }
inline void PutF(uint8_t* p, float f) { uint32_t w; std::memcpy(&w, &f, 4); w = __builtin_bswap32(w); std::memcpy(p, &w, 4); }

inline int32_t Whole(float f) { return int32_t(uint32_t(uint64_t(rex::ppc::fctiwz(double(f))))); }

// In sub_8240BBA0 (DrawImage): the area a string covers, while it is recorded.
inline void Record(PPCContext& ctx, uint8_t* base) {
  int32_t* a = g_rec;
  if (!a) return;
  const uint32_t g = ctx.r3.u32, r = ctx.r7.u32;
  const int32_t x = Whole(LF(base, g + 8)) + ctx.r5.s32, y = Whole(LF(base, g + 12)) + ctx.r6.s32;
  a[0] = std::min(a[0], x); a[1] = std::min(a[1], y);
  a[2] = std::max(a[2], x + int32_t(REX_LOAD_U32(r + 8))); a[3] = std::max(a[3], y + int32_t(REX_LOAD_U32(r + 12)));
}

// The corners under the matrix m (first two rows) with the drawing at (x, y).
inline void Place(Entry& e, const float* m, int32_t x, int32_t y) {
  const float p[6] = {m[0], m[1], (m[0] * float(x) + m[1] * float(y) + m[2]) - e.sx,
                      m[3], m[4], (m[3] * float(x) + m[4] * float(y) + m[5]) - e.sy};
  if (std::memcmp(e.m, p, sizeof e.m) == 0) return;
  std::memcpy(e.m, p, sizeof e.m);
  const float* q = e.local.data();
  uint8_t* v = e.verts.data();
  for (size_t k = e.local.size() / 2; k; --k, q += 2, v += 32) {
    PutF(v, p[0] * q[0] + p[1] * q[1] + p[2]);
    PutF(v + 4, p[3] * q[0] + p[4] * q[1] + p[5]);
  }
}

// The captured images as runs, drawn at (x, y) through the matrix m. false: they cannot be replayed.
inline bool Build(Entry& e, const std::vector<::bejeweled3::blit::Op>& ops, const float* m, int32_t x, int32_t y, bool scaled) {
  e.runs.clear(); e.verts.clear(); e.raw_uv.clear(); e.local.clear();
  if (ops.empty()) return false;
  e.self = ops[0].self;
  e.sx = ops[0].sx; e.sy = ops[0].sy;
  const double det = double(m[0]) * m[4] - double(m[1]) * m[3];
  const double inv[4] = {m[4] / det, -m[1] / det, -m[3] / det, m[0] / det};
  e.verts.reserve(ops.size() * 128);
  e.raw_uv.reserve(ops.size() * 8);
  e.local.reserve(ops.size() * 8);
  for (const auto& op : ops) {
    if (op.self != e.self || op.sx != e.sx || op.sy != e.sy || (scaled && op.clip)) return false;
    if (e.runs.empty() || e.runs.back().img != op.img || e.runs.back().data != op.data || e.runs.back().src != op.src ||
        e.runs.back().mode != op.mode || e.runs.back().v264 != op.v264 || e.runs.back().tex != op.tex) {
      Run r{};
      r.img = op.img; r.data = op.data; r.src = op.src; r.mode = op.mode; r.v264 = op.v264; r.tex = op.tex;
      r.first = uint32_t(e.verts.size() / 128);
      r.uv_state = -1;
      e.runs.push_back(r);
    }
    ++e.runs.back().count;
    e.verts.insert(e.verts.end(), op.verts, op.verts + 128);
    for (int k = 0; k < 4; ++k) {
      uint32_t uv[2];
      std::memcpy(uv, op.verts + 32 * k + 24, 8);
      e.raw_uv.push_back(uv[0]); e.raw_uv.push_back(uv[1]);
      const double X = double(GetF(op.verts + 32 * k)) + e.sx - m[2], Y = double(GetF(op.verts + 32 * k + 4)) + e.sy - m[5];
      e.local.push_back(float(inv[0] * X + inv[1] * Y - x));
      e.local.push_back(float(inv[2] * X + inv[3] * Y - y));
    }
  }
  e.runs.shrink_to_fit();
  std::memset(e.m, 0xFF, sizeof e.m);  // not placed yet
  return true;
}

// Finished corners into the target's batch: two triangles per image, flushed where the game's own append flushes.
inline void Append(PPCContext& ctx, uint8_t* base, uint32_t dst, uint32_t F, const uint8_t* v, uint32_t count) {
  namespace bl = ::bejeweled3::blit;
  auto one = [&] {
    std::memcpy(REX_RAW_ADDR(F + 160), v, 128);
    bl::AppendQuad(ctx, base, dst, F);
    v += 128; --count;
  };
  auto flush = [&] {
    ctx.r3.u64 = dst; ctx.lr = 0x8256573Cu;
    REX_CALL_INDIRECT_FUNC(REX_LOAD_U32(REX_LOAD_U32(dst) + 336));
  };
  while (count) {
    const uint32_t cap = REX_LOAD_U32(dst + 92);
    uint32_t n = REX_LOAD_U32(dst + 88);
    if (cap < 12 || n > cap) { one(); continue; }
    if (cap - n < 6) {
      flush();
      n = REX_LOAD_U32(dst + 88);
      if (n > cap || cap - n < 6) { one(); continue; }
    }
    const uint32_t room = cap - n;
    uint32_t k = std::min(room / 6, (room - 3) / 6 + 1);  // up to the image after which the game flushes
    if (k > count) k = count;
    const uint32_t a = REX_LOAD_U32(dst + 84) + 32 * n, size = 192 * k;
    if ((a >> 24) != ((a + size - 1) >> 24)) { one(); continue; }
    uint8_t* out = REX_RAW_ADDR(a);
    for (uint32_t i = 0; i < k; ++i, out += 192, v += 128) {  // corners 0 1 2, 1 2 3
      std::memcpy(out, v, 96);
      std::memcpy(out + 96, v + 32, 96);
    }
    REX_STORE_U32(dst + 88, n + 6 * k);
    count -= k;
    if (n + 6 * k + 3 > cap) flush();
  }
}

// The recorded images into the batch: the game's state calls once per change (as the single draws left them). false
// (nothing drawn) when an image's data changed since the recording.
inline bool VertexReplay(PPCContext& ctx, uint8_t* base, Entry& e, uint32_t g) {
  namespace bl = ::bejeweled3::blit;
  const uint32_t self = e.self;
  if (REX_LOAD_U32(g + 112) != self || REX_LOAD_U32(REX_LOAD_U32(self) + 332) != 0x8255F178u ||
      REX_LOAD_U32(self + 40) != 32)
    return false;
  const uint32_t sp0 = ctx.r1.u32, F = sp0 - 304;
  const uint64_t lr0 = ctx.lr;
  REX_STORE_U32(F, sp0);
  ctx.r1.u32 = F;
  auto vcall = [&](uint32_t slot) { REX_CALL_INDIRECT_FUNC(REX_LOAD_U32(REX_LOAD_U32(self) + slot)); };
  auto leave = [&](bool r) { ctx.r1.u32 = sp0; ctx.lr = lr0; return r; };
  if (REX_LOAD_U32(REX_LOAD_U32(self) + 16) != 0x8255F700u || REX_LOAD_U32(g + 116) != REX_LOAD_U32(self + 120)) {
    ctx.r3.u64 = self; ctx.r4.u64 = g + 116; ctx.lr = 0x8240BCD0u;
    vcall(16);
  }
  ctx.r3.u64 = self; ctx.lr = 0x82566220u;
  sub_8255EA28(ctx, base);
  if ((ctx.r3.u32 & 0xFF) == 0) return leave(false);
  // The image's texture states; true while its data is what was recorded.
  auto select = [&](const Run& r) {
    uint32_t data;
    if (!bl::FastData(base, self, r.img, &data)) {
      ctx.r3.u64 = self; ctx.r4.u64 = 0; ctx.r5.u64 = r.img; ctx.lr = 0x8256623Cu;
      vcall(328);
      data = ctx.r3.u32;
    }
    if (data != r.data || REX_LOAD_U32(data + 8) != r.src) return false;
    ctx.r3.u64 = self; ctx.r4.u64 = data; ctx.lr = 0x82566254u;
    vcall(116);
    return (ctx.r3.u32 & 0xFF) != 0;
  };
  uint32_t seen[16] = {};  // (a crystal ball has more images than a string: bj3_ball_keep.h)
  int nseen = 0;
  for (const Run& r : e.runs) {
    bool known = false;
    for (int i = 0; i < nseen; ++i) known = known || seen[i] == r.img;
    if (known) continue;
    if (nseen == 16) return leave(false);
    seen[nseen++] = r.img;
    if (!select(r)) return leave(false);
  }
  uint32_t prev_img = nseen == 1 ? seen[0] : 0, prev_mode = ~0u, prev_v264 = ~0u;
  for (Run& r : e.runs) {
    if (r.img != prev_img) {
      select(r);
      prev_img = r.img;
    }
    if (r.mode != prev_mode) {
      ctx.r3.u64 = self; ctx.r4.u64 = r.mode; ctx.lr = 0x825662D4u;
      sub_82560080(ctx, base);
      prev_mode = r.mode;
    }
    if (r.v264 != prev_v264) {
      if (!bl::FastFilter(base, self, 0, r.v264)) {
        ctx.r3.u64 = self; ctx.r4.u64 = 0; ctx.r5.u64 = r.v264; ctx.lr = 0x82566300u;
        vcall(264);
      }
      prev_v264 = r.v264;
    }
    const uint32_t dev = REX_LOAD_U32(self + 116);
    if (REX_LOAD_U32(REX_LOAD_U32(REX_LOAD_U32(dev + 488) + 176) + 32) != r.tex) {
      ctx.r3.u64 = self; ctx.lr = 0x82565438u;
      sub_8255F470(ctx, base);
      ctx.r3.u64 = REX_LOAD_U32(self + 116); ctx.r4.u64 = 0; ctx.r5.u64 = r.tex; ctx.lr = 0x82565448u;
      sub_82532658(ctx, base);
    }
    float uv[6] = {};
    const int has = bl::UvXform(base, dev, uv, uv + 2, uv + 4) ? 1 : 0;
    if (has != r.uv_state || (has && std::memcmp(uv, r.uv, sizeof uv) != 0)) {
      r.uv_state = has;
      std::memcpy(r.uv, uv, sizeof uv);
      uint8_t* v = e.verts.data() + 128 * r.first + 24;
      const uint32_t* q = e.raw_uv.data() + 8 * r.first;
      for (uint32_t k = 4 * r.count; k; --k, v += 32, q += 2) {
        if (!has) { std::memcpy(v, q, 8); continue; }
        const float u = GetF(reinterpret_cast<const uint8_t*>(q)), w = GetF(reinterpret_cast<const uint8_t*>(q + 1));
        PutF(v, ((u * uv[2]) + uv[0]) + (w * uv[4]));
        PutF(v + 4, ((uv[3] * u) + uv[1]) + (uv[5] * w));
      }
    }
    Append(ctx, base, self, F, e.verts.data() + 128 * r.first, r.count);
  }
  return leave(true);
}

// textcheck.txt: the game's own images of this drawing against the replay's.
inline void Compare(const Entry& e, const std::vector<::bejeweled3::blit::Op>& ops, bool ok, bool box, bool is_scaled, bool is_moved) {
  static uint64_t strings = 0, boxes = 0, scaled = 0, moved = 0, images = 0, bad = 0, calls = 0;
  static double off = 0;
  ++(box ? boxes : strings);
  scaled += is_scaled;
  moved += is_moved;
  size_t i = 0;
  bool same = ok && ops.size() * 128 == e.verts.size();
  for (const Run& r : e.runs) {
    for (uint32_t k = 0; same && k < r.count; ++k, ++i) {
      const auto& op = ops[i];
      same = op.self == e.self && op.img == r.img && op.data == r.data && op.src == r.src && op.mode == r.mode && op.v264 == r.v264 && op.tex == r.tex;
      for (int c = 0; same && c < 4; ++c) {
        const uint8_t *a = op.verts + 32 * c, *b = e.verts.data() + 128 * i + 32 * c;
        const double d = std::max(std::fabs(double(GetF(a)) - GetF(b)), std::fabs(double(GetF(a + 4)) - GetF(b + 4)));
        off = std::max(off, d);
        same = d < 0.01 && std::memcmp(a + 8, b + 8, 16) == 0 && std::memcmp(a + 24, e.raw_uv.data() + 8 * i + 2 * c, 8) == 0;
      }
      ++images;
    }
  }
  bad += !same;
  if ((++calls & 2047) == 0) ::Bj3TextCacheCheck(strings, boxes, scaled, moved, images, bad, off);
}

// The Graphics words that differ from `before`.
inline void Changes(uint8_t* base, uint32_t g, const uint32_t* before, std::vector<std::pair<uint32_t, uint32_t>>& out) {
  uint32_t now[32];
  CopyGuest(base, reinterpret_cast<uint8_t*>(now), g, 128);
  out.clear();
  for (uint32_t i = 0; i < 32; ++i) if (now[i] != before[i]) out.emplace_back(4 * i, now[i]);
}

struct Key {
  uint8_t b[1536];  // 2026-12-22: room for the font layers' colours; 2026-12-28: and their data's colours
  uint32_t n = 0;
  void Put(uint32_t v) { std::memcpy(b + n, &v, 4); n += 4; }
  void Guest(uint8_t* base, uint32_t a, uint32_t len) { CopyGuest(base, b + n, a, len); n += len; }
};

// What a drawing's inputs are made of, and where it is.
struct Draw1 {
  uint32_t g, width_ptr;
  bool box;
  int32_t x, y, w, h;  // position in the Graphics' pixels; boxes: size
};

// true = drawn (the caller's body is skipped). original(): the recompiled body. key: the arguments' part.
template <typename Original>
inline bool Cached(PPCContext& ctx, uint8_t* base, Key& key, const Draw1& dr, Original original) {
  namespace bl = ::bejeweled3::blit;
  const uint32_t g = dr.g, d = REX_LOAD_U32(g + 112);
  if (!d || REX_LOAD_U32(d) != 0x820711DCu) return false;  // the D3D image class
  uint32_t before[32];
  CopyGuest(base, reinterpret_cast<uint8_t*>(before), g, 128);
  // Graphics: without its position (8, 12), clip rectangle (32..44), the colour stack's addresses (48..56) and its
  // render context (116, handed to the target at every replay)
  for (uint32_t i = 0; i < 32; ++i)
    if (i != 2 && i != 3 && (i < 8 || i > 14) && i != 29) { std::memcpy(key.b + key.n, &before[i], 4); key.n += 4; }
  const uint32_t cs0 = REX_LOAD_U32(g + 48), cs1 = REX_LOAD_U32(g + 52);
  key.Put(cs1 != cs0);
  if (cs1 != cs0) key.Guest(base, cs1 - 16, 16);
  // the target's state the vertices depend on
  const uint32_t t0 = REX_LOAD_U32(d + 68), t1 = REX_LOAD_U32(d + 72), dev = REX_LOAD_U32(d + 116);
  key.Put(REX_LOAD_U32(d + 4)); key.Put(REX_LOAD_U32(d + 56)); key.Put(REX_LOAD_U32(d + 60)); key.Put(REX_LOAD_U32(d + 40));
  key.Put(dev);
  if (dev) key.Put(REX_LOAD_U32(REX_LOAD_U32(REX_LOAD_U32(dev + 488) + 144) + 32));
  float m[9] = {1, 0, 0, 0, 1, 0, 0, 0, 1};
  bool scaled = false, free = LF(base, g + 16) == 1.0f && LF(base, g + 20) == 1.0f;  // free: position not an input
  key.Put(t1 != t0);
  if (t1 != t0) {
    float t[9];
    for (int i = 0; i < 9; ++i) t[i] = LF(base, t1 - 36 + 4 * i);
    const float det = t[0] * t[4] - t[1] * t[3];
    const bool flat = t[0] == 1.0f && t[1] == 0.0f && t[3] == 0.0f && t[4] == 1.0f;
    scaled = t[6] == 0.0f && t[7] == 0.0f && t[8] == 1.0f && std::fabs(det) > 1e-4f && std::fabs(det) < 1e4f && !flat;
    key.Put(scaled);
    if (scaled) std::memcpy(m, t, sizeof m);
    else { key.Guest(base, t1 - 36, 36); free = free && flat; }
  }
  while (key.n & 3) key.b[key.n++] = 0;
  const int32_t cx = int32_t(REX_LOAD_U32(g + 32)), cy = int32_t(REX_LOAD_U32(g + 36)),
                cr = cx + int32_t(REX_LOAD_U32(g + 40)), cb = cy + int32_t(REX_LOAD_U32(g + 44));
  auto inside = [&](const int32_t* a) { return dr.x + a[0] >= cx && dr.y + a[1] >= cy && dr.x + a[2] <= cr && dr.y + a[3] <= cb; };
  auto fix = [&] {  // the second entry's inputs
    key.Put(0xF1F1F1F1u);
    for (uint32_t i : {2u, 3u, 8u, 9u, 10u, 11u}) { std::memcpy(key.b + key.n, &before[i], 4); key.n += 4; }
    key.Put(uint32_t(dr.x)); key.Put(uint32_t(dr.y));
    free = false;
  };
  if (!free) fix();

  ++g_clock;
  if ((g_clock & 16383) == 0) {
    size_t bytes = 0;
    for (const auto& kv : g_map) bytes += kv.second->Bytes();
    ::Bj3TextCacheStats(g_hits, g_misses, uint32_t(g_map.size()), uint32_t(bytes >> 10));
  }
  if ((g_clock & 511) == 0) {
    for (auto it = g_map.begin(); it != g_map.end();)
      it = (g_clock - it->second->last > (it->second->state == 0 ? 600u : 4000u)) ? g_map.erase(it) : std::next(it);
  }
  uint64_t h = 0;
  Entry* e = nullptr;
  for (;;) {
    h = 1469598103934665603ull;
    for (uint32_t i = 0; i < key.n; i += 4) { uint32_t w; std::memcpy(&w, key.b + i, 4); h = (h ^ w) * 1099511628211ull; }
    h ^= h >> 29;
    auto it = g_map.find(h);
    e = it != g_map.end() ? it->second.get() : nullptr;
    if (e && (e->key.size() != key.n || std::memcmp(e->key.data(), key.b, key.n) != 0)) return false;  // collision
    if (!e || !free || (e->state != 3 && !(e->state == 1 && !inside(e->area)))) break;
    if (e->state == 3) e->last = g_clock;
    fix();
  }
  auto capture = [&] {
    bl::g_ops.clear(); bl::g_capture_bad = false; bl::g_capture = true;
    g_in_orig = true;
    original();
    g_in_orig = false;
    bl::g_capture = false;
  };
  if (e && e->state == 1) {
    e->last = g_clock;
    Place(*e, m, dr.x, dr.y);
    if (Checking()) {
      capture();
      static std::unordered_map<const Entry*, std::pair<int32_t, int32_t>> at;
      const auto here = std::make_pair(dr.x, dr.y);
      const bool moved = at.count(e) && at[e] != here;
      at[e] = here;
      std::vector<std::pair<uint32_t, uint32_t>> end;
      Changes(base, g, before, end);
      Compare(*e, bl::g_ops, !bl::g_capture_bad && end == e->g_end, dr.box, scaled, moved);
      return true;
    }
    if (VertexReplay(ctx, base, *e, g)) {
      ++g_hits;
      for (const auto& w : e->g_end) std::memcpy(REX_RAW_ADDR(g + w.first), &w.second, 4);
      if (dr.width_ptr) REX_STORE_U32(dr.width_ptr, e->width);
      return true;
    }
    e->Clear(0);  // an image changed: recorded again now
  }
  ++g_misses;
  if (e && e->state == 2) { e->last = g_clock; return false; }
  if (!e) {
    if (g_map.size() >= 1024) return false;
    auto ne = std::make_unique<Entry>();
    ne->key.assign(key.b, key.b + key.n);
    ne->last = g_clock;
    g_map[h] = std::move(ne);  // seen once; drawn normally
    return false;
  }
  // second sighting: run the original and record its images
  e->last = g_clock;
  int32_t area[4] = {INT32_MAX, INT32_MAX, INT32_MIN, INT32_MIN};
  if (dr.box) { area[0] = dr.x; area[1] = dr.y; area[2] = dr.x + dr.w; area[3] = dr.y + dr.h; }
  else g_rec = area;
  capture();
  g_rec = nullptr;
  bool clip = false;
  for (const auto& op : bl::g_ops) clip = clip || op.clip;
  Changes(base, g, before, e->g_end);
  bool odd = false;  // a change of a word that is not among the inputs
  for (const auto& w : e->g_end) odd = odd || w.first == 8 || w.first == 12 || (w.first >= 32 && w.first < 60) || w.first == 116;
  const int32_t rel[4] = {area[0] - dr.x, area[1] - dr.y, area[2] - dr.x, area[3] - dr.y};
  if (free && area[0] <= area[2] && (!inside(rel) || clip)) { e->Clear(3); return true; }
  if (odd || bl::g_capture_bad || !Build(*e, bl::g_ops, m, dr.x, dr.y, scaled) || e->self != d) { e->Clear(2); return true; }
  std::memcpy(e->area, rel, sizeof rel);
  e->width = dr.width_ptr ? REX_LOAD_U32(dr.width_ptr) : 0;
  e->state = 1;
  return true;
}

// In sub_82414668 (font r3, Graphics r4, x r5, y r6, string r7, colour r8).
template <typename Original>
inline bool Draw(PPCContext& ctx, uint8_t* base, Original original) {
  if (!On() || g_in_orig) return false;
  const uint32_t font = ctx.r3.u32, g = ctx.r4.u32, str = ctx.r7.u32, col = ctx.r8.u32;
  if (ctx.r10.u32 != 0) return false;  // the caller wants the drawn areas
  const uint32_t len = REX_LOAD_U32(str + 16);
  if (len == 0 || len > 200) return false;
  const uint32_t chars = REX_LOAD_U32(str + 20) < 8 ? str : REX_LOAD_U32(str);
  Key key;
  key.Put(font); key.Put(REX_LOAD_U32(font + 48)); key.Put(REX_LOAD_U8(REX_LOAD_U32(font + 20) + 112)); key.Put(len);
  for (int i = 0; i < 4; ++i) key.Put(REX_LOAD_U32(col + 4 * i));
  {  // 2026-12-22: each active layer's pushed colour (ImageFont::PushLayerColor: font +48 the list, a node's layer at +8, its colour
     // stack +124/+128, the top one used). The menus push white onto the selected entry: without it, a replay kept the white on the
     // entry that had it when recorded ("the white text does not follow the gem cursor").
    const uint32_t head = REX_LOAD_U32(font + 48);
    uint32_t node = head ? REX_LOAD_U32(head) : 0, n = 0;
    for (; node && node != head; node = REX_LOAD_U32(node), ++n) {
      if (n >= 8) return false;  // more layers than the key has room for: the game draws it
      const uint32_t c0 = REX_LOAD_U32(node + 8 + 124), c1 = REX_LOAD_U32(node + 8 + 128);
      key.Put(c1 != c0 ? 1u : 0u);
      if (c1 != c0) key.Guest(base, c1 - 16, 16);
      // 2026-12-28: the layer data's colour multiply (+132) and add (+148), which the drawing reads too (82414A44..). The score
      // numbers are tinted and faded there: without them a replay kept the colour of the recording ("wrong colour, flashing").
      const uint32_t data = REX_LOAD_U32(node + 8 + 4);
      if (!data) return false;
      key.Guest(base, data + 132, 32);
    }
    if (!node) return false;
    key.Put(n);
  }
  key.Guest(base, chars, 2 * len);
  while (key.n & 3) key.b[key.n++] = 0;
  const Draw1 dr{g, REX_LOAD_U32(ctx.r1.u32 + 84), false, Whole(LF(base, g + 8)) + ctx.r5.s32, Whole(LF(base, g + 12)) + ctx.r6.s32, 0, 0};
  return Cached(ctx, base, key, dr, original);
}

// In sub_8240C730 (Graphics r3, source rectangle r4, target rectangle r5, image r6).
template <typename Original>
inline bool DrawBox(PPCContext& ctx, uint8_t* base, Original original) {
  if (!On() || !BoxOn() || g_in_orig) return false;
  const uint32_t g = ctx.r3.u32, img = ctx.r6.u32, to = ctx.r5.u32;
  if (!img) return false;
  Key key;
  key.Put(0xB0C0B0C0u); key.Put(img);
  key.Guest(base, ctx.r4.u32, 16); key.Guest(base, to + 8, 8);
  key.Guest(base, img + 44, 16); key.Guest(base, img + 64, 20);  // its size and its place in a sheet
  const Draw1 dr{g, 0, true, Whole(LF(base, g + 8)) + int32_t(REX_LOAD_U32(to)), Whole(LF(base, g + 12)) + int32_t(REX_LOAD_U32(to + 4)),
                 int32_t(REX_LOAD_U32(to + 8)), int32_t(REX_LOAD_U32(to + 12))};
  return Cached(ctx, base, key, dr, original);
}
}  // namespace bejeweled3::textcache
