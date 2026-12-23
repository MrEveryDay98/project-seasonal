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

`oracles-disasm` has code for nearly the whole NES cast. No files were found
for Patra or Lanmola, which will need writing.

## Quest 2 numbering

Quest 2 keeps some dungeons in swapped slots (slot 2 is shown as Level 3, and
so on). Cave indexes refer to slots; use `level_number` for display.

## Next

1. Map NES squares to Seasons tiles and collisions.
2. Insert the start screen and its neighbours into Seasons and walk around.
3. Sword cave, then the route to Level 1, then Level 1 through Aquamentus.

## Sources

Table addresses and formats come from
[zelda1-disassembly](https://github.com/aldonunez/zelda1-disassembly); engine
notes come from [oracles-disasm](https://github.com/Stewmath/oracles-disasm).
