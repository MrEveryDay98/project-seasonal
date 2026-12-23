"""The map screen in the NES look: every screen of the overworld as one tile.

The NES's own map is a grey sheet with a dot on it. Ours keeps the grey for what Link has
not seen yet; a screen he has been to shows the colours of its squares, eight dots by eight.
"""
from collections import Counter

from .mapscreen import X0, Y0
from .nescolors import NES
from .nestiles import tile
from .render import palettes, tile_pixels
from .tileset import DROP

BLACK, GREY, WHITE, RED, BLUE = 0x0F, 0x00, 0x30, 0x16, 0x12
UNSEEN = 0x04                              # what the game puts over screens not visited: palette 2
FREE = 1, 3, 4, 5, 6, 7                    # palettes for the screens
CURSOR, HERE = 0x88, 0x0E                  # sprites of 8x16: its corner, and what shows where Link is
GREEN = 0x29


def _dots(world, room, tiles, colours):
    """Eight by eight colours, each the commonest of its part of the screen."""
    here = world.overworld_room(room)
    columns = [x for x in range(16) if x != DROP]
    count = [[Counter() for _ in range(8)] for _ in range(8)]
    for y, row in enumerate(here["grid"]):
        for i, x in enumerate(columns):
            inner = 2 <= x <= 13 and 2 <= y <= 8
            own = colours[here["palette_inner" if inner else "palette_outer"]]
            for n, t in enumerate(row[x]):
                left, top = 16 * i + 8 * (n >> 1), 16 * y + 8 * (n & 1)
                for dy, line in enumerate(tiles[t]):
                    for dx, d in enumerate(line):
                        count[(top + dy) * 8 // 176][(left + dx) * 8 // (16 * len(columns))][own[d]] += 1
    return [[c.most_common(1)[0][0] for c in row] for row in count]


def _limited(picture):
    """At most four colours: rarer ones give way to the most like them."""
    count = Counter(c for row in picture for c in row)
    kept = [c for c, _ in count.most_common(4)]

    def nearest(c):
        return c if c in kept else min(kept, key=lambda k: sum((a - b) ** 2 for a, b in zip(c, k)))
    return [[nearest(c) for c in row] for row in picture]


def _palettes(pictures):
    """Few enough sets of four colours that each picture has one it fits in."""
    sets = []
    for colours in sorted({frozenset(c for row in p for c in row) for p in pictures}, key=lambda s: (-len(s), sorted(s))):
        fits = [s for s in sets if len(s | colours) <= 4]
        if fits:
            min(fits, key=lambda s: len(s | colours) - len(s)).update(colours)
        else:
            sets.append(set(colours))
    if len(sets) > len(FREE):
        raise ValueError(f"the map needs {len(sets)} palettes")
    return [sorted(s) for s in sets]


def small_map(look, t, world):
    from .nesmenus import STRESS, Screen
    tiles, rows = tile_pixels(world.rom, True), palettes(world.levels[0])
    pictures = [_limited(_dots(world, room, tiles, rows)) for room in range(0x80)]
    sets = _palettes(pictures)
    slots, screen = {}, Screen(18, 0, (0x00, 0x00))

    screen.put(X0 - 1, Y0 - 1, (0x01, 0), *[(0x02, 0)] * 16, (0x03, 0))
    screen.put(X0 - 1, Y0 + 8, (0x06, 0), *[(0x02, 0)] * 16, (0x05, 0))
    for x in (X0 - 1, X0 + 16):
        screen.column(x, Y0, Y0 + 7, (0x07, 0))
    screen.put(8, 3, *[(0x10 + i, 0) for i in range(3)])
    for room, picture in enumerate(pictures):
        used = {c for row in picture for c in row}
        n = next(i for i, s in enumerate(sets) if used <= set(s))
        data = tile([[sets[n].index(c) for c in row] for row in picture])
        slot = slots.setdefault(data, 0x80 + len(slots))
        screen.put(X0 + room % 16, Y0 + room // 16, (slot, 8 | FREE[n]))
    frame = [t.black, *(t.frame(n) for n in ("tl", "h", "tr")), t.black, *(t.frame(n) for n in ("br", "bl", "v"))]
    frame += [t.black] * 8 + [t.letter(c, STRESS) for c in "MAP"]
    corner = t.take(0x69, (0, 1, 1, 1)) + t.take(0x6E, (0, 1, 1, 1))
    # The NES has a green square for Link. This sprite is shown upside down.
    spot = tile([[(1 if 2 <= x < 6 and 1 <= y < 5 else 3) if 1 <= x < 7 and y < 6 else 0 for x in range(8)]
                 for y in range(8)])
    header = look.header("gfx", [
        (0x9000, 0, b"".join(frame)), (0x8800, 1, b"".join(slots)), (0x9000 + 16 * UNSEEN, 1, tile([[0] * 8] * 8)),
        (0x8000 + 16 * CURSOR, 0, corner), (0x8000 + 16 * HERE, 0, spot + bytes(16)), *screen.parts()])
    known = {tuple(NES[3 * i:3 * i + 3]): i for i in range(63, -1, -1)}
    colours = {0: (BLUE, RED, WHITE, BLACK), 2: (GREY, RED, WHITE, BLACK)}
    colours.update({FREE[i]: tuple(known[tuple(c)] for c in s + [s[0]] * (4 - len(s))) for i, s in enumerate(sets)})
    look.palettes(colours, 0x07)
    look.palettes({6: (BLACK, RED, WHITE, WHITE), 7: (BLACK, GREEN, GREEN, BLACK)}, 0x07, sprites=True)
    return header
