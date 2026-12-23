"""Gives NES item sprites the finish of Seasons' item icons: a dark outline, light on
the upper left, the main colour elsewhere.

NES sprites are flat and fill their 8x16 or 16x16 box, so there is no room for an
outline. A `Finish` first says which columns and rows of the original to keep, and
where to leave a gap (None); then what each of the three NES colours stands for.
Only the shape comes from the NES. The result uses colour numbers of the game's
sprite palettes 0-3: 0 clear, 1 dark, 2 the main colour, 3 light.
"""
from typing import NamedTuple

_ = None
CLEAR, DARK, MAIN, LIGHT = range(4)
EDGED = 4                           # main colour, light where its left end shows


class Finish(NamedTuple):
    roles: tuple                    # of NES colours 1, 2 and 3
    rows: tuple = tuple(range(16))
    columns: tuple = tuple(range(8))
    solid: bool = False             # fill one-dot holes between dots of a row
    framed: bool = False            # the shape reaches the edge: darken it there
    hanging: bool = False           # no outline above things, to keep gaps open
    shadows: tuple = ()             # rows, counted after `rows`, that are dark


def dots(tiles):
    """16 rows of colour numbers from 8x16 tiles standing side by side."""
    return [[tiles[t + y] >> b & 1 | (tiles[t + y + 1] >> b & 1) << 1
             for t in range(0, len(tiles), 32) for b in range(7, -1, -1)] for y in range(0, 32, 2)]


def tiles(rows):
    """The opposite of dots()."""
    out = bytearray()
    for x in range(0, len(rows[0]), 8):
        for row in rows:
            for plane in (0, 1):
                out.append(sum((c >> plane & 1) << 7 - i for i, c in enumerate(row[x:x + 8])))
    return bytes(out)


def finish(rows, how):
    roles = (CLEAR, *how.roles)
    shape = [[CLEAR if y is None or x is None else roles[rows[y][x]] for x in how.columns]
             for y in how.rows]
    width, height = len(how.columns), len(how.rows)
    if how.solid:
        shape = [[MAIN if not c and 0 < x < width - 1 and row[x - 1] and row[x + 1] else c
                  for x, c in enumerate(row)] for row in shape]
    for y, row in enumerate(shape):
        for x in range(width):
            edge = how.framed and (x in (0, width - 1) or y in (0, height - 1))
            if row[x] and (edge or y in how.shadows):
                row[x] = DARK

    def at(y, x):
        return shape[y][x] if 0 <= y < height and 0 <= x < width else CLEAR

    def dot(y, x):
        c = shape[y][x]
        if c == EDGED:
            return LIGHT if at(y, x - 1) in (CLEAR, DARK) else MAIN
        if c == CLEAR:
            around = [at(y, x - 1), at(y, x + 1), at(y - 1, x)] + ([] if how.hanging else [at(y + 1, x)])
            return DARK if any(n > DARK for n in around) else CLEAR
        return c
    return [[dot(y, x) for x in range(width)] for y in range(height)]


CANDLE = Finish((LIGHT, EDGED, EDGED), (_, *range(12), 14, 15, _))
BOW = Finish((LIGHT, LIGHT, EDGED), (_, *range(7), 8, *range(10, 16), _), (_, 0, 1, 2, 4, 5, 6, _))
ARROW = Finish((LIGHT, EDGED, MAIN), (_, *range(6), *range(8, 16), _), solid=True)
ARROW_ACROSS = Finish((LIGHT, EDGED, MAIN), columns=(_, *range(7), 8, 9, *range(11, 16), _), solid=True)
RAFT = Finish((LIGHT, LIGHT, EDGED), (_, 0, 1, 2, 4, 5, 6, 8, 8, 9, 10, 11, 12, 12, 14, _), tuple(range(16)),
              shadows=(6, 12))
LADDER = Finish((LIGHT, LIGHT, EDGED), (3, 1, 2, 3) * 4, tuple(range(16)), framed=True, hanging=True)
ASHES = Finish((LIGHT, MAIN, EDGED), (*range(1, 16), _), tuple(range(16)), framed=True)
