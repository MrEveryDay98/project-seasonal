"""What everything looks like with Zelda 1's own sprites: which NES tiles make up the
picture of each creature, item, person and pose, frame by frame of the game's animations.

Tile numbers are those of the NES's sprite table, palettes its four rows: 0 Link's, 1 blue,
2 red, 3 the level's. Nothing here is a picture; the tiles come from the user's ROM. How
the pictures get to the screen is in nessprites.py.
"""
from typing import NamedTuple

LINK, BLUE, RED, LEVEL = range(4)
OWN = 0x10                      # whatever palette the game gives the creature: blue or red
X, Y = 0x20, 0x40               # flips
EXTRA = 0x08                    # a tile of ours, see `EXTRAS`
CYCLE, BLINK, ROOM = 1, 2, 4    # a new row every frame; blue and red by turns; the room's
UP, RIGHT, DOWN, LEFT = range(4)

# Tiles that are not in the NES's sprite table, by their slot: the small heart, which the NES
# takes from the background's, and a sword and a rod at a slant for the middle of a swing
HEART, SLANTED_SWORD, SLANTED_ROD = 0x00, 0x02, 0x06
# and what can be pushed, also from the background's tiles: a rock, a gravestone, a block
ROCK, GRAVESTONE, BLOCK = 0x0A, 0x0E, 0x12
PUSHED = 0xC8, 0xBC, 0xB0       # their first tiles there


class Sprite(NamedTuple):
    x: int                      # top left corner, from the object's middle
    y: int
    tile: int
    look: int                   # palette, OWN, EXTRA, flips


class Picture(NamedTuple):
    sprites: tuple
    mode: int = 0


class Timed(NamedTuple):
    """`later` while any of the bits `mask` of the frame counter is set."""
    mask: int
    later: object
    first: object


class If(NamedTuple):
    """`then` if the byte at `where` is `value`. Below $100 it is one of the object's own."""
    where: int
    value: int
    then: object
    other: object


KEEP = "keep"                   # leave the picture that is there
NOTHING = Picture(())


class Subids(dict):
    """Frames by the object's subid. `None` is for all others."""


def one(tile, look=0, x=-4, y=-8, mode=0):
    """8 dots wide."""
    return Picture((Sprite(x, y, tile, look),), mode)


def pair(tile, look=0, x=-8, y=-8, mode=0, right=None):
    """Two halves; turned over as a whole if the look says so."""
    halves = tile, tile + 2 if right is None else right
    if look & X:
        halves = halves[::-1]
    return Picture((Sprite(x, y, halves[0], look), Sprite(x + 8, y, halves[1], look)), mode)


def both(tile, look=0, x=-8, y=-8, mode=0, apart=8):
    """A half and its mirror image."""
    return Picture((Sprite(x, y, tile, look), Sprite(x + apart, y, tile, look ^ X)), mode)


def join(*pictures, mode=0):
    return Picture(tuple(s for p in pictures for s in p.sprites), mode)


def mirror(p):
    return Picture(tuple(s._replace(x=-8 - s.x, look=s.look ^ X) for s in p.sprites), p.mode)


def swaying(tile, look, mask=8):
    """The NES makes one picture do for two steps by turning it over."""
    return Timed(mask, pair(tile, look | X), pair(tile, look))


# -- effects -------------------------------------------------------------------

THICK, THIN, WISPS = 0x70, 0x72, 0x74
CLOUDS = ((0, 0), (-7, -13), (14, 0), (7, 14)), ((0, 0), (7, -13), (-13, 0), (-7, 14))


def cloud(tile):
    return both(tile, BLUE)


def blast(tile):
    """A bomb's cloud: four, of which three change places every frame."""
    first, later = (join(*(both(tile, BLUE, x - 8, y - 8) for x, y in at)) for at in CLOUDS)
    return Timed(1, later, first)


def spray(d):
    """What is left of a sword's beam: four sparks that fly apart."""
    return join(*(one(0x3C, x | y, dx - 4, dy - 8) for dx, dy, x, y in (
        (-d, -d, 0, 0), (d, -d, X, 0), (-d, d, 0, Y), (d, d, X, Y))), mode=CYCLE)


BIG_SPARK, SMALL_SPARK = both(0x64, BLUE, apart=7), both(0x62, BLUE, apart=7)
FLAME = Timed(4, pair(0x5C, RED | X), pair(0x5C, RED))
FIREBALL = one(0x44, mode=CYCLE)
FAIRY = Timed(4, one(0x52, RED), one(0x50, RED))


def beam(up, across, mode=CYCLE, looks=(LINK, LINK)):
    """Something that flies up, right, down or left."""
    a, b = looks
    return [up(a), pair(across, b, mode=mode), up(a | Y), pair(across, b | X, mode=mode)]


SWORD_BEAM = beam(lambda look: one(0x20, look, mode=CYCLE), 0x82)
MAGIC = beam(lambda look: both(0x7A, look, mode=CYCLE), 0x7C)


def arrows(row):
    return beam(lambda look: one(0x28, look), 0x86, 0, (row, row))


SPIN = [(0x36, 0), (0x3A, 0), (0x36, X), (0x3A, X | Y)]


# -- Link ----------------------------------------------------------------------

def _walks(shield):
    """Both steps of each direction, 0 without the magical shield, 1 with it."""
    front = (0x02, 0x06) if not shield else (0x80, 0x54)
    side = [pair(a, right=b) for a, b in ((0x00, front[0]), (0x04, front[1]))]
    left = [mirror(p) for p in side]
    face = 0x58 if not shield else 0x60
    other = 0x5A if not shield else 0x60
    down = [Picture((Sprite(-8, -8, face, 0), Sprite(0, -8, 0x0A, 0))),
            Picture((Sprite(-8, -8, other, 0), Sprite(0, -8, 0x08, X)))]
    up = [pair(0x0C), pair(0x0C, X)]
    return [up, side, down, left]


ACTS = [pair(0x18), pair(0x10), pair(0x14), pair(0x10, X)]
ONE_HAND = Picture((Sprite(-8, -8, 0x78, 0), Sprite(0, -8, 0x08, X)))
TWO_HANDS = both(0x78)


def link():
    """(frame -> pose, poses with the small shield, poses with the magical one)"""
    small, magic = ([p for d in _walks(s) for p in d] for s in (0, 1))
    rest = ACTS + [ONE_HAND, TWO_HANDS, SMALL_SPARK]
    walk, act, one_hand, two_hands, spark = 0, 8, 12, 13, 14
    frames = [walk + 2 * DOWN] * 0xF8
    for d in range(4):
        for first in (0x00, 0x1C):
            frames[first + d] = walk + 2 * d
        frames[0x18 + d] = act + d
        for first in range(0x54, 0xF8, 4):
            frames[first + d] = walk + 2 * d + (first >= 0x80)
        for first in (0x78, 0xA4, *range(0xAC, 0xC8, 4), 0xF0, 0xF4):
            frames[first + d] = act + d
    frames[0x04] = spark
    frames[0x05] = frames[0x07] = one_hand
    frames[0x06] = two_hands
    for f in range(8):                      # whirled about: eight directions
        frames[0x10 + f] = walk + 2 * (f // 2)
    return frames, small + rest, magic + rest


# -- Link's things -------------------------------------------------------------

SWORD_LEVEL, BOOMERANG_LEVEL = 0xC6AC, 0xC6B1
DUNGEON, ROOM_NUMBER = 0xCC55, 0xCC4C


def by_level(where, make, rows):
    """`make(row)` for the first, second, ... kind Link has of something."""
    out = make(rows[0])
    for i, row in enumerate(rows[1:], 2):
        out = If(where, i, make(row), out)
    return out


def swing(up, across, slanted, row):
    """Up, and on clockwise in eight steps."""
    def slant(turned):
        return Picture(tuple(s._replace(look=s.look | EXTRA) for s in pair(slanted, row | turned).sprites))
    return [one(up, row), slant(0), pair(across, row), Picture(tuple(
                s for s in slant(Y).sprites)),
            one(up, row | Y), slant(X | Y), pair(across, row | X), slant(X)]


SWINGS = [swing(0x20, 0x82, SLANTED_SWORD, row) for row in (LINK, BLUE, RED)]

ITEMS = {
    0x03: [one(0x34, BLUE)] * 2 + [blast(THICK)] * 2 + [blast(THIN)] * 2 + [blast(WISPS)] * 2,
    0x05: [If(SWORD_LEVEL, 3, red, If(SWORD_LEVEL, 2, blue, green)) for green, blue, red in zip(*SWINGS)],
    0x06: [by_level(BOOMERANG_LEVEL, lambda row, t=t, f=f: one(t, row | f), (LINK, BLUE)) for t, f in SPIN],
    0x07: swing(0x4A, 0x8A, SLANTED_ROD, BLUE),
    0x14: [one(0x22, RED)],
    0x20: [FLAME] * 8,
    0x27: SWORD_BEAM,
    0x28: [If(0x1B, 1, silver, wood) for silver, wood in zip(arrows(BLUE), arrows(LINK))],
}

RUPEE, FIVE = one(0x32, mode=BLINK), one(0x32, BLUE)
TRIFORCE, POWER = both(0x6E, mode=BLINK), pair(0xF2, mode=BLINK)
SMALL_HEART = one(HEART, EXTRA, mode=BLINK, y=-4)
MAP, COMPASS, LETTER, KEY = one(0x4C, RED), both(0x6A, RED, apart=7), one(0x4C, BLUE), one(0x2E, RED)

# By the numbers items.py shows them with, subids of interaction $60
TREASURES = {
    0x05: one(0x34, BLUE), 0x10: one(0x20, LINK), 0x11: one(0x20, BLUE), 0x12: one(0x48, RED),
    0x14: one(0x56, LINK), 0x19: one(0x4E, RED), 0x1C: one(0x36, LINK), 0x1D: one(0x36, BLUE),
    0x1E: one(0x4A, BLUE), 0x26: LETTER, 0x28: RUPEE, 0x29: FIVE, 0x2A: RUPEE, 0x2B: RUPEE,
    0x2C: RUPEE, 0x2D: RUPEE, 0x3B: both(0x68, RED, apart=7), 0x40: MAP, 0x41: COMPASS, 0x42: KEY,
    0x46: one(0x2C, RED), 0x48: one(0x26, BLUE), 0x49: one(0x26, RED), 0x4A: one(0x2A, LINK),
    0x4B: one(0x28, LINK), 0x4C: one(0x28, BLUE), 0x4D: both(0x6C, LINK), 0x4E: both(0x76, LINK),
    0x4F: one(0x46, BLUE), 0x50: one(0x46, RED), 0x51: TRIFORCE, 0x52: one(0x24, RED),
    0x6A: pair(0xEA, RED), 0x6B: POWER, 0x6C: one(0x40, RED), 0x6D: one(0x40, BLUE), 0x6E: SMALL_HEART,
    0x70: one(0x42, RED), 0x76: one(0x22, RED),
}


# -- monsters ------------------------------------------------------------------

def turning(up, right, down, left=None):
    """Two steps for each direction, in the order the game has them."""
    left = left or [mirror(p) for p in right]
    return [*up, *right, *down, *left]


def steps(tile, look=OWN):
    """Two steps out of one picture."""
    return [pair(tile, look), pair(tile, look | X)]


def quads(images, look):
    """Ganon: four pictures of 16x16, the right ones turned over."""
    return join(*(pair(t, look | (X if i & 1 else 0), 16 * (i & 1) - 16, 16 * (i // 2) - 16)
                  for i, t in enumerate(images)))


GANON_BLUE, GANON_BROWN = 6, 7              # palettes that only his room has


def ganon(*images):
    return If(0x1B, 6, quads(images, GANON_BROWN), quads(images, GANON_BLUE))


def three_by_two(tiles):
    """Aquamentus and Gleeok's body."""
    return join(*(one(t, LEVEL, 8 * (i % 3) - 12, 16 * (i // 3) - 16) for i, t in enumerate(tiles)))


GLEEOK = [three_by_two(t) for t in ((0xC0, 0xC4, 0xC8, 0xC2, 0xC6, 0xCA), (0xCC, 0xC4, 0xCE, 0xC2, 0xC6, 0xD0),
                                    (0xD2, 0xD6, 0xD8, 0xD4, 0xC6, 0xD0))]
GLEEOK_BODY = Timed(0x10, GLEEOK[1], Timed(0x20, GLEEOK[2], GLEEOK[0]))
LOOSE = 11                                  # the state of a head that has come off
GLEEOK_HEAD = If(0x04, LOOSE, Timed(1, both(0xEE, RED), both(0xDE, RED)), one(0xDC, LEVEL))

AQUAMENTUS = {mouth: Timed(0x10, *(three_by_two((mouth, 0xC4, 0xC8, *rest)) for rest in (
    (0xC2, 0xC6, 0xCA), (0xCE, 0xD0, 0xD2)))) for mouth in (0xC0, 0xCC)}


def dodongo():
    def side(left, right, flip=0):
        return join(pair(left, LEVEL | flip, -16, -6), pair(right, LEVEL | flip, 0, -6))
    walk = [side(0xDC, 0xE0), side(0xE4, 0xE8)]
    back = [side(0xE0, 0xDC, X), side(0xE8, 0xE4, X)]
    full, full_back = side(0xEC, 0xF0), side(0xF0, 0xEC, X)
    down, up = steps(0xF4, LEVEL), steps(0xFA, LEVEL)
    fat_down, fat_up = both(0xF8, LEVEL), both(0xFE, LEVEL)
    out = []
    for (a, b), fat in ((walk, full), (back, full_back), (down, fat_down), (up, fat_up)):
        out += [a, b, a, b, fat]
    return out


def gohma(eye):
    """The eye, and legs that change sides."""
    legs = [join(eye, pair(a, OWN | f, -24), pair(b, OWN | f, 8)) for a, b, f in (
        (0xF0, 0xF8, 0), (0xF8, 0xF0, X))]
    return Timed(0x10, legs[1], legs[0])


def gohmas():
    seen, shut = both(0xFC, OWN), [both(0xF4, OWN), both(0xF6, OWN)]
    shut = Timed(8, gohma(shut[1]), gohma(shut[0]))
    return [shut, *[gohma(seen)] * 3, *[shut] * 4]


def manhandla():
    """The four heads stand around a heart in the middle; in Seasons at its corners."""
    core = both(0xEC, BLUE, y=-16)
    up, side = [0xE8, 0xEA], [0xE0, 0xE4]
    places = {6: [both(t, BLUE, 2, -16) for t in up],
              3: [pair(t, BLUE | X, -2, 0) for t in side],
              4: [both(t, BLUE | Y, -19, 0) for t in up],
              5: [pair(t, BLUE, -13, -16) for t in side]}
    heads = {sub: Timed(8, p[1], p[0]) for sub, p in places.items()}
    return Subids({**{sub: [h] * 24 for sub, h in heads.items()}, None: [core] * 24})


def moblin(look):
    return turning(steps(0xFC, look), [pair(0xF0, look), pair(0xF4, look)], steps(0xF8, look))


ZOL = [both(0xA8, LEVEL), both(0xAA, LEVEL)]
GEL = Timed(2, one(0x94, LEVEL), one(0x92, LEVEL))


def hop(x, y):
    return Timed(2, one(0x94, LEVEL, x - 4, y - 8), one(0x92, LEVEL, x - 4, y - 8))


def wizzrobe(tile, make, look=OWN):
    return Timed(4, make(tile[1], look), make(tile[0], look))


SIDE, BACK = (0xB4, 0xB8), (0xBC, 0xBE)
LIKE_LIKE = [both(t, RED) for t in (0xA6, 0xA4, 0xA2, 0xA4, 0xA6)]

def rope(mode=0):
    return [pair(0xA0, RED | X, mode=mode), pair(0xA4, RED | X, mode=mode),
            pair(0xA0, RED, mode=mode), pair(0xA4, RED, mode=mode)]


ENEMIES = {
    0x04: [ganon(0xC0, 0xC4, 0xC8, 0xCC)] * 9 + [ganon(0xC0, 0xC4, 0xC8, 0xCC), ganon(0xD0, 0xD0, 0xD4, 0xD4)]
          + [ganon(0xE0, 0xE0, 0xE4, 0xE4)] * 12,
    0x06: Subids({0xC0: [one(0xDA, LEVEL)] * 9, **{0x80 + n: [GLEEOK_HEAD] * 9 for n in range(4)},
                  None: [GLEEOK_BODY] * 9}),
    0x08: [both(0xBC, LEVEL), both(0xBE, LEVEL), both(0xEC, LEVEL), both(0xEC, LEVEL)],
    0x09: turning([both(0xB0, OWN | Y), both(0xB2, OWN | Y)], [pair(0xB4, OWN | X), pair(0xB8, OWN | X)],
                  [both(0xB0, OWN), both(0xB2, OWN)]),
    0x0A: turning(steps(0xB4), [pair(0xB8, OWN), pair(0xBC, OWN)], steps(0xB0)),
    0x0B: [Timed(8, both(0xBE, RED), both(0xBC, RED)), both(0xC0, OWN), both(0xC2, OWN), both(0xC4, OWN)],
    0x0C: Subids({1: moblin(LEVEL), None: moblin(RED)}),        # the other one is nearly black
    0x0D: turning(steps(0xDA), [pair(0xCE, OWN), pair(0xD2, OWN)], steps(0xD6))
          + [pair(0xCE, OWN), pair(0xCE, OWN | X)],
    0x0E: [both(0x96, BLUE)] * 2,
    0x10: rope(),
    0x12: steps(0xA4, BLUE),
    0x15: Subids({1: [pair(0x8E, BLUE), pair(0x8E, BLUE | X)], 2: [pair(0x8E, RED), pair(0x8E, RED | X)],
                  None: [pair(0x8E, mode=CYCLE), pair(0x8E, X, mode=CYCLE)]}),
    0x17: [pair(0xE0, BLUE)] * 2 + [pair(0xE0, BLUE | X)] * 2,
    0x1D: [pair(0xA0, RED), pair(0xA4, RED)],
    0x23: [both(0xA0, LINK), both(0xA2, LINK)],
    0x24: LIKE_LIKE,
    0x28: [pair(0xAC, BLUE), pair(0xAC, BLUE, right=0x9E)],
    0x30: Subids({1: [both(0xCA, BLUE), both(0xCC, BLUE)], None: [both(0xCA, RED), both(0xCC, RED)]}),
    0x31: steps(0xA8, RED),
    0x32: [both(0x9A, mode=ROOM), both(0x9C, mode=ROOM)],
    0x34: [ZOL[1], ZOL[0], ZOL[0], ZOL[0], ZOL[1]],
    0x38: [FAIRY] * 2,
    0x3E: [both(0xC6, RED), both(0xC8, RED)],
    0x40: [wizzrobe(BACK, both), wizzrobe(BACK, both), wizzrobe(SIDE, pair), wizzrobe(SIDE, pair),
           wizzrobe(SIDE, pair, OWN | X)],
    0x43: [GEL, GEL, GEL, hop(-3, -3), hop(3, 3), hop(3, -3), hop(-3, 3)],
    0x48: turning(steps(0xB4), [pair(0xB8, OWN), pair(0xBC, OWN)], [pair(0xAC, OWN), pair(0xB0, OWN)]),
    0x4F: [one(0x44, RED)] * 10,
    0x50: [NOTHING],            # what spits from a statue
    0x71: [one(0x9E, OWN)] * 4 + [one(0xA0, OWN)],
    0x72: [pair(0xF8, BLUE), Timed(2, one(0xFE, RED), one(0xFC, RED))],
    0x75: [both(0xAC, BLUE), both(0xAE, BLUE)],
    0x76: [both(0xF6, LINK)] * 2,
    0x77: [swaying(0x5C, RED)] * 6,
    0x78: Subids({3: [NOTHING] * 13, None: [AQUAMENTUS[0xCC]] * 3 + [AQUAMENTUS[0xC0]] + [AQUAMENTUS[0xCC]] * 9}),
    0x79: dodongo(),
    0x7B: gohmas(),
    0x7C: [NOTHING] * 4 + [Timed(8, both(0xDA, LEVEL), both(0xD8, LEVEL))] * 4,
    0x7D: manhandla(),
}


def digdogger():
    """His lower half is the upper one upside down. The small one that he becomes sits in the
    middle, and as the NES has it, half of it shows in every other frame."""
    body = join(*(pair(0xD4, LEVEL | x | y, -16 if not x else 0, -16 if not y else 0)
                  for y in (0, Y) for x in (0, X)))
    def inside(tile):
        return Timed(1, join(one(tile, LEVEL | X, x=0), body), join(one(tile, LEVEL, x=-8), body))
    return [Timed(4, inside(0xDA), inside(0xD8))] * 4


ENEMIES[0x7C][:4] = digdogger()

PARTS = {
    0x06: [NOTHING],            # the torches, which are part of the room
    0x07: [NOTHING] * 4,        # shadows, which the NES does not have
    0x08: [NOTHING],            # something that watches the light in a room
    0x1D: [NOTHING] * 4,        # a sword of its own: the NES's Darknuts have it in the picture
    0x01: Subids({0: [FAIRY] * 2, 1: [SMALL_HEART] * 2, 2: [RUPEE] * 2, 3: [FIVE] * 2, 4: [one(0x34, BLUE)] * 2,
                  None: [RUPEE] * 2}),
    0x02: [SMALL_SPARK] * 2 + [BIG_SPARK] * 2 + [SMALL_SPARK] * 2 + [NOTHING],
    0x04: [blast(THICK)] * 6 + [blast(THIN)] * 4 + [blast(WISPS)] * 3,
    0x18: [one(0x9E, LINK)],
    0x1A: arrows(RED),
    0x1B: SWORD_BEAM,
    0x1C: [Timed(8, Timed(4, *SWORD_BEAM[:2]), Timed(4, *SWORD_BEAM[2:]))] * 2,     # turning as a bone does
    0x1F: MAGIC,
    0x21: [one(t, f) for t, f in SPIN],
    0x31: [FIREBALL] * 2,
    0x40: [FIREBALL],
    0x41: [FIREBALL] * 4,
    0x48: [Timed(8, pair(0xE8, RED), pair(0x90, RED))] * 5,
}

# -- people and the rest -------------------------------------------------------

OLD_MAN, OLD_WOMAN, MERCHANT, MOBLIN = both(0x98, RED), both(0x9A, RED), both(0x9C, LINK), pair(0xF8, RED)

STONE = pair(GRAVESTONE, LEVEL | EXTRA)     # the game's two graveyards that have a loose one
INTERACTIONS = {
    0x03: [cloud(WISPS)] * 3,
    0x04: [cloud(THIN)] * 5 + [cloud(WISPS)] * 5,
    0x05: [cloud(THICK), cloud(THIN), cloud(WISPS)],
    0x06: [cloud(THIN), cloud(WISPS), cloud(WISPS), cloud(WISPS)],
    0x07: [spray(3), spray(8)],
    0x0F: [NOTHING] * 3,        # something falling down a hole, which the NES does not have
    0x14: [If(DUNGEON, 0xFF, If(ROOM_NUMBER, 0x20, STONE, If(ROOM_NUMBER, 0x21, STONE, pair(ROCK, LEVEL | EXTRA))),
              pair(BLOCK, LEVEL | EXTRA))] * 2,
    0x15: Subids({0: [both(0x6C, LINK)], 1: [both(0x76, LINK)],
                  None: [pair(0x94, mode=CYCLE), pair(0x94, X, mode=CYCLE)]}),
    0x17: [KEY],
    0x43: [OLD_WOMAN] * 8,      # who sells medicine
    0x46: [MERCHANT] * 8,
    0x47: KEEP,
    0x60: Subids({**{n: [p] * 6 for n, p in TREASURES.items()}, None: [NOTHING]}),
    0x96: [MOBLIN] * 8,
    0x99: [OLD_MAN] * 8,
    0x9D: [OLD_WOMAN] * 8,
    0xA0: [NOTHING] * 2,        # the notes over someone who plays
}
