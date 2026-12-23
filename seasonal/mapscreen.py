"""The map screen: our 16x8 overworld in the frame of Seasons' own map.

Seasons draws one 8x8 tile per screen. For each of our screens we pick, from the
tiles of Seasons' overworld map, the one whose picture is most like the screen.
Both are compared as 7x7 squares of water, grass, rock and so on (the eighth row and
column of a tile are the grid lines). Only tile numbers are kept here; the
pictures are read from the user's ROM.
"""
from .art import decompress
from .caves import ptr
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


def install(gb, world, ts):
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
    gb.write(2, 0x612D, b"\xC9", b"\xCD")               # no pop-ups
    gb.write(2, 0x63EB, bytes(3), b"\xCD\x51\x62")
    gb.write(2, 0x656E, b"\xC9", b"\xC7")               # visited: group 4's flags
    gb.write(2, 0x65A2, b"\x11" + bytes([X0 * 8, Y0 * 8]), b"\x11\x10\x08")   # sprites
    gb.write(2, 0x6674, b"\x11\x10\x08\x21" + ptr(0xD000 + Y0 * 32 + X0),
             b"\x11\x10\x10\x21\x22\xD0")
    colors = b"".join(ptr(r | g << 5 | b << 10) for r, g, b in FALL_COLORS)
    gb.write(*PALETTES, colors)
