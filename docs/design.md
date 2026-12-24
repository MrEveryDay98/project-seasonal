# Design notes

## Feel: Seasons

8-way movement and Seasons' item handling, with the NES game's world, enemy
placement and progression.

## Overworld width: drop column 0

NES overworld rooms are 16x11 squares. Seasons' large rooms are 15x11.

Widening Seasons rooms to 16 is unattractive. Room data already has a stride of
16, but the engine marks the 16th column solid and relies on it as the barrier
for objects leaving either side of the room (`@blankDataAroundCollisions` in
`code/bank0.s`). The room edge would also be pixel 256, which overflows the
8-bit `wRoomEdgeX`, and 240 is assumed in many object files.

Cropping column 0 from every overworld room turns out to be nearly free. By
`seasonal width`, in both quests:

| | drop column 0 | drop column 15 |
|---|---|---|
| side crossings fully closed | 0 | 0 |
| side crossings newly opened | 0 | 0 |
| side crossings narrowed | 2 (rooms 14, 78) | 6 |
| rooms split into separate areas | 0 | 0 |
| hidden squares or entrances lost | 0 | 0 |

Cropping the same column everywhere keeps north/south neighbours aligned.
Every x position taken from the NES data must shift left by one square.
The analysis is per 16x16 square with secrets unopened; it does not model the
raft or ladder.

## Levels (`seasonal/dungeons.py`)

All nine levels of each quest are built from `World.dungeon_room` by the same
code. Only the tables at the top of the file know about particular levels.

- **Room numbers.** Room r of Levels 1-6 is room `$80|r` of group 4, of Levels 7-9 room
  `$80|r` of group 5; cellars are the side-view rooms of the same number two groups up.
  The lower halves of those groups are the overworld and the caves.
- **Fit.** NES floors are 12x7 squares and ours 13x9 inside the walls, so `fit` repeats
  one column and two rows. It picks them so that the doors stay in line, the room stays
  even, and no ditch that the ladder must cross becomes two squares wide.
- **Looks.** `LOOKS` names the Seasons dungeon that each level takes its tiles and colors
  from, `MUSIC` its music. Tilesets `$37-$3F` are ours, `$56-$5E` the cellars.
- **Ditches.** The NES square `$F4` is water or lava by level: see `MOAT`. The black
  floor `$24` is floor, because Link can walk there on the NES. Link is held back from
  water and lava by his own wall test, so he cannot drown; what flies, shots, and the
  ladder pass. Level 1's water gets its own blue, since in that tileset it has the
  purplish blue of the walls.
- **Doors** are the engine's: locked, bombable and shutters, remembered in the room's
  flags. As in Seasons, an open doorway is a plain gap in the wall. For the walls of the
  second quest that Link can walk through see below.
- **The keeper** (interaction `$20`, code in bank `$54`) is one object for whatever the
  engine has no part for: items on the floor or after a fight, old men and their hints,
  bomb upgrades, the hungry Goriya, the gate of Level 9, the way out with a piece of
  the Triforce, and light in dark rooms. Its numbers from `$78` on are the scenes of
  `seasonal/ending.py`, in bank `$55`.
- **Carried items.** As in the NES code, an item goes where the first monster of its room
  goes if that is a Stalfos, a Gibdo or a Like-Like. Link can take it from the monster;
  otherwise it stays where the monster falls. If the monster is already gone when Link
  comes back, the item lies in its usual place.
- **Dark rooms** have Seasons' unlit torches in the corners. As on the NES, one flame of
  the candle lights the room, wherever it burns. Ganon's room lights up by itself.
- **Keys** are one shared count, `wDungeonSmallKeys[0]`, as on the NES. Seasons draws one
  digit; from ten on ours takes the place of the "x" too.
- **Rings of blocks** around stairs: in some rooms of Levels 1, 5, 7, 8 and 9 the block that
  opens the ring is fast until the monsters are dead, as on the NES. For whoever comes up
  the stairs inside it, though, it is loose at once: not every Link has something to shoot.
- **Shots.** Link's beams, arrows and boomerangs fly over blocks, statues and torches, as on
  the NES, and stop at the walls. Seasons asks one routine what an item may pass; the hook at
  07:4BAA adds these squares for those three objects only, for a thrown bomb asks there too
  and must not land on a block. A Goriya's boomerang, a Wizzrobe's magic and a Stalfos's bone
  do the same (10:7F40, `foes._shots`); fireballs pass everything in Seasons too. Rocks stop, as
  on the NES. On the overworld everything solid stops every shot; on the NES only rocks.
  `tools/check_shots.py` tests all this.
- **Death** and a saved game start again at the entrance of the level, as on the NES. On the
  overworld and in its caves both lead back to the first screen (`_new_game` in
  `seasonal/build.py`), whatever place the file has: that is decided when it is loaded.
- A dying boss sets bit 7 of its room's flags, the bit that also brings out hidden stairs.
  Boss rooms of the second quest have some, and in others a block stands where they appear:
  there the stairs are ours, with bit 6 (`own stairs`).
- Seasons keeps a list of its treasure chests and shows them open once a room's item is taken.
  Both lists are blanked, or its chests would stand in our rooms.
- The map screen shows each level's real shape, its number, and the boss's room with the
  compass. The number plates are drawn with the game's own font.

What the levels use: banks `$50-$53` (layouts, tables 6 and 3), `$54` (keeper), `$42:7600`
(Level 1's metatiles), `$11:7000-7DFF` (object lists), `$00:3EC8` (wall test), and in place
of Seasons' data: dungeon table `1:4CE5` and floor plans `1:4F41`, warps `4:6D4E-7CFF`, texts of
groups `$02` and `$3A`, name plates `28:5646-628F`. Small patches: `1:5DBF`, `2:522B`,
`2:6443`, `2:6881`, `5:5D9D`, `6:4351`, `8:52D4`, `10:4720`, `3F:45A0`.

`tools/check_dungeons.py` enters every room, compares it with the NES, uses every door,
item, block, staircase and ditch, and plays Level 1 from start to end.
`tools/play_through.py` plays the whole game, the ending included, one part per level and
all parts at once. A part starts with what the parts before it must end with. It also
lists the ways to run out of keys and the rooms with no way back. There are a few of
each, all as in the NES maps: spending the first key of Level 6 on the lock between `6A`
and `7A`, one order of four locks in Level 7, a one-way door in Level 5 and four on the
west side of Level 9. In the second quest: a lock each in Levels 3 and 6 that is better left
for later, and one-way walls in Levels 4 and 9. Its Level 3 has one more lock than keys, so
Link has to bring one from an earlier level or a shop. A key or bombs from a shop gets Link on; saving and continuing at
the entrance gets him out.
`tools/dungeon_map.py` draws a whole level from the running game.

### The ending (`seasonal/ending.py`)

- Link holds up the Triforce when he comes to Ganon. Ganon leaves ashes with the Triforce
  of Power on them; taking it opens the shutter to Zelda.
- Beside Zelda the closing words are said and both hold up a Triforce. Then the file is
  saved as finished, with full hearts, and goes on at the first screen of the game.
- The credits are the engine's own: its scenery, timing and music, with the names and the
  closing words read from the NES ROM. A line of the screen holds ten sprites and the
  screen forty, so `_timing` spaces the pages.
- As on the NES, the first quest's credits promise another quest, and the file then starts the
  second quest with nothing but the player's name and number of deaths. The second quest's
  credits show those two and end the story; after them that quest starts again.
- Space: bank `$55`, `$19:7800-79DF` (letters), `$1A:7C00-7DFF` (sprites), `$14:4000-459C`
  (the credits' own lists), `0A:6DD2` (their timing), and patches at `3:5E8A` and `3:62BD`.

## Enemies

On the overworld (`seasonal/enemies.py`) the NES decides which monsters a screen
has and how many. Each becomes its Seasons counterpart with Seasons' own
behaviour, health and drops, placed on a random open square.

- Zoras come up in any screen the NES gives a river Zora. Water has one of the
  engine's water ids for this.
- Every statue is a sleeping Armos, and pushing any gravestone wakes a Ghini.
  Seasons made a monster of each statue on the screen, all waiting for Link. With the dozen
  outside Level 6 the game ran at half its speed. Now one object watches the squares
  around Link, and makes an Armos of the statue he touches. The sword hurts it as on the
  NES: three hits of the first, two of the second, one of the third.
  Beating the Ghini that was there from the start beats the rest too.
- Leevers only searched the area of a small room; they now use the whole screen.
- Boulders are an extra kind of Seasons' boulder part that bounces down the screen
  and starts again at the top. Its code is in the tail of bank $10.
- The pond fairies are Seasons' great fairy.
- Not carried over: on 20 NES screens monsters walk in from the edges one by one.
  Here they are on the screen when it loads, as Seasons does it.

### In the levels (`seasonal/foes.py`)

`DUNGEON_KINDS` maps NES monster numbers to enemies; `objects()` makes a room's object
list. Ordinary monsters are Seasons' own, with its health and its drops except seeds, which
nothing here uses (3F:4807). Exceptions: the
Goriya uses the art of the boss one, and Pols Voice can be cut (two cuts of the first
sword) and dies from one arrow, as on the NES.

Seasons' bosses expect their own room, story and tools, so `seasonal/bosses.py` has code
for most of them. The engine runs bosses from banks $0E and $0F; we run them from copies
in $58 and $59, where the bosses we do not need make way. A hook in bank 0 ($3F54) picks
the bank. All of them wait for the doors, stop the music and start the boss theme; the
last one to die gives the level's music back, sets bit 7 of the room's flags and leaves
the enemy count at 0. With that bit set none appears.

| NES | Here | Beaten by |
|---|---|---|
| Aquamentus, Moldorm | Seasons' own | sword |
| Dodongo, one or three | Seasons' own, without spikes to throw it on | two bombs, eaten |
| Manhandla | Seasons' own; heads can be hurt at any time | sword, bombs |
| Digdogger | Seasons' art; splits into one or three | flute, then sword |
| Gohma, red and blue | Seasons' art, walks along the top wall | arrows into the open eye: one, three |
| Gleeok, 2 to 4 heads | Seasons' art, NES rules with loose heads | sword on the heads |
| Vire | small one of Seasons' art, splits into two Keese | sword |
| Lanmola, red and blue | new, moves on the squares as on the NES | sword |
| Patra, two kinds | new, two orbits | sword, the eight small ones first |
| Ganon | Seasons' art; unseen until hit | sword, then a silver arrow |
| Zelda and her fires | Seasons' art | sword puts out the four fires |

- Weapons: the engine has a table of effects for each kind of weapon. Arrows had no kind
  of their own, so $10 is an arrow and $11 a silver one. For all monsters not named above
  they do what the sword's beam does.
- Unlike the NES, smoke does not stun Dodongo, and a Gel clings to Link instead of hurting.

### Sprites from elsewhere (`seasonal/sprites.py`, `seasonal/bossart.py`)

`sprites.py` turns NES pattern tiles, or pictures of the Oracle games, into a sheet of
8x16 tiles, pictures and animations for the engine. It knows nothing about monsters.
`bossart.py` holds the looks of Patra and Lanmola: from the NES ROM, from Seasons
(Digdogger's eye, Moldorm), from Ages (Eyesoar) or from Link's Awakening DX (its desert
Lanmola). Every source fills the same list of animations, so code and behaviour are the
same for all of them.

A Moldorm of Seasons turns back at walls only and got caught in open doorways. The code at
0D:7F00, called from 0D:6260, sends it straight back once it is beyond the floor. Other
monsters may step into a doorway, as in Seasons, and come out by themselves.

Our sheets, one for each of Zelda, the fires, Patra and Lanmola, are in bank $1A from
$70E0, their pictures in bank $12 from $7C7F, their animations in bank $0C from $7EA0.

- **What they take from Link** (`damage.py`) is read from the NES game's one table for monsters
  and shots. A monster's number is looked up when it hits him (07:47D7). A shot gets its number
  when it appears (3F:43F0), from who has fired it: a red Wizzrobe's magic takes four hearts and
  a blue one's two, but in Seasons it is one shot. Rings come after that. Like Likes and
  Wallmasters hurt as they take hold of him, which Seasons does not do; so letting go of
  him must not touch him if he is dying by then, or the game stands still.
  `tools/check_damage.py` measures every kind and compares it with the NES ROM.

`tools/check_foes.py` goes to a real room for each kind, lets it hurt Link, beats it
with the real weapons and checks what is left.

## The second quest (`seasonal/quests.py`, `seasonal/second.py`)

- **Two games in one.** `build_quest` makes each quest as a ROM of its own, and
  `quests.join` puts the second into banks `$80-$FF`. The game only knows the numbers of the
  first. It sets a bank with `ld ($2222),a` everywhere, 325 times, and `one_way` turns each into
  a call of a routine at `$C090`, in RAM, which adds `$80` in the second quest. Loading a file
  puts the right routine there, from `wFileIsHeroGame`; turning the console on puts the first
  one there before anything else. So write `ld ($2222),a` as ever, but no other way. Bank 0 is always in sight and must be the same in both (`join`
  makes sure); so must bank 7, which is running at that moment. Everything else may differ, so
  code that only the second quest needs is only in its half. The ROM is 4 MB.
- **Not the ninth bit.** At first the second quest was in `$100-$17F`, which needs the ninth
  bit of the bank (`$3000`) and 8 MB. In emulators that worked; on an EZ-Flash Junior a file of
  the first quest was shown the rooms of the second.
- **Numbering.** Some levels are kept in swapped slots: slots 1 to 9 are Levels 1, 3, 2, 5, 4,
  6, 8, 7 and 9. Tables, caves, rooms and parts of the Triforce go by slot; `level_number` is
  for display.
- **Walls to walk through** look like any other. `passages` in secrets.py opens the square
  only while Link is near, before he moves, so nobody else gets through. The same code
  lets him out of a wall that is a way in from its other side only, and shuts it behind him.
- **Bubbles.** Blue ones give the sword back, red ones take it until a blue one, a
  potion, a fairy or a piece of the Triforce gives it back. Ropes flash and take four times as
  much, and Stalfos throw swords.
- **"Life or money"** asks for 50 Rupees or a heart container, and opens the way.
- **The whirlwind** still goes where the first quest had its levels, as on the NES.

## How the overworld gets into Seasons

- NES rooms $00-$7F replace room group 4, which uses the engine's large rooms.
  The original group's warps, objects, signs and tile changes are blanked.
- Layouts use the game's own compression, in new bank $40.
- Three regions share one set of tile graphics but have their own palette and
  metatile table: summer (most of the map), autumn (the brown woods in the west)
  and graveyard. A small hook in bank 0 loads the tables from bank $42.
- Metatile ids matter: the engine gives some ids behaviour (diggable, cuttable,
  water, warp). `tileset.py` picks ids from pools by what the square should do.
- All art is Seasons' own. `art.py` decompresses it from the user's ROM; the repo
  only names tilesets and metatile numbers.
- Mountains are plateaus: a rim with red and cream trim, a layered cliff face on
  the south side, and flowery grass with bushes and big trees (forest) or
  bare ground with a few boulders (mountain) on top.
- Cliff faces are capped only where they meet open ground; against another wall
  they run straight in, as in Seasons. Seasons has no one-square cliff stubs, so
  the single squares of rock the NES rounds its corners with are opened up
  (`_square_corners`). No route opens or closes.
- Where the dropped column was a screen's left wall, the wall takes column 1
  (`_close_sides`). `check_rooms.py` fails if any screen exit leads into something
  solid, apart from the raft docks and the Lost Hills.
- The wall under the ladder at the top of 1F is false, as on the NES.
- Every cliff face is one square tall, so the rim always follows the foot. Uneven
  heights, or faces at different depths drawn as one band, break the perspective.
- NES trees are paired into Seasons' large round trees where a 2x2 block fits;
  the rest use the one-tile tree.
- Level entrances use Syrup's hut where the NES had a tree, and the Snake's Remains
  door elsewhere, fitted into three squares with ordinary cliff edges. Statues are Tarm Ruins totems; Armos are Seasons' Armos.
- Secrets are shown, not hidden: burnable trees are brown and never part of a big
  tree, and bombable walls use Seasons' own cracked wall.
- Decor breaks up barren ground. Grass and pale patches are only looks. Cacti
  are solid squares the NES does not have, so they only stand where all eight squares
  around them are open and can never block a route. The NES look has none: its ground
  is the NES's, and a second table of collisions (`Tileset.open_collision`) opens the squares.
- The waterfall (screens `0A` and `1A`) is Seasons', with foam at its foot. It moves because the
  tilesets use Seasons' animation of lakes and waterfalls, not the one of rivers.
- Water is a wall. Link has no flippers; the raft and ladder open the way in memory.
- Two caves of the NES open inside a cliff and a wood after a rock is pushed (screens 1D
  and 49). Ours open on the nearest ground beside them (`Tileset.reveal`). Marked rocks
  have bare soil around them, for they slide a square.

## Items (`seasonal/items.py`)

`ITEMS` maps every NES item number to a Seasons treasure. The treasure objects have
subid $20 plus the NES number (table at 15:7E00), so shops, caves, levels and monsters all
hand out the same things. Better kinds are never replaced by worse ones.

| NES item | Here |
|---|---|
| shields | always up, never on a button: see below |
| swords, boomerangs, bombs, rod, bracelet, recorder, letter, map, compass, rupees, hearts | the Seasons item nearest to it |
| candle | throws one flame, an ember seed's: blue once a screen, red as often as you like. Needs no seeds and opens no seed menu |
| bow and arrows | an arrow costs a rupee and needs both bow and arrows; silver ones do twice the harm |
| rod | swings, and shoots a beam; with the book the beam burns where it hits |
| rings | half and a quarter of the harm, and a blue or red tunic. They are worn at once; the ring menu is not used |
| potions | save Link once or twice when his hearts run out, like Seasons' own potion, instead of being drunk from the menu |
| keys | one count for all levels, so a key from a shop opens any lock. Taking one shows no message |
| magical key | opens locked doors and uses up no small keys (hook at 06:433B) |
| bait | lies on the ground for 765 frames, one at a time, and draws Octoroks, Moblins, Goriyas, Vire and Keese. It is only used up by the hungry Goriya |
| raft, ladder, book, silver arrows and others without a counterpart | treasure flags that Seasons leaves unused, saved with the file |
| Triforce pieces | Seasons' essences, in the menu too |

- Pictures: `ICONS` is the one table that says where each comes from. Candle, bow, arrows,
  raft and ladder take their shapes from the NES sprites, read from the ROM by tile
  number; the Triforce is art that Seasons only shows in its credits. The NES draws
  no outlines and its sprites fill their box, so `finish.py` first closes them up by a row
  or two, then outlines them in black and lights them from the upper left, like the
  game's own icons. The recorder is drawn for this project
  (`drawings.py`). With `--ages` the book and the bait,
  and with `--awakening` the rod (also in Link's hand) and the letter, come from those games. They go into gaps of an icon sheet (1B:7A20).
- The menu has two pages instead of three (`pause.py`): what goes on the buttons, and all
  the rest, which is what Link carries for good, the Triforce and SAVE. Rings, the season and
  pieces of heart are gone. The second page is laid out by code in bank $5D.
- Words replace lines of Seasons that this game never shows (`UNUSED`), in their space.
- Code: banks $06 (from $7800: candle, bait, bow, rings, potions) and $07 (from $7900:
  bait, arrow, rod's beam, book). An arrow is item $28; the bait is treasure $04 and,
  lying down, item $14.
- The bait does what a scent seed does: it sets `wScentSeedActive` and its place each frame.
  Lynels, Ropes and Darknuts would come for that too, so they no longer do; Keese (hooks to
  0D:7F80) and Vire now turn towards it. On the NES black Keese do not come. Here all Keese
  are the same monster, and do.
- `fitted` stops the build if a line of our text is wider than the box.
- Gasha seeds, the ring menu, tree seeds, Maple and seasons are never given or called.

## The shield (`seasonal/shield.py`)

- Link has the small one from the start and it takes no slot. It is up unless he swims, rides,
  carries something or is using an item. An older file loses the shield from its bag.
- It stops shots and nothing else, as on the NES. In Seasons a monster that walks into it bumps
  off, and so does the sword a Darknut or Moblin holds; here both hurt. The hook at 07:42B4
  answers "no shield" for every monster's body, and the sword (part $1D) has lost its shield bits.
- Which shots each shield stops is Seasons' own table, except that the magical one also stops a
  Lynel's beam (part $1B, mode $66), as on the NES. Seasons only asks whether a shot touches the
  shield's box, so some from the side were stopped too. A hook at 07:42B4 also asks
  whether the shot flies towards the side he faces.
- While he uses his sword nothing is stopped, as on the NES. In Seasons the blade knocks rocks,
  arrows and bones away, which looks as if he blocked them; their rows in the table at 07:6940
  (what a shot takes notice of) now have only Link and his shield. His pictures with the sword
  drawn show no shield in Seasons, and that has stayed.
- A Like Like only eats the magical shield, and leaves the small one. It lets go of Link without
  eating if he presses buttons 19 times within its 90 frames, which is Seasons' rule. Shops sell the magical
  one to anybody who does not have it, by level and not by treasure.
- `tools/check_shield.py` shoots at him from four sides while he faces four ways,
  and into his face in the middle of a swing and of a thrust. It holds every kind of monster, and a
  Darknut's sword, against the side he faces. It also leads a Like Like to him
  from each side.

## Saved games

Seasons' own: three files with two copies each and a sum. `tools/check_saves.py` goes through
the menus with buttons and restarts the emulator from the cartridge's memory each time:
save and go on, save and quit, no save, dying, copy, erase, one or both copies spoilt.

## Secrets and ways across (`seasonal/secrets.py`)

- `secrets()` lists each: 22 walls to bomb, 16 trees to burn, 4 rocks, a gravestone, 4
  Armos and the recorder's pond, then the bracelet under a statue and the heart container
  on the coast. That is every one with something behind it in the first quest; the second has
  57, many of them for the recorder. What only matters in the other quest looks the same but
  does not react.
- Opening one puts a cave mouth ($E8) or stairs ($E7) on the map, plays the secret sound
  and sets bit 6 ($40) of the screen's room flags. Seasons uses bit 4 for "visited" and 5
  for "item taken" there. The room is redrawn from that bit when Link comes back; a rock
  that was pushed stays where it went.
- Rocks and the gravestone move up or down only, as on the NES. Rocks need the bracelet.
- Raft: from the docks of 3F and 55 up to 2F and 45, and back. Ladder: over one square of
  water in the six screens the NES allows (read from its ROM).
- Lost Woods (61) and Lost Hills (1B) take their steps from the NES ROM. The exits east
  and west respectively always work.
- The recorder's whirlwind visits finished levels in turn: upward if Link last faced up
  or right, else downward. At the pond it first opens Level 7, on every visit until it is
  open.
- All of it is in bank $60, called from four hooks: a room is loaded (04:5D94), every
  frame (05:54AB), a square is broken (06:472A), the recorder ends (06:4D08). State is in
  $C580-$C58C, which is not saved. Our objects are interaction $15.
- `tools/check_secrets.py` opens every secret with its item, comes back, and goes in. It
  also tries each crossing, maze, the wind and what every item does, who comes for the bait,
  and what a saved game keeps.

## Caves

- The cave of overworld room R is room R of group 5, so each screen's cave has its
  own "item taken" flag, saved with the file. Dungeons can use the upper halves of
  groups 4 and 5.
- `caves.py` has one shared cave room, laid out from the tileset of Seasons' fairy
  cave, and a second with three stairs for the caves that lead to one another.
- `entrances(world)` gives each screen's cave, what hides it, the square of its mouth
  and where Link comes out. The warps of every cave exist from the start,
  so opening a secret only takes a door square on the map (see above).
- People and wares are the ids of Seasons characters who live in rooms this game cannot
  reach. Their code jumps to ours in bank $48, which looks up a script and a picture
  by subid. The scripts are built in `Cast`, in the game's own script language.
- Lines, wares and prices are read from the NES ROM. The items themselves come from
  `items.py`.
- Shops work like Seasons': look at a ware and press A. Prices are the game's own shop
  digits, drawn above the ware. Amounts the game has no code for replace unused ones.
- Taken gifts are remembered by the room flag; the door repair charge is too. The
  money game and the advice allow one pick a visit (bit 6 of `wInShop`).
- A difference from the NES: the money game does not turn over the other two rupees.
- The engine takes two doors side by side for one wide door. Link often comes out just
  right of a secret, so metatiles $E8 and $E7 are left out of that rule.
- `tools/check_caves.py` walks through every cave, tries one of each kind, and takes a bought
  key through a saved game to a level's door.

## Map screen

- `mapscreen.py` picks one tile of Seasons' own overworld map for each screen: the
  one that looks most like the screen when both are seen as 7x7 squares of water,
  grass, sand, dirt and rock. Woods, ponds, graves, desert and open level entrances
  have fixed tiles. Hidden entrances are not given away.
- The map is 16x8, so the rest of the screen is made from the frame of Seasons' map.
  The finished tilemap is in bank $4C and copied over the game's own in WRAM.
- Only the first palette of the map is changed, to give the brown woods their color.
- Rooms $00-$7F of any group show the overworld with the marker on that number, so a
  cave shows its own screen. Rooms $80 and up show the game's dungeon map.
- The number of a level that Link has been in flashes on its screen, by turns with what marks
  his own place: nine sprites over the map, whose own pictures stay. The visited flag of the
  room at the level's entrance decides, so saves from before have it too. One routine in bank
  $4C loads the sprites over some that only pop-ups used (from 02:5F30, with the screen off),
  one puts them up every frame (from 02:63FB, in place of the jewels). Both looks share them.
- Pop-ups and place names are turned off. `tools/check_map.py` tests the screen,
  `tools/check_labels.py` goes into all nine levels and reads their numbers off the picture.

## Title screen (`seasonal/title.py`)

- The NES title laid out again for 20x18 tiles: cliffs at the sides, a waterfall, a frame of
  vines, the name on a Triforce, the sword, the same words. The name (without "Oracle of
  Seasons"), the cliffs and the water are Seasons' tiles; vines, sword and letters
  are the NES's. The NES name is 18 tiles wide, so with it neither the frame nor
  the cliffs would fit.
- `compose()` draws the picture dot by dot, `pack()` makes tiles and palettes of it and
  fails if a square has more than four colours. Everything goes to bank $5B.
- The water is the waterfall of Seasons' own maps: four tiles (falling, foam at the foot, and
  the two halves of the edge) with a new picture every eight frames, read from where Seasons
  keeps its moving tiles. In the NES look it is the NES's: one tile redrawn a line lower
  every other frame, with foam and four waves that grow on their way down as sprites. The
  Triforce's colour runs through eight steps.
- Hooks in bank 3: the picture (4DBD), the sprites of every frame (4D8E), and the end of the
  intro (5241), which used to scroll up a tree to Seasons' name.

### The story before it

`seasonal/story.py`, bank $5C, in place of the ride of Seasons' intro (hook at 3:4E98).

- The place is Seasons' picture (graphics header $9B) without the rider, three rows of
  sky higher so that it fills the screen. The words are those of the later releases of
  the NES game, in the letters of the user's own ROM.
- There is one background and the picture has it, and ten sprites in a row are too few
  for a line of text. So the words are drawn into the sky: two lines each frame, all
  of them within four, and then everything is a dot higher. For each line the two rows of
  tiles it touches are put together in WRAM bank 4 and sent at the next vertical blank.
- White and black (the shadow) take two of the four colours of every square of sky, so the
  clouds have fewer than in Seasons. The two rows with hills have a mask, so that the words
  come up from behind them.
- `tools/check_title.py` boots with and without touching a button.

## Settings (`seasonal/options.py`)

- Four bytes at C4BC: look, sword, music, sound; and walk at C58F, for C4BB is the end of a
  pointer. 0 is always "as in Seasons". Seasons does not touch these bytes. The first four are stored after the last file (SRAM BFF0) with a mark and
  a sum, read right after the sound starts (hook at the call of initSound in bank 3), and hold
  for the title and all files.
- SETTINGS (`settings.py`) takes the place of the game link in the list of files, and of SECRETS
  on an empty file, in bank 2 at 4AE9 with the rest in bank $5D. Its letters are cut out of
  Seasons' signs.
- The thrust (`stab.py`) keeps Seasons' sword object and moves it straight out for 14 frames. There
  is no charging and no spin, and any sword shoots at full health.
- Walk is stored behind them with its complement, so what an older ROM has stored still counts.
- Four directions (`walk.py`): a filter where the game reads the player's buttons (05:4097). Of two
  that are held the last one pressed counts. What the game makes Link do by itself does not
  pass there. A boomerang still flies diagonally, as on the NES (06:4E3E, 06:4E60).
- A stored value this ROM cannot do (no Ages given, say) counts as 0.
- `build --settings look=nes,sword=stab` decides what a new cartridge starts with;
  `tools/check_options.py` tests keeping and spoiling.
- With the NES look, maps, collision and behaviour stay the same. Keep art separate from
  behaviour: same tile layout for either set, no graphics addresses buried in game logic.

## Music and sounds (`seasonal/music.py`)

`music.py` has the tables: which piece each of Seasons' sound numbers becomes with each
setting. Everything is read from the ROMs when building.

- **How a number is looked up.** `choose` (soundcode.py, bank $64) is called where the
  engine's playSound (39:4BEA) reads the number. SOUND=1 is looked at first, for effects and
  fanfares, then MUSIC. A number without an entry stays Seasons'. $FF (KEEP) means the piece of
  the room (CC62). A looping piece that already plays is not started again: so the title
  goes on where the story was, and a boss does not interrupt its level.
- **What is heard when two sounds meet.** The effects share a few channels, and a sound of less
  importance than the one that plays is dropped. In Seasons the sword's beam (60 frames), the
  beep of low health, a clink and a small thing taken outrank the blow that lands and the
  rupee. `_make_way` changes the numbers in Seasons' own lists: beam and beep give way to
  everything, and rupees have the second square channel, as on the NES, so that a blow in the
  same frame does not replace them. Fanfares and the secret's jingle still come first.
- **After a change of the settings** call `refresh`: `ld e,$64`, `ld hl,` its address,
  `call $008A`. The build gives the address as `ts.sound_labels["refresh"]`. It starts the
  music again if it is another piece now, and does nothing otherwise. Sounds need nothing.
- **Our kind of voice.** The engine's command $F1, unused in Seasons, now stands for: wait,
  volume, pitch, or a tone with all its registers (soundcode.py has the format). Jumps, the end,
  the volume of the music and borrowed channels are the engine's own. It takes less time in the
  interrupt than Seasons' music does.
- **NES** (`nessound.py`, `nesmusic.py`): a port of the NES driver gives volume, pitch and duty
  of every frame. Envelopes of the chip follow the volumes to within a step. The triangle is
  a waveform. Squares are a bit louder against it than on the NES, where they are weak.
  The recorded sounds get a new waveform out of the recording in every frame. As on the
  NES, caves are silent and bosses have the level's music (`bosses.py` then does not stop it).
- **Ages** (`agesmusic.py`): the same engine, so tracks are copied and their jumps moved. Most
  tracks are the same in both games; the table names only those that Seasons lacks.
- **Awakening** (`awakening.py`): a port of its engine, whose register writes become voices.
  Its channels can loop with different lengths, so every voice has its own jump. The ending
  starts at its first note, 20 s into the original track.
- Number $D6 is ours: the fanfare in the last level, $10 for everyone but the NES.
- Space: banks $64 (code, tables) to $70 (with all four ROMs), $71 free; 00:3FD8-3FFF; WRAM
  C085 (last music asked for) and C086 (our piece), which Seasons does not touch.
- `tools/check_sound.py` compares the built ROM with the NES driver in a 6502 emulator, and
  asks for a blow, a rupee and a heart while each longer sound plays. In
  `tools/soundlab.py`, hooks must sit on the first byte of an instruction: PyBoy puts a
  breakpoint there, and on an operand or a table that changes the program.

### Banks

$5D settings; $64-$71 music and sounds; $72-$7F NES scenery; $44-$47, $49-$4B, $4D-$4F, $51, $53,
$56, $57, $5A, $5E, $5F, $61-$63 NES sprites.

## Zelda 1's sprites (`seasonal/nessprites.py`, `seasonal/nespictures.py`)

With `look=nes` every sprite is the NES's. The NES's sprite table is 256 tiles, just the room
that Seasons gives to its objects' sheets ($8000-$8FFF), so all of it is in video memory at
once, one version for each level, and no sheet is loaded. Three things the table lacks lie in
the other bank: the small heart, the sword and the rod at a slant, turned from the upright
ones when the ROM is built, and what can be pushed, which the NES draws with tiles of the
background: rock, gravestone and block.

`nespictures.py` says which NES tiles stand for which frame of which object. Only pictures are
exchanged: the objects keep their code, timing and hit boxes. They name palettes by their NES
rows; the eight palettes are the level's four rows, Link's with the blue and the red ring, and
Ganon's two in level 9. The fourth row goes by the room, as on the NES: with the first monster
of a room in a level (Aquamentus, Dodongo, Digdogger, Gleeok, Ganon), and outdoors with the
stone that can be pushed there. A byte for each room (bank $44, page $45) says which set of
colours it has and how its Keese look. The palettes are loaded with the game's own, once more
when tiles are, as only then the new room's number is known after a warp, and at the end of a
scroll. An object the table does not know is
left out.

Crowded rooms leave no time for a test at every object, or the game with its own look gets
slower. So our pictures have addresses in a row of zeros in bank $15, which to the game are
pictures of no sprites. Only the way out for those was changed. To make room for the jump, two
equal ends of the drawing loop became one.

In the NES look that way would be slower than Seasons' own. But before it draws, the engine
writes a jump into memory ($C4B7) to what tells it each object's place on the screen. There we
put our own routine, which finds the place and draws, and tells the engine to skip the object.
While the screen scrolls the first way is used. A picture says at its start how all its
sprites get their palettes, so that this is found out only once.

The hooks, all of which ask `options.LOOK` first and else do what was there:

| Where | What |
|---|---|
| 00:25CB, 00:2772, 00:28CF, 07:49CA (`rst $20`) | which picture a frame has |
| 00:0E5F, 00:0E9C (00:3EDD) | drawing during a scroll |
| 00:0DBF (00:3FAD), and 00:3F33 | drawing otherwise |
| 00:0545 (00:3F64) | palettes |
| 00:0EE0 (00:3EF1), 00:0F28 (00:00E8) | no shadows and no grass around the feet |
| 06:450C (06:78B6) | Link's pose |
| 3F:4125, 3F:4307, 3F:445B (3F:714B), 02:512F (02:75BB) | tiles |
| 3F:4154 (3F:717B) | palettes after a scroll |

Code and pictures are in bank $44, tiles in $45, the zeros at $15:7B00. No memory is used. The straight swords for a
stab are frames 0, 2, 4 and 6 of item 05: up, right, down, left.
`tools/check_sprites.py` compares every sprite on the screen with the table in the ROM, and its
colours with those of the room. `tools/check_colours.py` runs the NES game in an emulator and
compares the colours of every kind of monster in every level with ours.

## Zelda 1's scenery and menus (`seasonal/neslook.py`)

With `look=nes` everything behind the sprites is the NES's: squares, walls, letters, frames,
title. Only what is loaded differs; maps, squares and what they do are the same, so the
setting can change at any time and counts from the next screen on.

- **Colours** are those of `nescolors.py`, here and for the sprites.
- **Loading.** The game has three loaders of numbered lists, for graphics (0:0602, 0:05B6) and
  palettes (0:04E8). All three first ask `HEADERS` (0:18A6-1921, in the place of the routine
  that drew letters, which moved to bank $7F). In the NES look it calls bank $72, which has
  lists of its own by number: one can replace the game's or come after it. A list whose
  original runs on into the next one must have the parts of that one too.
- **Rooms** (`nesrooms.py`, banks $73-$76, one for 128 rooms). A record has the room's graphics,
  its palettes and which drawing stands for which square. Seasons has one picture for a square;
  the NES's walls need several, so a second list goes by place. Bank 4 asks when it loads the
  table of squares (6CCF) and draws the room (6AE4) or a changed square (6B62, 6BB1, 6BC1),
  so bombed walls, burnt trees, pushed blocks and dry lakes come out right.
- Seasons' moving tiles are off there. So the fires in caves stand still, and water does,
  as on the NES.
- **Status bar, pause menu, files** (`nesmenus.py`). The game goes on drawing what changes, so
  digits, hearts and letters keep their numbers. The NES has no small letters: texts are in
  capitals; names keep small ones, Seasons' with thicker strokes.
- On the status bar Seasons changes the colours of a thing whose picture has a number below
  $86, so ours start there. An empty box clears its picture, or the last one would show
  through colour 0 of the frame. The boxes have thin lines because a bomb
  and its number leave no dot free between them.
- **Map** (`nesmap.py`): a screen is one tile of eight by eight dots, each the commonest colour of
  its part of the screen, and grey until Link has been there. The levels have the NES's own
  sheet with its squares for rooms.
- **Title, story, credits** (`nestitle.py`, banks $7D and $7E). The title is the NES's screen
  with empty columns, a row of the frame and the cliffs at the sides left out. The leaves
  and the middle of the sword, which passes before the Triforce, are sprites as on the NES.
  With them there are 40, all there can be, so waves below the screen are left out. The Triforce glows, and left alone the evening turns to night, both
  with the colours and times of the NES's program. title.py and story.py do the moving
  for either look. "The End" is ours, for the NES has no picture for it.
- Seasons' screen with the makers' names comes before the settings are read, and stays.
- Work memory: only the setting itself. $CEC0-$CEC7 is used while a square is drawn, as the
  game does.
- `tools/check_look.py` compares every square of the overworld and the floors of the levels
  with the NES, opens every door and secret and looks for tiles that are not the NES's, and
  walks through the menus in both looks to find what is still Seasons'.

## Sources

Table addresses and formats come from
[zelda1-disassembly](https://github.com/aldonunez/zelda1-disassembly); engine
notes come from [oracles-disasm](https://github.com/Stewmath/oracles-disasm).
