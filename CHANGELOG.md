# Changelog

## 1.2.1

**Faster**

- Level changes: the next level's background is read in while the current level is played, so the stop when a level
  ends is shorter.

**Fixed**

- The points that pop up after a match no longer show in the wrong colour or flicker between two colours.

## 1.2.0

**New**

- The Achievements button opens a box in the style of the game's Records screen, with the title's achievements and a
  second page, Stats (L/R or left/right to switch). Before, the button did nothing.
- The main menu shows "HOLD SELECT: FRAME RATE". The frame rate box has the game's blur behind it and its button sounds.
- Save backups: after every save the game keeps a copy of the saves (the last three, in
  `ux0:data/bejeweled3/savebackup/`). If a save was cut short, for example by closing the game while "Saving..." was
  on screen, the next start puts the last good copy back.
- The game's settings file is written to a new file first and then swapped in, so a cut-short write can no longer
  leave it half written.

**Faster**

- The black screen at launch, before the intro movie, is about 45 s shorter.
- Opening a mode: the long stops while the game loads its pictures are gone.
- Butterflies: the butterflies themselves are drawn from a recording, all together, so many butterflies on the board
  cost less.

**Fixed**

- The Quit button on the main menu goes back to the LiveArea instead of crashing.
- At 30 fps, pop-ups and the settings no longer open at half speed.
- How to Play: the example moves are no longer cut off while the box zooms open or closed.
- Settings menus: the white text of the selected option follows the cursor again.
- When a mode starts, the gems no longer drop over the main menu's sky for a moment.

**Known issues**

- Busy moments still drop below the chosen frame rate.

## 1.1.0

**New**

- The VPK has the trophy pack in it. With NoTrpDrm, trophies work without copying anything by hand.

**Faster**

- Diamond Mine runs much smoother deep into a game: 24 to 30 fps at depth 20 with the default 30 fps setting, where
  1.0.0 dropped to 15 or 16.
  - Ores and crystals: their glow and sparkles are drawn together for all of them instead of one item at a time.
  - Breaking a rock or lava block throws far fewer rock and gravel pieces (one in eight of the original).
  - The ground is drawn faster.
- Butterflies: the particles of each butterfly are recorded once and played back, so new butterflies no longer drop
  the frame rate.
- Ice Storm: the "MULTIPLIER" announcement is made once per number and then only recoloured. Before, the game drew it
  and read it back from the graphics chip many times a second.
- Time Bomb: fewer smoke puffs from the flying pieces of a bomb gem, so explosions cost much less.
- The match search skips more boards where no match is possible, and the game's animation curves run as native code.
  Both were checked against the game's own code: the same results.
- The game's data file is read ahead in pieces that grow from 512 KB to 2 MB, so the short stops when a mode starts
  or the level changes are shorter.

**Fixed**

- Diamond Mine: the drills, the depth meter, the time bar and the treasures flying to the bucket move in step with
  their numbers again when a stage is cleared (+30 s).
- The green achievement pop-up from the Switch version no longer shows. The Vita's own trophy pop-up stays.
- Trophies: the "The data is corrupt (NP-10229-4)" message for the trophy data no longer shows when the game starts.

**Known issues**

- Busy moments still drop below the chosen frame rate.

## 1.0.0

The first release with a ready-made VPK.

**New**

- The PopCap intro movie. START skips it.
- A screen that shows the progress while the shaders are prepared on the first launch.
- A small frame rate menu: hold SELECT. 30 fps is the default, 60 fps is the other choice.
- A sound engine made for the Vita. The crackling is gone.
- Windows, buttons and the lists in the game react to the touch screen.
- One command builds everything: the program and the game data for the Vita.

**Faster**

- The CPU runs at 444 MHz by default.
- The busiest parts of the game are native code now: the board, matches, gems, text, effects and menus.
- The compiler uses counts from real play on a Vita.
- Gem flames, glows, explosions and similar effects are recorded once and played back.
- Menus, pop-ups and quiet parts of the board are kept as pictures instead of being drawn every time.
- Animated backgrounds refresh 12 times a second.
- The Buried Treasure and Time Bomb quests, the ice columns and the drill in Diamond Mine run much smoother.
- Lightning: the score panel and the electricity around time gems cost half as much.
- The next level's background is loaded ahead, so the level change no longer stops for long.
- When a frame takes too long, the game skips pictures and keeps its normal speed.

**Fixed**

- Alchemy: squares turn to gold with their animation.
- Quest relics: no more black or grey pictures, and the violet glow after four quests is back.
- Balance: the trails from the gems to the weights are complete again.
- The long freeze at the start of an Avalanche quest is gone.
- The screen no longer flashes when a quest starts.
- Trophies work on a real Vita (with NoTrpDrm). Before, they only worked in the emulator.
- Leaderboards show the Vita's username instead of "User".
- Diamond Mine, Ice Storm and Poker: flickering and missing pictures.
- The PS button can no longer freeze the console during loading: it is locked until PRESS START appears.

**Known issues**

- Busy moments still drop below the chosen frame rate.
