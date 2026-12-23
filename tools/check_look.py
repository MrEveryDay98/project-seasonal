"""Compare the game in the NES look with the NES, dot by dot.

    python tools/check_look.py NES.nes SEASONS.gbc build/seasonal.gbc [pictures/] [overworld] [levels] [caves]

Loads every overworld screen, cave and room of the levels in PyBoy and draws what is in
video memory. Overworld squares must equal the NES map except where our map differs on
purpose; in the levels the floor and the walls must be the NES's; and no tile that came
from Seasons may be left anywhere. Exits non-zero if something is wrong.
"""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from PIL import Image

from playtest import TEXT_ACTIVE, Game
from seasonal import caves, dungeons, nesrooms, options
from seasonal.gbrom import GbRom
from seasonal.nescolors import rgb555
from seasonal.nesrom import NesRom
from seasonal.render import tile_pixels
from seasonal.tileset import DROP, FIRST_CAVE, ROWS, Tileset, W
from seasonal.world import World

SETTLE = 40
PARTS = [a for a in sys.argv[1:] if a in ("overworld", "levels", "caves")]      # all if none is named


class Screen:
    """What is on the background map, whether or not it is in view."""

    def __init__(self, gb, map_at=0x9800):
        m = gb.memory
        self.tiles = {b: bytes(m[b, 0x8000:0x9800]) for b in (0, 1)}
        self.map = bytes(m[0, map_at:map_at + 0x400])
        self.attr = bytes(m[1, map_at:map_at + 0x400])
        raw = bytes(m[2, 0xDE80:0xDEC0])
        words = [raw[i] | raw[i + 1] << 8 for i in range(0, 64, 2)]
        self.colours = [tuple(c >> s & 31 for s in (0, 5, 10)) for c in words]

    def dots(self, column, row):
        """Eight rows of eight dots, 0-3 each, and their palette."""
        n, a = self.map[row * 32 + column], self.attr[row * 32 + column]
        at = n * 16 + (0 if n >= 0x80 else 0x1000)
        data = self.tiles[a >> 3 & 1][at:at + 16]
        rows = [[(data[2 * y] >> 7 - x & 1) | (data[2 * y + 1] >> 7 - x & 1) << 1 for x in range(8)]
                for y in range(8)]
        if a & 0x20:
            rows = [r[::-1] for r in rows]
        if a & 0x40:
            rows = rows[::-1]
        return rows, a & 7

    def tile(self, column, row):
        """The same as colours, 0-31 each."""
        rows, palette = self.dots(column, row)
        return [[self.colours[palette * 4 + d] for d in r] for r in rows]

    def picture(self, columns, rows):
        im = Image.new("RGB", (8 * columns, 8 * rows))
        dots = im.load()
        for r in range(rows):
            for c in range(columns):
                for y, line in enumerate(self.tile(c, r)):
                    for x, dot in enumerate(line):
                        dots[8 * c + x, 8 * r + y] = tuple(v * 255 // 31 for v in dot)
        return im


def nes_square(tiles, square, colours):
    """16 rows of 16 colours."""
    out = [[None] * 16 for _ in range(16)]
    for i, t in enumerate(square):
        for y in range(8):
            for x in range(8):
                out[(i & 1) * 8 + y][(i >> 1) * 8 + x] = rgb555(colours[tiles[t][y][x]])
    return out


def our_square(screen, x, y):
    parts = [[screen.tile(2 * x + i, 2 * y + j) for i in (0, 1)] for j in (0, 1)]
    return [left + right for pair in parts for left, right in zip(*pair)]


def go(game, group, room, y=0x58, x=0x78):
    m = game.gb.memory
    for i, v in enumerate((0x80 | group, room, 0, y & 0xF0 | x >> 4, 3)):
        m[0xCC63 + i] = v
    game.heal()
    game.gb.tick(110 + SETTLE, True)
    for _ in range(12):
        if not m[TEXT_ACTIVE]:
            break
        game.press("a", wait=20)
    return (m[0xCC49], m[0xCC4C]) == (group, room)


def sheet(pictures, across, path):
    w, h = max(p.width for p in pictures.values()), max(p.height for p in pictures.values())
    x0, y0 = min(x for x, _ in pictures), min(y for _, y in pictures)
    size = max(x for x, _ in pictures) - x0 + 1, max(y for _, y in pictures) - y0 + 1
    im = Image.new("RGB", (size[0] * w, size[1] * h))
    for (x, y), p in pictures.items():
        im.paste(p, ((x - x0) * w, (y - y0) * h))
    im.save(path)


def check_overworld(game, world, ts, out):
    tiles, palettes = tile_pixels(world.rom, True), nesrooms.colours(world, 0)
    pictures, wrong, same, changed = {}, [], 0, 0
    for r in range(0x80):
        if not go(game, 4, r):
            wrong.append(f"{r:02x} did not load")
            continue
        screen = Screen(game.gb)
        pictures[r % 16, r // 16] = screen.picture(2 * W, 2 * ROWS)
        ids, now = ts.layouts[r], game.layout()
        for y in range(ROWS):
            for x in range(W):
                mx, my = r % 16 * W + x, r // 16 * ROWS + y
                if ts.map[my][mx] != ts.nes[my][mx] or now[y << 4 | x] != ids[y << 4 | x]:
                    changed += 1
                    continue
                square = ts.rooms[r]["grid"][y][x + DROP + 1]
                if our_square(screen, x, y) != nes_square(tiles, square, palettes[ts._nes_palette(r, x, y)]):
                    wrong.append(f"{r:02x} {x},{y}")
                same += 1
    if out:
        sheet(pictures, 16, os.path.join(out, "overworld.png"))
    print(f"overworld: {same - len(wrong)} of {same} squares equal the NES, {changed} differ on purpose")
    return wrong


def check_levels(game, world, levels, out):
    tiles, wrong, same = tile_pixels(world.rom, False), [], 0
    pictures = {}
    for (group, r), ids in sorted(levels.layouts.items()):
        level = levels.level_of[group, r]
        name = f"Level {level} room {r & 0x7F:02x}"
        cellar = (group, r) in levels.cellars
        if not go(game, group, r, *((0x18, 0x28) if cellar else (0x98, 0x38))):
            wrong.append(f"{name} did not load")
            continue
        screen = Screen(game.gb)
        pictures.setdefault(level, {})[r & 15, r >> 4 & 7] = screen.picture(2 * W, 2 * ROWS)
        wrong += [f"{name}: {left}" for left in leftovers(screen, world, W, ROWS)]
        if cellar:
            continue
        room, at, now = levels.rooms[group, r], levels.places[group, r], game.layout()
        palette = nesrooms.colours(world, level)[room["palette_inner"]]
        for y in range(1, ROWS - 1):
            for x in range(1, W - 1):
                square = room["grid"][at["ys"][y - 1]][at["xs"][x - 1]]
                usual = (dungeons.FLOOR, dungeons.STATUE, dungeons.BLOCK, dungeons.STAIRS, dungeons.PUSH_BLOCK)
                if now[y << 4 | x] not in usual + dungeons.WATER + dungeons.LAVA:
                    continue
                if our_square(screen, x, y) != nes_square(tiles, square, palette):
                    wrong.append(f"{name} {x},{y}")
                same += 1
    if out:
        for level, rooms in pictures.items():
            sheet(rooms, 16, os.path.join(out, f"level{level}.png"))
    print(f"levels: {same} squares of the floors compared in {len(levels.layouts)} rooms")
    return wrong


def check_caves(game, world, out):
    wrong, pictures = [], {}
    rooms = [r for r, e in caves.entrances(world).items() if e[0] >= FIRST_CAVE]
    for i, r in enumerate(rooms):
        if not go(game, 5, r, 0x98, 0x78):
            wrong.append(f"cave {r:02x} did not load")
            continue
        screen = Screen(game.gb)
        pictures[i % 8, i // 8] = screen.picture(2 * W, 2 * ROWS)
        wrong += [f"cave {r:02x}: {left}" for left in leftovers(screen, world, W, ROWS)]
    if out:
        sheet(pictures, 8, os.path.join(out, "caves.png"))
    print(f"caves: {len(rooms)} loaded")
    return wrong


def shape(rows):
    """A tile whatever its colours are called."""
    names = {}
    return tuple(names.setdefault(d, len(names)) for row in rows for d in row)


KNOWN = {}


def leftovers(screen, world, columns, rows):
    """Tiles in view that are not the NES's."""
    if not KNOWN:
        candle = nesrooms.Sheet({})
        nesrooms.drawn_candle(candle, world.rom, 0)
        KNOWN.update((shape(nesrooms.dots(t)), True) for t in candle.tiles.values())
        from seasonal import items
        from seasonal.nestiles import dots
        for overworld in (False, True):
            KNOWN.update((shape(t), True) for t in tile_pixels(world.rom, overworld))
        for n in nesrooms.FLAMES:
            data = items.nes_tile(world.rom, n)
            KNOWN.update((shape(dots(data[i:i + 16])), True) for i in (0, 16))
    out = []
    for y in range(2 * rows):
        for x in range(2 * columns):
            if shape(screen.dots(x, y)[0]) not in KNOWN:
                out.append(f"unknown tile at {x},{y}")
    return out


def main():
    nes, seasons, rom, *more = (a for a in sys.argv[1:] if a not in PARTS)
    out = more[0] if more else None
    if out:
        os.makedirs(out, exist_ok=True)
    world = World(NesRom.load(nes))
    ts = Tileset(world, GbRom.load(seasons))
    game = Game(rom)
    game.gb.tick(200, True)
    game.gb.memory[options.LOOK] = 1
    game.new_game()
    wrong = []
    for part, check in (("overworld", lambda: check_overworld(game, world, ts, out)),
                        ("levels", lambda: check_levels(game, world, dungeons.Levels(world), out)),
                        ("caves", lambda: check_caves(game, world, out))):
        if not PARTS or part in PARTS:
            wrong += check()
    game.close()
    for where, n in Counter(w.split(":")[0].rsplit(" ", w.count(",") and ":" not in w)[0] for w in wrong).items():
        print(f"  wrong: {where}: {n}, such as {next(w for w in wrong if w.startswith(where))}")
    print("ok" if not wrong else f"{len(wrong)} wrong")
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
