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

## Dungeons

NES floors are 12x7. Inside a 15x11 room with one-square walls there is a 13x9
space, so one column and two rows are spare. How to fill them is undecided.

## Enemies

On the overworld (`seasonal/enemies.py`) the NES decides which monsters a screen
has and how many. Each becomes its Seasons counterpart with Seasons' own
behaviour, health and drops, placed on a random open square.

- Zoras come up in any screen the NES gives a river Zora. Water has one of the
  engine's water ids for this.
- Every statue is a sleeping Armos, and pushing any gravestone wakes a Ghini.
  Beating the Ghini that was there from the start beats the rest too.
- Leevers only searched the area of a small room; they now use the whole screen.
- Boulders are an extra kind of Seasons' boulder part that bounces down the screen
  and starts again at the top. Its code is in the tail of bank $10.
- The pond fairies are Seasons' great fairy.
- Not carried over: on 20 NES screens monsters walk in from the edges one by one.
  Here they are on the screen when it loads, as Seasons does it.

### In the levels (`seasonal/foes.py`)

`DUNGEON_KINDS` maps NES monster numbers to enemies; `objects()` makes a room's object
list. Ordinary monsters are Seasons' own, with its health and drops. Exceptions: the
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

Our sheets, one for each of Zelda, the fires, Patra and Lanmola, are in bank $1A from
$70E0, their pictures in bank $12 from $7C7F, their animations in bank $0C from $7EA0.

`tools/check_foes.py` goes to a real room for each kind, lets it hurt Link, beats it
with the real weapons and checks what is left.

## Quest 2 numbering

Quest 2 keeps some dungeons in swapped slots (slot 2 is shown as Level 3, and
so on). Cave indexes refer to slots; use `level_number` for display.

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
  solid. The raft docks and the Lost Hills stairs down are shut until those work.
- The wall under the ladder at the top of 1F is false, as on the NES.
- Every cliff face is one square tall, so the rim always follows the foot. Uneven
  heights, or faces at different depths drawn as one band, break the perspective.
- NES trees are paired into Seasons' large round trees where a 2x2 block fits;
  the rest use the one-tile tree.
- Level entrances use Syrup's hut where the NES had a tree, and the Snake's Remains
  door elsewhere, fitted into three squares with ordinary cliff edges. Statues are Tarm Ruins totems; Armos are Seasons' Armos.
- Secrets are shown, not hidden: burnable trees are brown and never part of a big
  tree, and bombable walls use Seasons' own cracked wall. Both stay solid until
  fire and bombs work.
- Decor breaks up barren ground. Grass and pale patches are only looks. Cacti and
  skulls are solid squares the NES does not have, so they only stand where all
  eight squares around them are open and can never block a route.
- Water and trees are plain walls for now, so the flippers, raft and candle will
  need them changed.

## Caves

- The cave of overworld room R is room R of group 5, so each screen's cave has its
  own "item taken" flag, saved with the file. Dungeons can use the upper halves of
  groups 4 and 5.
- `caves.py` has one shared cave room, laid out from the tileset of Seasons' fairy
  cave, and a second with three stairs for the caves that lead to one another.
- `entrances(world)` gives each screen's cave, what hides it, the square of its mouth
  and where Link comes out. The warps of every first-quest cave exist from the start,
  so opening a secret only takes a door square ($E8) on the map. Nothing does that
  yet: only the mouths in plain view (metatiles in `DOORS`) are open.
- People and wares are the ids of Seasons characters who live in rooms this game cannot
  reach. Their code jumps to ours in bank $48, which looks up a script and a picture
  by subid. The scripts are built in `Cast`, in the game's own script language.
- Lines, wares and prices are read from the NES ROM. The items themselves come from
  `items.py`; until it has an `install`, `Cast._stand_ins` makes plain treasure
  objects, some with pictures that do not fit.
- Shops work like Seasons': look at a ware and press A. Prices are the game's own shop
  digits, drawn above the ware. Amounts the game has no code for replace unused ones.
- Taken gifts are remembered by the room flag; the door repair charge is too. The
  money game and the advice allow one pick a visit (bit 6 of `wInShop`).
- Differences from the NES: keys are not sold, because a key belongs to one level in
  this engine. The money game does not turn over the other two rupees.
- The engine takes two doors side by side for one wide door. Link often comes out just
  right of a secret, so metatile $E8 is left out of that rule.
- `tools/check_caves.py` walks through every cave and tries one of each kind.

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
- Pop-ups and place names are turned off. `tools/check_map.py` tests the screen.

## Next

1. Items, and opening the secrets that hide caves.

### Later, once the whole game works

- An option on the main menu to play with the NES game's own graphics only: Link,
  monsters, items and all scenery (overworld, caves, dungeons), read from the
  user's NES ROM at build time. The maps, collision and behaviour stay the same. It is a choice in the running game, so
  both sets of graphics must be in the ROM. New code should therefore keep art
  separate from behaviour: same tile layout for either set, no graphics addresses
  buried in game logic.

## Sources

Table addresses and formats come from
[zelda1-disassembly](https://github.com/aldonunez/zelda1-disassembly); engine
notes come from [oracles-disasm](https://github.com/Stewmath/oracles-disasm).
