"""Which NES picture stands for each square of each room in the NES look."""
from . import caves, items, secrets
from .dungeons import (BLOCK, CRACKED, DOOR_AT, FIRE, FLOOR, HIDDEN_STAIRS, LOCKS, OPEN, PUSH_BLOCK,
                       SHUTTER, SIDES, STAIRS, TORCH)
from .nestiles import Sheet, dots, patterns, recoloured, tile
from .tileset import (ARMOS, CACTUS, CAVE, DOORS, DROP, FIRST_CAVE, GRAVES, GROUNDS, ROWS, SKULL,
                      STAIRS as GROUND_STAIRS, W, WATERS)

GREY, RED, FIRST, SECOND = range(4)              # the NES's background palettes
STAIR_SQUARE, ROCK_SQUARE = (0x70, 0x71, 0x72, 0x73), (0xC8, 0xC9, 0xCA, 0xCB)
BLACK = (0x24,) * 4
CAVE_PALETTES = 6, 0xA260, 8
FLAMES, FLAME_COLOURS = (0x5C, 0x5E), (0x0F, 0x16, 0x27, 0x30)
# Colour 0 of what can be pushed does not show while it moves, so it changes places with
# one that is not in the picture, or with the ground's.
PUSHED = {FIRST: (3, 1, 2, 0), SECOND: (3, 1, 2, 0), GREY: (2, 1, 0, 3)}


def install(look, world, ts, levels):
    _overworld(look, world, ts)
    _caves(look, world)
    _levels(look, world, levels)


def colours(world, level):
    row = world.levels[level][3:19]
    return [tuple(row[4 * p:4 * p + 4]) for p in range(4)]


def in_order(square):
    """The NES lists a square's tiles down first, the Game Boy across."""
    return [square[i] for i in (0, 2, 1, 3)]


# --- the overworld ------------------------------------------------------------------

def _overworld(look, world, ts):
    tiles, pals = patterns(world.rom, True), colours(world, 0)
    slots = {GREY: 2, FIRST: 3, SECOND: 4}
    swapped = {GREY: 5, FIRST: 6, SECOND: 7}
    sheet = Sheet({**{slots[p]: pals[p] for p in slots},
                   **{swapped[p]: [pals[p][PUSHED[p].index(i)] for i in range(4)] for p in slots}})

    def picture(square, p):
        if square == ROCK_SQUARE or square == world._ow_square(min(GRAVES))[1]:
            return sheet.square([(recoloured(tiles[t], PUSHED[p]), swapped[p]) for t in in_order(square)])
        return sheet.square([(tiles[t], slots[p]) for t in in_order(square)])

    def square_at(x, y):
        s = ts.map[y][x]
        if s in (CACTUS, SKULL):                # solid, though the NES has nothing there
            return ROCK_SQUARE
        if s == ts.nes[y][x]:
            return ts.rooms[ts.room_at(x, y)]["grid"][y % ROWS][x % W + DROP + 1]
        return world._ow_square(s)[1]
    gfx = palette = None
    records = {r[0]: r for r in secrets.secrets(world, ts)}
    for r in range(0x80):
        ox, oy, ids = r % 16 * W, r // 16 * ROWS, ts.layouts[r]
        spots = [(x, y) for y in range(ROWS) for x in range(W)]

        def at(x, y, square):
            return y << 4 | x, picture(square, ts._nes_palette(r, x, y))
        squares = {y << 4 | x: (ids[y << 4 | x], at(x, y, square_at(ox + x, oy + y))[1]) for x, y in spots}
        plain = secrets.ground(ts, r) if any(ts.nes[oy + y][ox + x] in GROUNDS for x, y in spots) else None
        bare = {ids[y << 4 | x]: square_at(ox + x, oy + y) for x, y in spots
                if ts.nes[oy + y][ox + x] in GROUNDS}
        coming, places = {}, []

        def turns(x, y, id, square):
            place, drawing = at(x, y, square)
            places.append((place, id, drawing))
        for x, y in spots:                      # a statue that wakes leaves the ground
            if ts.nes[oy + y][ox + x] in ARMOS and plain is not None:
                turns(x, y, plain, bare[plain])
        if r in records:
            _, kind, what, spot, shown, ground, _ = records[r]
            if kind != secrets.LYING:
                turns(spot & 15, spot >> 4, shown,
                      world._ow_square(CAVE)[1] if shown == DOORS[0] else STAIR_SQUARE)
            if kind in (secrets.ROCK, secrets.GRAVE):
                x, y, soil = what & 15, what >> 4, bare.get(ground, bare[plain])
                turns(x, y, ground, soil)
                coming[ids[what]] = squares[what][1]
                for i, j in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                    turns(x + i, y + j, ids[what], square_at(ox + x, oy + y))
            if kind == secrets.TUNE:
                for x, y in spots:
                    if ts.nes[oy + y][ox + x] in WATERS:
                        turns(x, y, ground, bare.get(ground, bare[plain]))
        if gfx is None:
            gfx, palette = look.next["gfx"], look.next["colours"]
            look.next["gfx"] += 1
            look.next["colours"] += 1
        look.room(4, r, f"overworld {ts.regions[r]}", sheet, gfx, palette, squares, coming, places)
    look.tiles(sheet, gfx)
    look.palettes(sheet.palettes, palette)


# --- caves ----------------------------------------------------------------------------

def flames(sheet, rom, palette):
    halves = [items.nes_tile(rom, n) for n in FLAMES]
    return sheet.square([(h[i:i + 16], palette) for i in (0, 16) for h in halves])


def _caves(look, world):
    tiles = patterns(world.rom, True)
    rock, white = world_cave_colours(world)
    # Prices are drawn in palette 3, by the ware they belong to.
    sheet = Sheet({2: rock, 3: white, 4: FLAME_COLOURS})

    def picture(square, p):
        return sheet.square([(tiles[t], p) for t in in_order(square)])
    walls = world.cave_layout(0)
    wall, foot, dark = walls[0][0], walls[9][3], picture(BLACK, 2)
    fire = flames(sheet, world.rom, 4)
    stairs = picture(STAIR_SQUARE, 3)
    roads = world.roads()
    for square, palette in ((wall, 2), (foot, 2)):
        picture(square, palette)
    gfx, palette = look.tiles(sheet), look.palettes(sheet.palettes)
    digits = look.header("gfx", [(0x9300, 0, b"".join(tiles[:10]))])
    look.price_digits(digits)
    for r, e in caves.entrances(world).items():
        if e[0] < FIRST_CAVE:
            continue
        ids = caves.layout(caves.ROAD_STAIRS if r in roads else ())

        def solid(x, y):
            return not (0 <= x < W) or caves_solid(ids[y << 4 | x])
        squares = {}
        for y in range(ROWS):
            for x in range(W):
                s = ids[y << 4 | x]
                if s == FIRE:
                    drawing = fire
                elif s == STAIRS:
                    drawing = stairs
                elif caves_solid(s):          # the top of the wall below shows its spikes
                    drawing = picture(foot if y > 5 and not solid(x, y - 1) else wall, 2)
                else:
                    drawing = dark
                squares[y << 4 | x] = s, drawing
        look.room(5, r, "cave", sheet, gfx, palette, squares)


def caves_solid(square):
    return square == 0xA7 or 0xB0 <= square <= 0xBB or square in (0xE0, 0xE1)


def world_cave_colours(world):
    """The browns and the white of the caves, which change two of the overworld's palettes."""
    data = world.rom.read(*CAVE_PALETTES)
    return tuple(data[4:]), tuple(data[:4])


# --- the levels -----------------------------------------------------------------------

WALL_TILES, FACES = (5, 0x9FA0, 0x4E), (5, 0x9FEE, 60)     # E, W, S, N; 12 tiles for each kind
FACE_KINDS = {"open": 0, "key": 1, "key 2": 1, "shutter": 2, "wall": 3, "bombable": 3, "hole": 4}
# First row and column of a door, and the rows and columns of each of its halves
FACE_AT = {"E": ((9, 28), (11, 28), 2, 3), "W": ((9, 1), (11, 1), 2, 3),
           "S": ((18, 14), (18, 16), 3, 2), "N": ((1, 14), (1, 16), 3, 2)}
# The inner half of the NES's thick wall, made longer in plain places: which of its
# columns and rows each of ours is. -1 is a plain one.
COLUMNS = [*range(2, 14), -1, 14, 15, 16, 17, -1, *range(18, 30)]
ROW_OF = [*range(2, 9), -1, -1, 9, 10, 11, 12, -1, -1, *range(13, 20)]


def nes_walls(rom, doors):
    """The tiles of a NES room's walls, 32x22, with doors of the given kinds."""
    grid = [[0xF6] * 32 for _ in range(22)]
    x, y = 1, 1
    for t in rom.read(*WALL_TILES):
        if t:
            grid[y][x] = t
            grid[21 - y][x] = t + (t != 0xDE and t < 0xE2)
            y += 1
        if not t or y == 11:
            x, y = x + 1, 1
    for y in range(22):                     # the right half is the left one turned round
        for x in range(16):
            t = grid[y][x]
            grid[21 - y][31 - x] = 0xDC if t == 0xDD else t + (0 if t >= 0xE0 else 1 if t >= 0xDC else 2)
    faces = rom.read(FACES[0], FACES[1], 4 * FACES[2])
    for i, side in enumerate("EWSN"):
        first, second, rows, columns = FACE_AT[side]
        part = iter(faces[60 * i + 12 * FACE_KINDS[doors.get(side, "wall")]:])
        for top, left in (first, second):
            for dx in range(columns):
                for dy in range(rows):
                    grid[top + dy][left + dx] = next(part)
    return grid


class Walls:
    """The wall squares of our narrower rooms, for every kind of door."""

    def __init__(self, rom):
        self.rom = rom
        self.plain = nes_walls(rom, {})
        self.known = {}

    def square(self, x, y, doors):
        """The four tiles of a square, top left first and across."""
        key = tuple(sorted(doors.items()))
        if key not in self.known:
            self.known[key] = nes_walls(self.rom, doors)
        out = []
        for j in (0, 1):
            for i in (0, 1):
                row, column = ROW_OF[2 * y + j], COLUMNS[2 * x + i]
                grid = self.known[key]
                if column < 0:
                    grid, column = self.plain, 14
                if row < 0:
                    grid, row = self.plain, 9
                out.append(grid[row][column])
        return out


def level_sheet(world, level):
    pals = colours(world, level)
    return {2: pals[GREY], 3: pals[RED], 4: pals[FIRST], 5: pals[SECOND], 6: FLAME_COLOURS}


def _levels(look, world, levels):
    tiles, walls = patterns(world.rom, False), Walls(world.rom)
    slots = {GREY: 2, RED: 3, FIRST: 4, SECOND: 5}
    sheet = Sheet({})
    fire = flames(sheet, world.rom, 6)
    gfx = look.next["gfx"]
    look.next["gfx"] += 1
    palette = {n: look.palettes(level_sheet(world, n)) for n in range(1, 10)}

    def drawn(numbers, p):
        return sheet.square([(tiles[t], slots[p]) for t in numbers])
    for (group, r), ids in levels.layouts.items():
        level = levels.level_of[group, r]
        if (group, r) in levels.cellars:
            squares = {i: (s, drawn(CELLAR_SQUARES[s], FIRST)) for i, s in enumerate(ids) if i % 16 < W}
            look.room(group, r, "cellar", sheet, gfx, palette[level], squares)
            continue
        room, at = levels.rooms[group, r], levels.places[group, r]
        inner, outer = room["palette_inner"], room["palette_outer"]
        doors = levels.doors_of((group, r))
        if (group, r) in levels.start.values():
            doors["S"] = "open"
        doors = {side: kind if kind in FACE_KINDS else "shutter" for side, kind in doors.items()}
        squares, places, coming = {}, [], {}
        floors = [t for row in room["grid"] for t in row if t[0] in OPEN]
        commonest = max(sorted(set(floors)), key=floors.count)
        floor = drawn(in_order(commonest), inner)
        candle = drawn_candle(sheet, world.rom, slots[inner])
        for y in range(ROWS):
            for x in range(W):
                place = y << 4 | x
                s = ids[place]
                if x in (0, W - 1) or y in (0, ROWS - 1):
                    drawing = drawn(walls.square(x, y, doors), outer)
                elif s == FIRE:
                    drawing = fire
                elif s == TORCH:
                    drawing = candle
                else:
                    square = room["grid"][at["ys"][y - 1]][at["xs"][x - 1]]
                    if 0xE0 <= s <= 0xE6 and square[0] not in OPEN:
                        square = commonest      # the way in is clear in our entrances
                    drawing = drawn(in_order(square), inner)
                squares[place] = s, drawing
        for n, side in enumerate(SIDES):        # what a door can turn into
            x, y = DOOR_AT[side]
            kind, place = doors[side], y << 4 | x
            if kind == "bombable":
                hole = drawn(walls.square(x, y, {side: "hole"}), outer)
                places += [(place, CRACKED + n + 4, hole), (place, FLOOR, hole)]
            elif kind != "wall":
                places.append((place, FLOOR, drawn(walls.square(x, y, {side: "open"}), outer)))
                closed = drawn(walls.square(x, y, {side: "shutter"}), outer)
                if kind not in LOCKS and kind != "open":
                    places.append((place, SHUTTER + n, closed))
        coming[FLOOR] = floor
        coming[STAIRS] = drawn(in_order(STAIR_SQUARE), inner)
        coming[BLOCK] = coming[PUSH_BLOCK] = drawn((0xB0, 0xB2, 0xB1, 0xB3), inner)
        coming[FIRE] = fire
        look.room(group, r, "level", sheet, gfx, palette[level], squares, coming, places)
    look.tiles(sheet, gfx)


def drawn_candle(sheet, rom, palette):
    """An unlit light on the floor of a dark room: the NES's candle, in the room's colours."""
    candle = dots(items.nes_tile(rom, items.ICONS["candle"].where[0]))
    rows = [[2] * 16 for _ in range(16)]
    for y in range(6, 16):                   # without its flame
        for x in range(8):
            if candle[y][x]:
                rows[y][x + 4] = (0, 1, 0, 3)[candle[y][x]]
    return sheet.square([(tile([row[8 * i:8 * i + 8] for row in rows[8 * j:8 * j + 8]]), palette)
                         for j in (0, 1) for i in (0, 1)])


BRICK, RUNG, NOTHING = [0xFA] * 4, [0x6F] * 4, [0x24] * 4
CELLAR_SQUARES = {0x01: NOTHING, 0x18: RUNG, 0x19: RUNG,
                  **dict.fromkeys((0x27, 0x2A, 0x2D, 0x2E, 0x3E), BRICK)}
