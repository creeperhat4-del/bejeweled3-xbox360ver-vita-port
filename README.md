# Bejeweled 3 for PS Vita (from the Xbox 360 version)

An unofficial port of the Xbox 360 (XBLA) release of Bejeweled 3 to the PlayStation Vita. It uses static
recompilation. The game's PowerPC code is translated to C++ ahead of time and built for the Vita's ARM CPU. It is not
emulation.

It is based on [bejeweled3-nx](https://github.com/ChanseyIsTheBest/bejeweled3-nx), the Nintendo Switch port by
ChanseyIsTheBest and contributors. Its renderer comes from [reNut](https://github.com/masterspike52/reNut) by
masterspike52. This port would not exist without their work. This repository is not a GitHub fork because it holds only the
changes for the Vita, as a patch against a fixed commit of bejeweled3-nx. All projects used are listed under
[Credits](#credits).

All eight game modes play and progress saves. Some busy moments still slow down, and there are a few known bugs. See
[Status](#status).

## Please read first: this port is vibecoded

Almost all of the Vita port's code and documentation was written by an AI coding assistant. I directed the work, tested it
on a real Vita and made the decisions, but I did not write or review the code line by line.

I did it this way because I have a full-time job. I don't have the time to reverse engineer and port a game by hand,
and I just want to play Bejeweled 3 on the go. If you would rather not use or support AI-assisted software, that is a
fair position. Please don't download it, and no hard feelings.

## About this account

The account hosting this repository is a throwaway account, created only for this release.

- **Please do not send direct messages to this account** in any form. They will not be read or answered.
- **If you find a problem, open an issue in the [Issues](../../issues) tab** of this repository. Include your Vita
  model, firmware, plugins and what you did when it went wrong. Logs help (see [Logs](#logs)).

## Why the Xbox 360 version

The port starts from the Xbox 360 version because a Nintendo Switch port of it already exists:
[bejeweled3-nx](https://github.com/ChanseyIsTheBest/bejeweled3-nx). That project already recompiles the 360 game with
the ReXGlue SDK and solves most of the hard problems, such as the renderer, audio, file formats and save data. This
port builds on it and replaces the Switch parts with Vita ones.

The PC version would have meant recompiling a different executable for a different CPU and graphics API from scratch.
That would take far more time than adapting an existing, working port.

## No game files included

This repository does **not** contain the game: no executable, no code generated from it, no data files, no textures and
no sounds. You need your own legally obtained copy of Bejeweled 3 for Xbox 360 (XBLA).

Two small things in it do come from the game:

- the LiveArea pictures (icon and background), which are composed from the game's own art;
- `port/vita/vita_shaders.pack` (98 KB), a translation of the game's 28 small shaders. The game creates most of them
  while it runs, so the build script can't get them from its program file.

The VPK contains the program: the port's own code and the game's program, translated to C++ and compiled for the Vita.
Apart from the LiveArea pictures it contains no pictures, sounds, music or data files of the game and not the original
executable, and it does not run without them. The build scripts make those files from your copy. They go into
`ux0:data/bejeweled3/` on your Vita.

The program never downloads anything, and neither it nor the build script tells you where to get the game. Please do not
ask for game files, prebuilt game data or links to them in the issues, and don't post any.

## Screenshots

| | |
|---|---|
| ![Main menu](docs/screenshots/menu.png) | ![Mode select](docs/screenshots/modes.png) |
| ![Classic mode](docs/screenshots/classic.png) | ![Lightning mode](docs/screenshots/lightning.png) |
| ![Controls screen with the Vita layout](docs/screenshots/controls.png) | ![Frame rate menu](docs/screenshots/frame_rate.png) |
| ![Dialog with Vita button prompts](docs/screenshots/prompts.png) | |

The screenshots show the running game at the Vita's native 960x544 resolution, some on a Vita and some in the Vita3K
emulator. They are for illustration only. The game's art belongs to its owners.

## Status

Working:

- Boots to the menus and plays every game mode: Classic, Lightning, Zen, Quest, Poker, Ice Storm, Diamond Mine and
  Butterflies.
- Saves and progress, with automatic save backups (see [Save backups](#save-backups)).
- Sound effects and music, played by a sound engine written for the Vita.
- The PopCap intro movie. START skips it.
- A screen that shows the progress while the shaders are prepared on the first launch.
- Front touch screen: swap gems, and tap windows, buttons and the on-screen button prompts.
- A small frame rate menu (see [Frame rate menu](#frame-rate-menu)).
- The Achievements button opens a box in the style of the game's Records screen, with the achievements and a Stats page.
- The Quit button on the main menu goes back to the LiveArea.
- Local leaderboards, using the game's own leaderboard screens. The Vita system username replaces the Xbox profile.
- Achievements as Vita trophies. Every tier of every badge (Bronze, Silver, Gold, Platinum) has its own trophy, and there
  is a platinum trophy. This needs the NoTrpDrm plugin, see [Trophies](#trophies).
- PS Vita button prompts, and a redrawn controller image on the Controls screen for both control schemes.

While the game loads, the PS button and the quick menu are locked, because leaving at that moment could freeze the
console. They work again when PRESS START appears.

Known issues:

- The frame rate still drops in busy moments: long cascades, the hyperspace level change and the end of a quest (see
  [Performance](#performance)).
- Starting the game takes about 30 seconds of black screen before the intro movie.
- A few messages that should never appear still mention Xbox LIVE (for example "connection to Xbox LIVE has been
  lost").
- Crashes have happened during testing, and long sessions are not tested enough yet.

Button mapping:

| Action | Vita |
|---|---|
| Select / swap gems (Primary scheme) | Cross |
| Swap left / up / right / down (Blitz scheme) | Square / Triangle / Circle / Cross |
| Move cursor | Left stick or D-pad |
| Swap direction | Right stick |
| Hint | L |
| Zen options | R |
| Pause | START |
| Restart | SELECT |
| Frame rate menu | Hold SELECT |
| Achievements box: Achievements / Stats page | L / R |
| Back | Circle |

## Performance

### Frame rate menu

Hold SELECT to open it, anywhere in the game. Left and Right choose, Circle closes. The choice is saved.

| Setting | What you get | Recommended clocks |
|---|---|---|
| 30 fps (default) | 30 fps in most play | CPU 444 MHz, GPU and bus at their default |
| 60 fps | 45 to 60 fps, less in the busiest moments | CPU 500 MHz at most, with your own overclocking plugin |

The game sets the CPU to 444 MHz by itself. The GPU and the buses stay at 111 MHz. The game runs at the same speed with
both settings.

### Measured frame rates

Measured on a PS Vita at 444 MHz with the 60 fps setting. Each pair is the lowest and the highest average over a few
seconds of play.

| Mode | Frames per second |
|---|---|
| Classic | 46 to 60 |
| Zen | 56 to 60 |
| Poker | 52 to 56 |
| Ice Storm | 48 to 60 |
| Diamond Mine | 50 to 59 |
| Butterflies | 42 to 60 |
| Lightning | 52 to 60, and 37 to 53 in Blazing Speed |
| Quest, most of the quests | 41 to 59 |

With the default 30 fps setting, Classic, Diamond Mine and Ice Storm stay at 29 to 30 fps in normal play. The heaviest
places:

| Place | Frames per second |
|---|---|
| Buried Treasure quest | 28 to 30 |
| Time Bomb quests | 24 to 29 |
| Lightning, deep in Blazing Speed | 29 to 30 |
| Diamond Mine, depth 20 | 24 to 30 |

Single frames can still take longer, for example when many special gems go off at once. The change to the next level can
stop the picture for about half a second.

### How it works

The recompiled Xbox 360 code is too slow for the Vita on its own, so the parts that cost the most were rewritten.

- **Native code.** The busiest functions of the game, such as the board update, gem and text drawing, matching and
  the effect lists, were rewritten as native C++. The game's rules are kept exactly: the same moves, matches and scores as on
  the Xbox 360.
- **Profile-guided build.** The rest of the recompiled code is compiled with counts taken from real play on a Vita.
- **Effects recorded once, then played back.** The flame, star and hypercube effects, explosions and similar loops are
  recorded as small sprite animations. They replace hundreds of particles.
- **Fewer updates where you won't notice.** Animated backgrounds refresh 12 times a second, and large effects less
  often than the game itself. Speeds stay the same.
- **Still pictures are kept.** Menus, pop-ups and quiet parts of the board are drawn once and reused.
- **Sound.** The sounds are converted ahead of time and mixed by a small engine, which replaced the recompiled audio
  library.
- **Memory.** Textures are compressed for the Vita, and old backgrounds are freed.

Some visual details therefore differ slightly from the Xbox 360: particles, glows, distortion and the display gamma.

When a frame takes too long, the game skips pictures and keeps its normal speed. Below about 13 fps it slows down
instead.

## Progress

| Area | State |
|---|---|
| Boot, menus, all game modes | Working |
| Saves | Working |
| Sound and music | Working |
| Intro movie, first-launch screen | Working |
| Trophies (NoTrpDrm) | Working |
| Local leaderboards | Working |
| Touch screen, Vita button prompts | Working |
| Frame rate at 444 MHz | 29 to 30 fps in most play; above 45 fps in most play with the 60 fps setting |
| Long-session stability | Being tested |
| PS button during loading | Locked until the game is loaded |
| Xbox LIVE messages | A few left |

## Requirements

To play:

- A PS Vita or PS TV on HENkaku/Ensō.
- [kubridge](https://github.com/bythos14/kubridge), the stock release, loaded as a kernel plugin.
- `libshacccg.suprx` at `ur0:data/libshacccg.suprx`. The port uses it once, on the first launch, to prepare the game's
  shaders. It is a Sony module, so it is not included here. You have to extract it on your own console.
- Your own copy of Bejeweled 3 (Xbox 360, XBLA).
- About 300 MB of free space on `ux0:`.
- [NoTrpDrm](https://github.com/Rinnegatamante/NoTrpDrm), only for trophies.

To make the game data: a Linux PC with Python 3 (with NumPy and Pillow), ffmpeg and `rsvg-convert` (from librsvg).
It needs about 2.5 GB of free memory. The script starts one texture worker per free GB; to choose the number yourself,
start it as `DATA_JOBS=1 ./build.sh --data-only ...` (slower, least memory).

To build the VPK yourself as well: also git, CMake, Ninja, clang, zstd, curl and the Python modules xxhash and zstandard.

## Installing

1. Download `bejeweled3.vpk` from the [Releases](../../releases) page and install it with VitaShell.
2. Make the game data from your own copy of the game on a Linux PC:

   ```
   git clone <this repository> && cd <the folder>
   ./build.sh --data-only "/path/to/your/Bejeweled 3 XBLA package"
   ```

3. Copy the folder `release/bejeweled3/` to `ux0:data/` on the Vita. Never share it: it is made from your copy of the
   game.
4. Start the game. The first launch prepares the shaders, which takes about 20 seconds. A screen shows the progress.

To get trophies too, see [Trophies](#trophies).

To update, install the new VPK over the old one. Your saves and the game data in `ux0:data/bejeweled3/` stay.

## Building

You only need this to build the VPK yourself. One command does everything: it downloads the sources, translates your
copy of the game, builds the VPK and converts the game's data for the Vita.

```
git clone <this repository> && cd <the folder>
./build.sh "/path/to/your/Bejeweled 3 XBLA package"
```

The result is in `release/`:

| Result | What to do with it |
|---|---|
| `release/bejeweled3.vpk` | Install it with VitaShell |
| `release/bejeweled3/` | Copy this folder to `ux0:data/` on the Vita |

- The folder is made from your copy of the game. Never share it.
- VitaSDK is installed to `~/vitasdk` if you don't have it.
- The first build takes a long time. If a step fails, the script shows the end of its log. Fix the cause and run the same
  command again; finished steps are not repeated.

### Trophies

Trophies need the [NoTrpDrm](https://github.com/Rinnegatamante/NoTrpDrm) plugin. The VPK on the Releases page has the trophy
pack in it:

1. Install NoTrpDrm and restart the Vita.
2. Start the game and wait on the main menu. The Vita installs the trophies once.

Achievements and badges you already earned unlock after that.

If you build the VPK yourself, the pack is made from your copy of the game, on the Vita:

1. Start the game and play for about five minutes. The game makes the pack in the background. It is finished when the file
   `ux0:data/bejeweled3/trophy/NPWR93330_00/PACK.VER` exists.
2. Copy the folder `ux0:data/bejeweled3/trophy/NPWR93330_00` to the PC and build again with its path:
   `REXGLUE_VITA_TROPHY_PACK=/path/to/NPWR93330_00 ./build.sh "/path/to/your/Bejeweled 3 XBLA package"`.
   Or, without building again: close the game and copy the folder `ux0:data/bejeweled3/trophy` into
   `ux0:app/BJWL00003/sce_sys/` with VitaShell. That copy is removed whenever you install a new VPK.

### What is in `port/`

- `bj3vita.patch`: the port's changes to the sources of bejeweled3-nx, at upstream commit `6d6f3d7`. It contains no
  generated game code.
- `patches/`: the changes to the generated code, applied in the order of `patches/ORDER`. Your PC generates that code from
  your copy of the game, so it can't be part of the patch above.
- `codegen.partition.json.zst`: which function goes into which generated file. The changes and the counts below need the
  same layout every time.
- `vita/`: the LiveArea pictures and the license texts that go into the VPK, and the translated shaders for the data folder.
- `thirdparty/libxmp/`: the part of libxmp that plays the music.
- `assets/buttons/`: the button symbols. They are drawn by `tools/make_button_symbols.py`.
- `tools/`: set-up, conversion and packing scripts.
- `pgo_vita.tar.zst`: counts of which code runs often, taken from real play. The compiler uses them to make a faster
  program.

## Save backups

After every save the game keeps a copy of all save files in `ux0:data/bejeweled3/savebackup/` (the last three copies).
The copy is made about 10 seconds after the last save, in the background. Each copy has a list of its files' sizes and
checksums. If a save was cut short, for example by closing the game or a flat battery while "Saving..." was on screen,
the next start puts back the newest copy that matches its list. Otherwise nothing is touched, so a save you copy in by
hand stays.

## Logs

The port writes logs to `ux0:data/bejeweled3/logs/`, a new one at every start. Attach the latest one to bug reports,
after removing anything personal. Old logs are not deleted: you can remove them at any time.

## License

GPL-3.0. See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md). bejeweled3-nx is GPL-3.0, so this port is too. The
ReXGlue SDK parts stay under BSD-3-Clause.

**Source code.** All of the port's source is here: `port/bj3vita.patch` and `port/patches/` hold every change to
bejeweled3-nx, and `build.sh` builds the same program as the VPK in the releases. The one part that can't be published is
the C++ code translated from the game's program, because it belongs to the game's owners. Your PC makes it from your own
copy during the build.

**Libraries under the LGPL.** The program contains vitaShaRK (LGPL-3.0), SceShaccCgExt (LGPL-2.1), FFmpeg
(LGPL-2.1-or-later) and libmspack (LGPL-2.1). You can replace any of them by your own version and build the program again:
the first two are taken from your VitaSDK, the sources of the other two are in `work/sdk/thirdparty/` after the first
build. All license texts are in `LICENSES.txt` in the VPK and in
[port/vita/licenses/LICENSES.txt](port/vita/licenses/LICENSES.txt).

The license allows you to study, change and share this code. If you share it, or anything built from it, such as a
VPK or a fork, you must:

- publish the full source under the same license;
- keep the license and the notices;
- credit the original work as described in [NOTICE.md](NOTICE.md);
- mark your changes.

Re-uploading this work without its source, without the license or with the credits removed violates the license.

**reNut.** Its author allows forks for non-commercial use and asks that the
[reNut repository](https://github.com/masterspike52/reNut) is mentioned wherever a fork is advertised. This port is free and
will stay free. If you share it or write about it, please mention reNut too.

## Credits

This port would not exist without:

- [bejeweled3-nx](https://github.com/ChanseyIsTheBest/bejeweled3-nx) and the ReXGlue Switch ports it comes from, by
  NebadasSwifty, ChanseyIsTheBest, StevenSND and contributors;
- the [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk), by Tom Clay;
- [Xenia](https://xenia.jp);
- [reNut](https://github.com/masterspike52/reNut), by masterspike52, whose renderer this port draws with, in the version of
  ChanseyIsTheBest's ports ([renut_nx_ultimate_base](https://github.com/ChanseyIsTheBest/renut_nx_ultimate_base));
- [plume](https://github.com/renderbag/plume);
- [XenosRecomp](https://github.com/hedge-dev/XenosRecomp);
- [VitaSDK](https://vitasdk.org);
- [kubridge](https://github.com/bythos14/kubridge) and SceShaccCgExt, by bythos14;
- [vitaShaRK](https://github.com/Rinnegatamante/vitaShaRK) and [NoTrpDrm](https://github.com/Rinnegatamante/NoTrpDrm), by
  Rinnegatamante;
- [FFmpeg](https://ffmpeg.org) and [libmspack](https://www.cabextract.org.uk/libmspack/);
- [Vita3K](https://vita3k.org);
- [libxmp](https://github.com/libxmp/libxmp), which plays the music.

The full list is in [NOTICE.md](NOTICE.md).

## Disclaimer

Bejeweled and PopCap are trademarks of Electronic Arts Inc. PlayStation and PS Vita are trademarks of Sony Interactive
Entertainment Inc. Xbox and Xbox 360 are trademarks of Microsoft Corporation. This is a fan project. It is not
affiliated with, endorsed by or sponsored by any of them. It is provided as is, without warranty. Use it at your own
risk.
