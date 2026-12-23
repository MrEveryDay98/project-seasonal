"""Dungeon monsters: a Seasons version of every creature in the NES dungeons.

`DUNGEON_KINDS` is the one table to use. `objects(monsters)` turns the monster
list of an NES dungeon room into entries of a Seasons object list; it works in
any large room. Bosses are entered once, whatever the NES count says.

Every boss counts as one enemy (Digdogger as one per small one it leaves), the
rest as one each, except those that cannot be killed (bubbles, blade traps).
A boss waits until the doors are shut (wcc93 = 0), keeps the room's own music,
marks itself killed like any monster and leaves nothing else behind.
"""
from typing import NamedTuple


class Kind(NamedTuple):
    name: str
    id: int
    subid: int
    at: tuple = ()          # (y, x) of each one; none: the game finds open squares
    counts: bool = True     # must be killed for the room to be cleared


MIDDLE = ((0x58, 0x78),)
CORNERS = ((0x28, 0x28), (0x88, 0x28), (0x28, 0xC8), (0x88, 0xC8))
SIDES = ((0x58, 0x48), (0x58, 0xA8))
# The guards stand where the NES has them, one square nearer to each other than its room is wide
FIRES = ((0x80, 0x60), (0x68, 0x68), (0x68, 0x88), (0x80, 0x90))

FLAG_ALWAYS, FLAG_UNCOUNTED = 1, 2      # bits of a placed enemy's first byte
WALLMASTER, STATUE = 0x28, 0x50

DUNGEON_KINDS = {
    0x05: Kind("blue Goriya", 0x0A, 1),
    0x06: Kind("red Goriya", 0x0A, 0),
    0x0B: Kind("red Darknut", 0x48, 0),
    0x0C: Kind("blue Darknut", 0x48, 1),
    0x12: Kind("Vire", 0x75, 0),
    0x13: Kind("Zol", 0x34, 1),                 # a cut makes two Gels of it
    0x14: Kind("Gel", 0x43, 0),
    0x15: Kind("Gel", 0x43, 0),
    0x16: Kind("Pols Voice", 0x23, 0),
    0x17: Kind("Like Like", 0x24, 0),
    0x1B: Kind("Keese", 0x32, 0),
    0x1C: Kind("Keese", 0x32, 0),
    0x1D: Kind("Keese", 0x32, 0),
    0x23: Kind("blue Wizzrobe", 0x40, 2),
    0x24: Kind("red Wizzrobe", 0x40, 1),
    0x27: Kind("Wallmaster", WALLMASTER, 0),    # one entry; Y is how many come
    0x28: Kind("Rope", 0x10, 0),
    0x2A: Kind("Stalfos", 0x31, 0),
    0x2B: Kind("Bubble", 0x15, 0, counts=False),
    0x2C: Kind("Bubble", 0x15, 0, counts=False),
    0x2D: Kind("Bubble", 0x15, 0, counts=False),
    0x30: Kind("Gibdo", 0x12, 0),
    0x31: Kind("Dodongo", 0x79, 0),             # a room of three
    0x32: Kind("Dodongo", 0x79, 0),
    0x33: Kind("blue Gohma", 0x7B, 0x11),       # three arrows
    0x34: Kind("red Gohma", 0x7B, 0x10),        # one arrow
    0x37: Kind("Zelda", 0x76, 0, ((0x58, 0x78),), counts=False),
    0x38: Kind("Digdogger", 0x7C, 3, MIDDLE),   # subid: small ones it splits into
    0x39: Kind("Digdogger", 0x7C, 1, MIDDLE),
    0x3A: Kind("red Lanmola", 0x71, 0, ((0x58, 0x48), (0x58, 0xA8))),
    0x3B: Kind("blue Lanmola", 0x71, 1, ((0x58, 0x48), (0x58, 0xA8))),
    0x3C: Kind("Manhandla", 0x7D, 0, MIDDLE),
    0x3D: Kind("Aquamentus", 0x78, 0, ((0x50, 0xB0),)),
    0x3E: Kind("Ganon", 0x04, 0, MIDDLE),
    0x3F: Kind("guard fire", 0x77, 0, FIRES),   # the sword puts it out
    0x40: Kind("standing fire", 0x77, 1, counts=False),
    0x41: Kind("Moldorm", 0x4F, 0, ((0x48, 0x58), (0x68, 0x98))),
    0x42: Kind("Gleeok", 0x06, 0x11, ((0x30, 0x78),)),    # subid: $10 + heads
    0x43: Kind("Gleeok", 0x06, 0x12, ((0x30, 0x78),)),
    0x44: Kind("Gleeok", 0x06, 0x13, ((0x30, 0x78),)),
    0x45: Kind("Gleeok", 0x06, 0x14, ((0x30, 0x78),)),
    0x47: Kind("Patra", 0x72, 0, MIDDLE),
    0x48: Kind("Patra", 0x72, 1, MIDDLE),
    0x49: Kind("blade traps", 0x0E, 1, CORNERS + SIDES, counts=False),
    0x4A: Kind("blade traps", 0x0E, 1, CORNERS, counts=False),
}
ZELDA, GUARD_FIRE = 0x37, 0x3F


def objects(monsters):
    """Object list entries (no end mark) for a room's NES monster numbers.

    Numbers that are not in the table (0, the rupee room, the hungry Goriya,
    the people) are left to the caller.
    """
    out = bytearray()
    for number in dict.fromkeys(monsters):          # each once, in order
        kind = DUNGEON_KINDS.get(number)
        if kind is None:
            continue
        n = monsters.count(number)
        places = kind.at
        flags = 0 if kind.counts else FLAG_ALWAYS | FLAG_UNCOUNTED
        if number == 0x31:
            places = ((0x38, 0x48), (0x58, 0x78), (0x78, 0xA8))[:n]
        if kind.id == WALLMASTER:
            out += bytes([0xF7, 0, WALLMASTER, 0, n, 0])
        elif number == ZELDA:
            out += bytes([0xF7, flags, kind.id, kind.subid, *places[0]])
            out += b"".join(objects([GUARD_FIRE])[i:i + 6] for i in range(0, 24, 6))
        elif places:
            for y, x in places:
                out += bytes([0xF7, flags, kind.id, kind.subid, y, x])
        else:
            out += bytes([0xF6, n << 5 | flags, kind.id, kind.subid])
    return bytes(out)


def statues(tile):
    """One object that makes every statue drawn with metatile `tile` spit fireballs."""
    return bytes([0xF7, FLAG_ALWAYS | FLAG_UNCOUNTED, STATUE, 0, tile, 0])
