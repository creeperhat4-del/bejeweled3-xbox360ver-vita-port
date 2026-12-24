#!/usr/bin/env bash
# Bejeweled 3 for PS Vita: everything in one step, from your own copy of the game to the VPK and the data folder.
#
#   ./build.sh "/path/to/your Bejeweled 3 XBLA package"
#
#   ./build.sh --data-only "/path/to/the package"     only the data folder, for a VPK you downloaded (a minute or two, no downloads)
#
# The result is in release/:
#   bejeweled3.vpk   install this on the Vita with VitaShell
#   bejeweled3/      copy this folder to ux0:data/ (made from your copy of the game: never share it)
#
# Needs Linux with git, cmake, ninja, python3 (numpy, Pillow, xxhash, zstandard), clang, zstd, curl, ffmpeg and rsvg-convert.
# --data-only needs only python3 (numpy, Pillow), ffmpeg and rsvg-convert.
# VitaSDK is installed to ~/vitasdk if $VITASDK points nowhere. A step that is done is not repeated: after an error, fix the
# cause and start the script again. BJ3_WORK: the work folder (default: work/ beside this script); JOBS: compile jobs;
# DATA_JOBS: workers for the textures and sounds (default: one per GB of free memory, at most JOBS; DATA_JOBS=1 needs
# about 2.5 GB).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PORT="$HERE"; [ -d "$HERE/port" ] && PORT="$HERE/port"
DATA_ONLY=0; [ "${1:-}" = --data-only ] && { DATA_ONLY=1; shift; }
export BJ3_WORK="${BJ3_WORK:-$HERE/work}"; [ $DATA_ONLY = 0 ] || BJ3_WORK="$BJ3_WORK.data"
W="$BJ3_WORK"; OUT="$HERE/release"; LOG="$W.logs"; JOBS="${JOBS:-$(nproc)}"
UPSTREAM="${BJ3_UPSTREAM:-https://github.com/ChanseyIsTheBest/bejeweled3-nx.git}"; BASE=6d6f3d7
PKG="${1:-}"
say() { printf '\n== %s\n' "$*"; }
die() { printf '\nSTOP: %s\n' "$*" >&2; exit 1; }
again() { local i; for i in 1 2 3; do "$@" && return 0; echo "-- attempt $i failed: $*"; sleep $((i * 10)); done; return 1; }  # for downloads
mkdir -p "$LOG" "$OUT/bejeweled3/game_root"
step() {  # step <name> <what> <command...>: once, with its output in a log file
  local name=$1 what=$2; shift 2
  [ -e "$LOG/$name.done" ] && { echo "   $what: done before"; return 0; }
  say "$what"
  { set -e; "$@"; } > "$LOG/$name.log" 2>&1 &  # in the background: only there the first error ends the step
  wait $! || { tail -25 "$LOG/$name.log" >&2; die "$what failed. The whole output: $LOG/$name.log"; }
  touch "$LOG/$name.done"
}

# --- tools ---------------------------------------------------------------------------------------------------------------
missing=""
tools="python3 ffmpeg rsvg-convert" modules="numpy PIL"
[ $DATA_ONLY = 1 ] || { tools="$tools git cmake ninja clang zstd curl"; modules="$modules xxhash zstandard"; }
for t in $tools; do command -v "$t" > /dev/null || missing="$missing $t"; done
for m in $modules; do python3 -c "import $m" 2> /dev/null || missing="$missing python3-$m"; done
[ -z "$missing" ] || die "please install:$missing"
# ffmpeg builds without some codecs exist (e.g. a distribution's "free" build): find out now, not after the long steps
codecs="$(ffmpeg -hide_banner -decoders 2>/dev/null; ffmpeg -hide_banner -encoders 2>/dev/null)"
for c in xma2 wmv3 wmav2 libx264 aac; do
  printf '%s\n' "$codecs" | grep -q " $c " || missing="$missing $c"
done
[ -z "$missing" ] || die "your ffmpeg has no$missing (the game's sounds are XMA2, its intro movie WMV; the movie is made H.264 with libx264): install a full ffmpeg build"
[ -e "$LOG/game.done" ] || [ -f "$PKG" ] || die "give the path of your Bejeweled 3 XBLA package: ./build.sh \"/path/to/the package\""
[ -z "$PKG" ] || PKG="$(realpath "$PKG")"
if [ $DATA_ONLY = 0 ]; then
export VITASDK="${VITASDK:-$HOME/vitasdk}" PATH="${VITASDK:-$HOME/vitasdk}/bin:$PATH"
get_vitasdk() { rm -rf "$W.vdpm"; again git clone -q https://github.com/vitasdk/vdpm "$W.vdpm" && cd "$W.vdpm" && ./bootstrap-vitasdk.sh && ./install-all.sh; }
command -v arm-vita-eabi-gcc > /dev/null || step vitasdk "VitaSDK (downloads about 1 GB)" get_vitasdk
for l in libkubridge_stub.a libSDL3.a libSceShaccCg_stub.a libopus.a; do
  [ -f "$VITASDK/arm-vita-eabi/lib/$l" ] || die "$l is missing in VitaSDK: run install-all.sh of https://github.com/vitasdk/vdpm"
done
fi

# --- sources -------------------------------------------------------------------------------------------------------------
get_sources() {
  # (no tags: the SDK's version check would take the game's for its own)
  rm -rf "$W" && again git clone -q --no-tags "$UPSTREAM" "$W" && cd "$W" && git config core.autocrlf false && git checkout -q -b vita "$BASE"
  git apply --whitespace=nowarn "$PORT/bj3vita.patch"
  git add -A  # (the state of the sources the step "the port's changes" goes back to)
  mkdir -p tools/vita && cp -r "$PORT/vita/sce_sys" tools/vita/  # LiveArea pictures
}
get_thirdparty() { cd "$W" && again python3 tools/fetch_thirdparty.py && again bash "$PORT/tools/fetch_block_codecs.sh" && again bash "$PORT/tools/fetch_dxc.sh"; }
get_game() { mkdir -p "$W/out" && cd "$W" && python3 "$PORT/tools/stfs_extract.py" "$PKG" assets/game_root && [ -f assets/game_root/default.xex ] && [ -f assets/game_root/main.rsb ]; }
# (from nothing each time: its last passes must not see their own output)
translate() {
  rm -rf "$W/app/generated"; mkdir -p "$W/app/generated/default"
  # which function goes into which file: the profile of real play and the port's changes go by these files
  zstd -dqc "$PORT/codegen.partition.json.zst" > "$W/app/generated/default/codegen.partition.json"
  bash "$PORT/tools/build_codegen.sh" && bash "$PORT/tools/codegen.sh"
}
shader_dump() { cd "$W" && python3 tools/renut_shader_dump.py --image out/default_image.bin --out out/renut_shader_dump; }
# The changes to the translated code. Some of these scripts changed the sources too when they were made; the sources have all that
# already (bj3vita.patch), so whatever they do there is taken back.
patches() {
  cd "$PORT"
  local p
  touch "$LOG/patches.list"  # the ones done: none is applied twice if this step is interrupted
  for p in $(cat patches/ORDER); do
    grep -qx "$p" "$LOG/patches.list" && continue
    case $p in apply_vita_bg_prefetch|apply_vita_release) git -C "$W" checkout -- . ;; esac  # (these two go by the finished sources)
    echo "-- $p"; python3 "patches/$p.py" "$W" || return 1
    echo "$p" >> "$LOG/patches.list"
  done
  # the profile of real play (which code runs often): a clearly faster program
  if [ -f "$PORT/pgo_vita.tar.zst" ]; then
    rm -rf "$W/pgo_vita"
    zstd -dc "$PORT/pgo_vita.tar.zst" | tar -x -C "$W"
    local f; for f in "$W"/pgo_vita/*@W@*; do mv "$f" "${f/@W@/${W//\//#}#}"; done  # these names hold the work folder's path
  fi
}
if [ $DATA_ONLY = 1 ]; then
step game "your copy of the game" get_game
else
step sources "the sources" get_sources
step thirdparty "third-party sources" get_thirdparty
step game "your copy of the game" get_game
step translate "translating the game's program to C++" translate
step shaders "the game's shaders" shader_dump
step patches "the port's changes" patches
fi

# --- the program ---------------------------------------------------------------------------------------------------------
configure() {
  local pgo=""; [ -d "$W/pgo_vita" ] && pgo=use
  mkdir -p "$W/out/vita"; [ -f "$PORT/hot_order.ld" ] && cp "$PORT/hot_order.ld" "$W/out/vita/"
  local tc="$W/tools/vita/cmake/vita-arm.cmake"  # no path of this PC in the program:
  grep -q file-prefix-map "$tc" || sed -i "s|set(_VITA_ARCH_FLAGS \"|&-ffile-prefix-map=$W=. |" "$tc"
  cmake -G Ninja -S "$W/app" -B "$W/out/vita" -DCMAKE_TOOLCHAIN_FILE="$W/tools/vita/cmake/vita-arm.cmake" -DCMAKE_BUILD_TYPE=Release \
    -DBEJEWELED3_GUEST_WINDOW=ON -DBEJEWELED3_RNG_TRACE=OFF -DBEJEWELED3_NATIVE_RENDERER=OFF -DREXGLUE_BUILD_TESTS=OFF -DBEJEWELED3_PGO="$pgo"
}
if [ $DATA_ONLY = 0 ]; then
step configure "configuring" configure
say "compiling with $JOBS jobs (the first time: an hour or more)"
nice -n 10 ninja -C "$W/out/vita" -j "$JOBS" > "$LOG/compile.log" 2>&1 || { grep -m5 -A6 "error" "$LOG/compile.log" >&2; die "compiling failed: $LOG/compile.log"; }
cp "$W/out/vita/bejeweled3.vpk" "$OUT/bejeweled3.vpk"
fi

# --- the game's data for the Vita ----------------------------------------------------------------------------------------
G="$W/assets/game_root"; D="$OUT/bejeweled3"
# One texture worker takes up to about 0.75 GB and the texture step's own process about 1.3 GB (2026-12-24, GitHub issue
# #4: one worker per CPU core needed 8 GB and more, and the system stopped the build). So: one worker per GB that is free.
if [ -z "${DATA_JOBS:-}" ]; then
  free_mb=$(awk '/^MemAvailable:/ { print int($2 / 1024) }' /proc/meminfo 2>/dev/null || echo 0)
  DATA_JOBS=$(( (free_mb - 1500) / 1000 ))
  [ "$DATA_JOBS" -le "$JOBS" ] || DATA_JOBS=$JOBS
  [ "$DATA_JOBS" -ge 1 ] || DATA_JOBS=1
  echo "   $((free_mb / 1024)) GB of memory free: $DATA_JOBS worker(s) for the textures and sounds (DATA_JOBS sets it)"
  [ "$free_mb" -ge 2500 ] || echo "   WARNING: less than 2.5 GB of memory is free: close other programs if the textures step is stopped"
fi
textures() { python3 "$PORT/tools/rsb_vita_repack.py" "$G/main.rsb" "$W/out/main_1.rsb" --view 0.75 --limit 60 --keep-tex FONTS --jobs "$DATA_JOBS"; }
controls() { python3 "$PORT/tools/rsb_vita_controls.py" "$W/out/main_1.rsb" "$W/out/main_2.rsb" && python3 "$PORT/tools/rsb_vita_strings.py" "$W/out/main_2.rsb"; }
sounds() { python3 "$PORT/tools/rsb_vita_sounds.py" "$W/out/main_2.rsb" "$D/game_root/main.rsb" "$D/game_root/sounds.bin" --jobs "$DATA_JOBS"; }
movie() { python3 "$PORT/tools/intro_vita.py" "$(find "$G" -iname intro.wmv | head -1)" "$D/game_root/intro_vita.mp4"; }
# (the game makes most of these shaders itself while it runs: they can't be taken from its program file)
shader_pack() { cp "$PORT/vita/vita_shaders.pack" "$D/"; }
rest() { cd "$G" && find . -type f ! -name main.rsb -exec cp --parents {} "$D/game_root/" \;; }
step textures "textures for the Vita" textures
step controls "Vita buttons and texts" controls
step sounds "sounds and music" sounds
step movie "the intro movie" movie
step pack "the shader pack" shader_pack
step rest "the game's other files" rest
rm -f "$W/out/main_1.rsb" "$W/out/main_2.rsb"
say "finished"
[ $DATA_ONLY = 1 ] || echo "   $OUT/bejeweled3.vpk: install it with VitaShell"
echo "   $OUT/bejeweled3/: copy this folder to ux0:data/ ($(du -sh "$OUT/bejeweled3" | cut -f1)). It is made from your game: do not share it."
