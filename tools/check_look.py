"""Compare the game in the NES look with the NES, dot by dot.

    python tools/check_look.py NES.nes SEASONS.gbc build/seasonal.gbc [pictures/] [parts]

Loads every overworld screen, cave and room of the levels and draws what is in
video memory. Overworld squares must equal the NES map except where our map differs on
purpose; in the levels the floor and the walls must be the NES's; and no tile that came
from Seasons may be left anywhere. The parts, all if none is named: overworld, levels,
caves; doors, the levels with everything open; secrets, where every secret is opened with what Link would use, and what appears
must be the NES's as well; menus, a walk through every other screen in both looks, where
none of the shapes that Seasons shows there may be seen in the other. Exits non-zero if
something is wrong.
"""
import contextlib
import io
import os
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import cache

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from PIL import Image

from playtest import Game, QUEST, TEXT_ACTIVE
from seasonal import caves, dungeons, items, nesrooms, options, title
from seasonal.gbrom import GbRom
from seasonal.nescolors import rgb555
from seasonal.nesrom import NesRom
from seasonal.nestiles import dots
from seasonal.render import tile_pixels
from seasonal.tileset import CACTUS, DROP, FIRST_CAVE, ROWS, Tileset, W
from seasonal.world import World

SETTLE = 40
ALL = "overworld", "levels", "doors", "caves", "secrets", "menus"
PARTS = [a for a in sys.argv[1:] if a in ALL]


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
        self.tile = cache(self.tile)            # most of a screen is a few tiles over and over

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
        bright = {c: bytes(v * 255 // 31 for v in c) for c in self.colours}
        lines = [b"".join(bright[dot] for c in range(columns) for dot in self.tile(c, r)[y])
                 for r in range(rows) for y in range(8)]
        return Image.frombytes("RGB", (8 * columns, 8 * rows), b"".join(lines))


def nes_square(tiles, square, colours):
    """16 rows of 16 colours."""
    out, colours = [[None] * 16 for _ in range(16)], [rgb555(c) for c in colours]
    for i, t in enumerate(square):
        for y in range(8):
            for x in range(8):
                out[(i & 1) * 8 + y][(i >> 1) * 8 + x] = colours[tiles[t][y][x]]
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
                ours = ts.map[my][mx] != ts.nes[my][mx] and ts.map[my][mx] != CACTUS
                if ours or now[y << 4 | x] != ids[y << 4 | x]:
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


def check_doors(game, world, levels, out):
    """The levels once more, with nobody in them and everything open that can be."""
    m, wrong, pictures = game.gb.memory, [], {}
    for group, r in sorted(set(levels.layouts) - set(levels.cellars)):
        level = levels.level_of[group, r]
        m[(0xC900 if group == 4 else 0xCA00) + r] |= 0x8F     # keys and bombs used, all beaten
        go(game, group, r, 0x98, 0x38)
        for a in range(0xD080, 0xE080, 0x100):
            m[a:a + 0x40] = [0] * 0x40
        m[0xCCBA] = 0xFF                   # what the shutters wait for
        game.gb.tick(90, True)
        screen = Screen(game.gb)
        pictures.setdefault(level, {})[r & 15, r >> 4 & 7] = screen.picture(2 * W, 2 * ROWS)
        wrong += [f"Level {level} room {r & 0x7F:02x}, open: {left}" for left in leftovers(screen, world, W, ROWS)]
    if out:
        for level, rooms in pictures.items():
            sheet(rooms, 16, os.path.join(out, f"level{level}_open.png"))
    print(f"doors: {sum(map(len, pictures.values()))} rooms with all of them open")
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


def check_secrets(roms, out):
    """What a bomb, fire, a push or a tune changes on the screen."""
    from check_secrets import Player, act
    from seasonal import secrets
    g = Player(roms)
    m = g.gb.memory
    m[options.LOOK] = 1
    wrong, pictures = [], {}
    every = [s for s in secrets.secrets(g.world, g.ts) if s[1] != secrets.LYING]
    for i, (room, kind, square, spot, tile, *_) in enumerate(every):
        where = (0x88, 0x38) if kind == secrets.TUNE else (0x58, 0x78)
        g.give(0x00, 0x05, 0x07, 0x0D, 0x14)
        g.go(room, *where)
        act(g, kind, square)
        g.read()
        if g.state[:2] != (4, room):       # Link has walked right into it, or was pushed
            g.gb.tick(150, True)           # let him arrive: the way in must not be cut short
            g.go(room, *where)
        for when in "opened", "seen again":
            screen = Screen(g.gb)
            if g.tile(spot) != tile:
                wrong.append(f"secret {room:02x}: not {when}")
            wrong += [f"secret {room:02x}: {when}, {left}" for left in leftovers(screen, g.world, W, ROWS)]
            if when == "opened":
                pictures[i % 8, i // 8] = screen.picture(2 * W, 2 * ROWS)
                g.go(room, *where)
    if out:
        sheet(pictures, 8, os.path.join(out, "secrets.png"))
    g.close()
    print(f"secrets: {len(every)} opened")
    return wrong


# --- everything around the game -------------------------------------------------

def in_view(gb):
    """The tiles one sees. Yields (what, rows of dots). The background is taken from the
    picture, for the game changes layers while it is drawn."""
    m, picture = gb.memory, gb.screen.image.convert("RGB")
    vram = [bytes(m[b, 0x8000:0x8FFF]) + b"\0" for b in (0, 1)]
    for y in range(18):
        for x in range(20):
            raw = picture.crop((8 * x, 8 * y, 8 * x + 8, 8 * y + 8)).tobytes()
            data = [tuple(raw[i:i + 3]) for i in range(0, 192, 3)]
            yield f"at {x},{y}", [data[i:i + 8] for i in range(0, 64, 8)]
    for i in range(0, 160, 4):
        y, x, n, a = m[0xFE00 + i:0xFE04 + i]
        if 0 < y < 160 and 0 < x < 168:
            for half in 0, 1:
                at = 16 * ((n & 0xFE) + half)
                yield f"sprite {n:02x}", dots(vram[a >> 3 & 1][at:at + 16])


def turned(rows):
    """The same for a tile and its mirror images."""
    return min(shape(r) for r in (rows, rows[::-1], [q[::-1] for q in rows], [q[::-1] for q in rows[::-1]]))


def telling(rows):
    """Not one of those that any two sets of pictures have in common: lines, points, blanks."""
    counts = Counter(d for row in rows for d in row).most_common()
    return len(set(map(tuple, rows))) > 3 and len(set(zip(*rows))) > 3 and sum(n for _, n in counts[1:]) > 9


def walk(rom, look, starts):
    """The names of the screens as they come up, with the game standing at each."""
    g = Game(rom)
    m = g.gb.memory

    def press(*buttons, wait=60):
        for b in buttons:
            m[options.LOOK] = look
            g.press(b, wait=wait)
    while (m[0xC2E6], m[0xC2E7]) != (2, 0):
        g.gb.tick(1, False)
    m[options.LOOK] = look
    g.gb.tick(600, True)
    yield "story", g
    g.gb.tick(10, True)
    press("start", wait=100)
    yield "title", g

    def point_at(line):
        for _ in range(8):
            if m[0xCBBC] == line:
                break
            press("down", wait=20)
    for name, *buttons in (("files", "start"), ("new file", "a"), ("name", "a"), ("files again", "a", "start", "a"),
                           ("settings", SIGN, "a"), ("back", "b"), ("copy", COPY, "a"), ("back from it", "a"),
                           ("erase", COPY, "right", "a"), ("back again", "a"), ("speed of messages", 0, "a")):
        for b in buttons:
            press(b) if isinstance(b, str) else point_at(b)
        yield name, g
    press("a", wait=400)
    for full in (False, True):
        bag = "full" if full else "empty"
        if full:
            fill(m)
        for name, *buttons in (("status bar", "right"), ("first page", "start"), ("second page", "select"),
                               ("map", "start", "select"), ("game", "select")):
            press(*buttons)
            yield f"{name}, {bag}", g
    press("start", "select", "down", "down", "right", "a", wait=90)
    yield "save", g
    press("a", wait=90)
    for level in 1, 9:
        go(g, *starts[level])
        yield f"Level {level}", g
        press("select")
        yield f"map of Level {level}", g
        press("select")
    m[0xC6A2] = 0
    g.gb.tick(400, True)
    yield "game over", g
    g.close()


VINES = {f"at {x},{y}" for x in range(20) for y in range(11)}      # of the title: the NES's in both looks
WAVES = {f"at {x},{y}" for x in range(6, 10) for y in range(12, 18)}     # and so are those that fall below it
COPY, SIGN = 3, 4                          # lines of the list of files


def fill(m):
    """One of everything in the bag, and every screen seen."""
    for i in items.ITEMS.values():
        m[0xC692 + i.treasure // 8] |= 1 << i.treasure % 8
    for i, t in enumerate((5, 3, 6, 7, 0xE, 0x13, 0x16, 0x19, 4)):
        m[0xC680 + i] = t
    m[0xC6A9], m[0xC6AC], m[0xC6AE], m[0xC6B1], m[0xC6BB] = 2, 3, 2, 2, 0xFF
    m[0xC6A2], m[0xC6A3], m[0xC6AA], m[0xC6AB], m[0xCBEA] = 37, 52, 0x12, 0x12, 0xFF
    for r in range(128):
        m[0xC900 + r] |= 0x10


def check_menus(rom, world, out):
    """Nothing that is seen with Seasons' look, but for what is the NES's anyway."""
    old, names, starts = {}, [], dungeons.Levels(world).start
    ours = {turned(t) for overworld in (False, True) for t in tile_pixels(world.rom, overworld)}
    nes = title.NesTitle(world.rom)
    ours |= {turned(nes.tile(n)) for n in range(0x70, 0xF0)}
    for n in range(0, 0xF8, 2):
        both = nes.sprite(n) if n >= 0x70 else items.nes_tile(world.rom, n)
        ours |= {turned(dots(both[i:i + 16])) for i in (0, 16)}
    for name, g in walk(rom, 0, starts):
        names.append(name)
        for where, rows in in_view(g.gb):
            if name == "title" and where in VINES | WAVES:
                continue
            if telling(rows) and turned(rows) not in ours:
                old.setdefault(turned(rows), name)
    # The NES has nothing like the small arrows beside a choice; a triangle is a triangle
    for left in range(5):
        arrow = [[int(left <= x < left + 4 - abs(3 - y)) for x in range(8)] for y in range(8)]
        for rows in arrow, arrow[-1:] + arrow[:-1]:
            old.pop(turned(rows), None)
    wrong, pictures = [], {}
    for i, (name, g) in enumerate(walk(rom, 1, starts)):
        pictures[i % 6, i // 6] = g.gb.screen.image.convert("RGB").copy()
        for where, rows in in_view(g.gb):
            if telling(rows) and turned(rows) in old:
                wrong.append(f"{name}: {where} is as in Seasons ({old[turned(rows)]})")
    if out:
        sheet(pictures, 6, os.path.join(out, "menus.png"))
    print(f"menus: {len(names)} screens, {len(old)} shapes of Seasons looked for")
    return wrong


def run(job):
    """One part, in a game of its own. Returns what it found wrong, and what it printed."""
    part, nes, seasons, rom, out = job
    world = World(NesRom.load(nes), QUEST)
    ts = Tileset(world, GbRom.load(seasons))
    game = Game(rom)
    game.gb.tick(200, True)
    game.gb.memory[options.LOOK] = 1
    game.new_game()
    with contextlib.redirect_stdout(io.StringIO()) as told:
        wrong = {"overworld": lambda: check_overworld(game, world, ts, out),
                 "levels": lambda: check_levels(game, world, dungeons.Levels(world), out),
                 "doors": lambda: check_doors(game, world, dungeons.Levels(world), out),
                 "caves": lambda: check_caves(game, world, out),
                 "secrets": lambda: check_secrets((nes, seasons, rom), out),
                 "menus": lambda: check_menus(rom, world, out)}[part]()
    game.close()
    return wrong, told.getvalue()


def main():
    nes, seasons, rom, *more = (a for a in sys.argv[1:] if a not in ALL)
    out = more[0] if more else None
    if out:
        os.makedirs(out, exist_ok=True)
    wrong = []
    with ProcessPoolExecutor() as pool:
        for found, told in pool.map(run, [(part, nes, seasons, rom, out) for part in PARTS or ALL]):
            wrong += found
            print(told, end="")
    for where, n in Counter(w.split(":")[0].rsplit(" ", w.count(",") and ":" not in w)[0] for w in wrong).items():
        print(f"  wrong: {where}: {n}, such as {next(w for w in wrong if w.startswith(where))}")
    print("ok" if not wrong else f"{len(wrong)} wrong")
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
