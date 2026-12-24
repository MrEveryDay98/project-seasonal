"""The map screen: our 16x8 overworld in the frame of Seasons' own map.

Seasons draws one 8x8 tile per screen. For each of our screens we pick, from the
tiles of Seasons' overworld map, the one whose picture is most like the screen.
Both are compared as 7x7 squares of water, grass, rock and so on (the eighth row and
column of a tile are the grid lines). Only tile numbers are kept here; the
pictures are read from the user's ROM.

The number of a level that Link has been in flashes on its screen.
"""
from .art import decompress
from .asm import assemble
from .caves import entrances, ptr
from .nestiles import tile
from .tileset import (AUTUMN, CAVE, FALLS, GRAVEYARD, LADDER, ROCK, ROWS, SAND, TREE, W,
                      WATERS)

BANK = 0x4C
GFX_HEADER = 0x6BE6                 # bank 1: tiles $80-$FF, $00-$7F, ..., map, attributes
PALETTES = (0x16, 0x4098)
FALL_COLORS = ((31, 31, 13), (31, 12, 2), (12, 10, 0), (0, 0, 0))    # for the brown woods
X0, Y0 = 2, 6                       # where the map starts, in tiles

# Attributes: VRAM bank 1 plus a palette.
PURPLE, COAST, LAND, EARTH, FALL = 0x09, 0x0D, 0x0E, 0x0B, 0x08

GRAVE_TILES = (0xA1, 0xB0, 0xB1)
DUNES = ((0xAE, EARTH), (0xAF, EARTH))
TREES = ((0x90, LAND), (0x49, LAND))
DOOR, POND = (0xC6, LAND), (0xCB, COAST)
DUNGEONS = (0x36, 0x3F, 0x5D, 0x6D, 0x6F, 0x7F, 0xA2, 0xC6)
CHECKS = (0x11, 0x12, 0x21, 0x22)   # a field of grain: nothing of ours is like it

# The levels' numbers: sprites in the place of pictures that only pop-ups needed, in the
# colours of Link's marker.
NUMBERS, LIGHT, DARK, COLOURS = 0x10, 1, 3, 7
DIGITS = """
..#. ###. ###. #..# #### .##. #### .##. .##.
.##. ...# ...# #..# #... #... ...# #..# #..#
..#. .##. .##. #### ###. ###. ..#. .##. .###
..#. #... ...# ...# ...# #..# .#.. #..# ...#
.### #### ###. ...# ###. .##. .#.. .##. .##.
"""
VISITED = 0x10                      # flag of a room
LABELS = 0x44C0                     # in our bank
NAMES, STUB = 0x612D, 0x612E        # bank 2: the place names, which are turned off

WATER, GRASS, PALE, DIRT, STONE, OTHER = range(6)
COLORS = {(0, 18, 31): WATER, (14, 29, 0): GRASS, (31, 31, 13): PALE, (25, 17, 0): DIRT,
          (12, 10, 0): STONE}
# How bad it is to show one thing as another.
COST = [[0, 9, 7, 8, 8, 9],
        [9, 0, 3, 5, 6, 9],
        [7, 3, 0, 2, 6, 9],
        [8, 5, 2, 0, 5, 9],
        [8, 6, 6, 5, 0, 9]]


class MapArt:
    """Seasons' overworld map as the user's ROM has it."""

    def __init__(self, gb):
        low, high = decompress(gb, *self._entry(gb, 1)), decompress(gb, *self._entry(gb, 0))
        self.tiles = [(high if i >= 0x80 else low)[i % 0x80 * 16:i % 0x80 * 16 + 16]
                      for i in range(256)]
        self.map = decompress(gb, *self._entry(gb, 4))
        self.attrs = decompress(gb, *self._entry(gb, 5))
        raw = gb.read(PALETTES[0], PALETTES[1], 64)
        self.palettes = [[self._rgb(raw[p * 8 + c * 2:p * 8 + c * 2 + 2]) for c in range(4)]
                         for p in range(8)]

    @staticmethod
    def _entry(gb, n):
        src, hi, lo, _, _, count = gb.read(1, GFX_HEADER + 6 * n, 6)
        return src, hi << 8 | lo, ((count & 0x7F) + 1) * 16

    @staticmethod
    def _rgb(pair):
        v = pair[0] | pair[1] << 8
        return tuple(v >> s & 31 for s in (0, 5, 10))

    def pixels(self, tile, attr):
        data, colors = self.tiles[tile], self.palettes[attr & 7]
        return [[colors[data[y * 2] >> 7 - x & 1 | (data[y * 2 + 1] >> 7 - x & 1) << 1]
                 for x in range(8)] for y in range(8)]


def candidates(art):
    """Tiles of Seasons' map that show plain land: (tile, attributes) -> 7x7 classes."""
    out = {}
    for y in range(1, 17):
        for x in range(2, 18):
            key = art.map[y * 32 + x], art.attrs[y * 32 + x]
            classes = [COLORS.get(c, OTHER) for row in art.pixels(*key)[1:] for c in row[1:]]
            if OTHER not in classes and key[0] not in DUNGEONS + CHECKS:
                out[key] = classes
    return out


def _picture(ts, room):
    """A screen as 7x7 squares, each a share of every class."""
    x0, y0 = room % 16 * W, room // 16 * ROWS

    def kind(x, y):
        s = ts.map[y][x]
        if s in WATERS | FALLS:
            return ((WATER, 1),)
        if s in ROCK:
            return ((STONE, 1),)
        if s == LADDER:
            return ((DIRT, 1),)
        ground = ts.ground.get((x, y))
        return (({"sand": DIRT, "dirt": DIRT, "bank": PALE, "pale": PALE, "grass": GRASS}
                 .get(ground, DIRT if not ts._wooded(x, y) else GRASS), 1),)
    cells = []
    for j in range(7):
        for i in range(7):
            shares = [0.0] * 5
            for n in range(9):         # sample points
                x, y = int((i + (n % 3 + .5) / 3) * W / 7), int((j + (n // 3 + .5) / 3) * ROWS / 7)
                for c, share in kind(x0 + x, y0 + y):
                    shares[c] += share / 9
            cells.append(shares)
    return cells


def _best(picture, tiles):
    def cost(key):
        return sum(share * COST[c][t] for shares, t in zip(picture, tiles[key])
                   for c, share in enumerate(shares) if share)
    return min(sorted(tiles), key=cost)


def _pond(ts, x0, y0):
    """Whether a screen has water that stays clear of its edges."""
    wet = [(x, y) for y in range(ROWS) for x in range(W) if ts.map[y0 + y][x0 + x] in WATERS]
    return bool(wet) and all(0 < x < W - 1 and 0 < y < ROWS - 1 for x, y in wet)


def choose(ts, art):
    """One (tile, attributes) per screen."""
    plain, out = candidates(art), []
    for room in range(0x80):
        x0, y0 = room % 16 * W, room // 16 * ROWS
        squares = [ts.map[y][x] for y in range(y0, y0 + ROWS) for x in range(x0, x0 + W)]
        picture = _picture(ts, room)
        if CAVE in squares and 0 < ts.rooms[room]["cave"] < 0x10:
            out.append(DOOR)
        elif ts.regions[room] == GRAVEYARD:
            out.append((GRAVE_TILES[room % 3], PURPLE))
        elif squares.count(SAND) * 2 > len(squares):
            out.append(DUNES[room % 2])
        elif _pond(ts, x0, y0):
            out.append(POND)
        else:
            woods = (not any(s in WATERS for s in squares)
                     and sum(s in TREE for s in squares) >= 30)
            tile, attr = TREES[room % 2] if woods else _best(picture, plain)
            if ts.regions[room] == AUTUMN and attr == LAND:
                attr = FALL
            out.append((tile, attr))
    return out


def _screen(ts, art):
    """The whole screen: tile numbers and attributes, 32 to a row.

    Above the map come the sky, hills and river of Seasons' frame, beside it the
    woods and beach, and below it the sea.
    """
    tiles, attrs = bytearray(32 * 18), bytearray(32 * 18)

    def copy(x, y, from_x, from_y):
        tiles[y * 32 + x] = art.map[from_y * 32 + from_x]
        attrs[y * 32 + x] = art.attrs[from_y * 32 + from_x]
    for x in range(20):
        copy(x, 0, x, 0)
        side = x if x in (0, 1) else x % 2     # rows 1-5: the left of the frame, repeated
        for y, from_y in enumerate((0, 1, 2, 3, 4), 1):
            copy(x, y, side if y > 1 else 0, from_y)
        for y in range(Y0 + 8, 18):
            copy(x, y, x if y == Y0 + 8 else 0, 17)
    for y in range(8):                 # beside the map: down to the shore
        for x in (0, 1, 18, 19):
            copy(x, Y0 + y, x, 9 + y)
    for room, (tile, attr) in enumerate(choose(ts, art)):
        at = (Y0 + room // 16) * 32 + X0 + room % 16
        tiles[at], attrs[at] = tile, attr
    return bytes(tiles), bytes(attrs)


def label(n):
    """A level's number as a sprite: light with a dark edge, inside the lines of the grid."""
    rows = [line.split()[n - 1] for line in DIGITS.split("\n")[1:6]]
    ink = {(x + 3, y + 2) for y, row in enumerate(rows) for x, c in enumerate(row) if c == "#"}
    edge = {(x + dx, y + dy) for x, y in ink for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    return [[LIGHT if (x, y) in ink else DARK if (x, y) in edge else 0 for x in range(8)] for y in range(8)]


def numbers(gb, world, start):
    """A number flashes on the screen of each level that Link has been in, by turns with
    what marks his own place. `start` has the group and room of each level's entrance."""
    where = {cave: room for room, (cave, _, _, _) in entrances(world).items() if cave < 0x10}
    table = b"".join(ptr((0xC5 + start[n][0]) << 8 | start[n][1])
                     + bytes([8 * (Y0 + where[n] // 16) + 16, 8 * (X0 + where[n] % 16) + 8]) for n in range(1, 10))
    tiles = b"".join(tile(label(n)) + bytes(16) for n in range(1, 10))
    code, at = assemble(f"""
load:                           ; the screen is off here
    ld de,tiles
    ld hl,${0x8000 + 16 * NUMBERS:04x}
    ld bc,{len(tiles)}
copy:
    ld a,(de)
    inc de
    ld (hl+),a
    dec bc
    ld a,b
    or c
    jr nz,copy
    ret
draw:                           ; every frame, after the marker and the cursor
    ld a,($CC00)                ; wFrameCounter
    and $20
    ret z
    ldh a,($9D)                 ; hOamTail
    ld e,a
    ld d,$CB
    ld hl,levels
    ld b,9
    ld c,{NUMBERS}
next:
    push bc
    ld a,(hl+)
    ld c,a
    ld a,(hl+)
    ld b,a
    ld a,(bc)                   ; has he been in the room at its entrance?
    pop bc
    and {VISITED}
    jr z,unknown
    ld a,(hl+)
    ld (de),a
    inc e
    ld a,(hl+)
    ld (de),a
    inc e
    ld a,c
    ld (de),a
    inc e
    ld a,{COLOURS}
    ld (de),a
    inc e
    jr drawn
unknown:
    inc hl
    inc hl
drawn:
    inc c
    inc c
    dec b
    jr nz,next
    ld a,e
    ldh ($9D),a
    ret
levels:
    db {",".join(map(str, table))}
tiles:
    db {",".join(map(str, tiles))}
""", LABELS)
    gb.write_new(BANK, LABELS, code)
    stubs = [b"\x1E" + bytes([BANK]) + b"\x21" + ptr(at[name]) + b"\xC3\x8A\x00" for name in ("load", "draw")]
    gb.write(2, STUB, b"".join(stubs))
    gb.write(2, 0x5F30, b"\xCD" + ptr(STUB), b"\xCD" + ptr(NAMES))
    gb.write(2, 0x63FB, b"\xC3" + ptr(STUB + len(stubs[0])), b"\xC3\x12\x66")     # not the jewels


def install(gb, world, ts, start):
    tiles, attrs = _screen(ts, MapArt(gb))
    code_at, tiles_at = 0x4000, 0x4040
    attrs_at = tiles_at + len(tiles)
    # Copy the screen over the one the game has just unpacked in WRAM bank 4.
    code = b"\x3E\x04\xE0\x70"
    for source, target in ((tiles_at, 0xD000), (attrs_at, 0xD400)):
        size = len(tiles)
        code += (b"\x21" + ptr(source) + b"\x11" + ptr(target) + b"\x01" + ptr(size)
                 + b"\x2A\x12\x13\x0B\x78\xB1\x20\xF8")
    gb.write(BANK, code_at, code + b"\xC9")
    gb.write(BANK, tiles_at, tiles + attrs)
    gb.write(2, 0x5F04, b"\x1E" + bytes([BANK]) + b"\x21" + ptr(code_at)
             + b"\xCD\x8A\x00\x18\x19", b"\xFA\x10\xC6")    # then hide unvisited screens

    # Which screen is Link's: rooms below $80 of any group are on the overworld (a cave
    # has its screen's number); the rest are dungeons. A = wMinimapRoom.
    where = (b"\xFA\x3B\xC6\xEA\xB5\xCB"    # wMapMenu.currentRoom
             b"\x07\x9F\xE6\x02"            # 0 or 2
             b"\xEA\xB3\xCB\xC9")           # wMapMenu.mode
    gb.write(2, 0x5F8D, where, b"\x21\x3A\xC6")
    gb.write(1, 0x578D, b"\xFA\x49\xCC\xFE\x06", b"\xFA\x49\xCC\xFE\x03")   # keep it up to date

    gb.write(2, 0x604D, b"\x70", b"\xF0")               # the cursor wraps at eight rows
    gb.write(2, 0x6083, bytes(4), b"\xCB\x47\x20\x06")  # A does not name the place
    gb.write(2, NAMES, b"\xC9", b"\xCD")                # no pop-ups
    gb.write(2, 0x63EB, bytes(3), b"\xCD\x51\x62")
    gb.write(2, 0x656E, b"\xC9", b"\xC7")               # visited: group 4's flags
    gb.write(2, 0x65A2, b"\x11" + bytes([X0 * 8, Y0 * 8]), b"\x11\x10\x08")   # sprites
    gb.write(2, 0x6674, b"\x11\x10\x08\x21" + ptr(0xD000 + Y0 * 32 + X0),
             b"\x11\x10\x10\x21\x22\xD0")
    colors = b"".join(ptr(r | g << 5 | b << 10) for r, g, b in FALL_COLORS)
    gb.write(*PALETTES, colors)
    numbers(gb, world, start)
