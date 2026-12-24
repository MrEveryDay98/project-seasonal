"""Turn NES overworld squares into Seasons metatiles.

Every tile drawn here comes from Seasons' own tilesets, read from the user's ROM
by `art.py`. Cliffs, grass, dirt and lake banks are assembled per 8x8 quarter from
their neighbours, the way the original maps use them.
"""
import hashlib

from .art import Sheet
from .world import COLS, ROWS

DROP = 0                       # NES column left out of every room (docs/design.md)
W = COLS - 1

# Seasons tilesets we draw from: (graphics, unique graphics, layout)
SHEETS = dict(
    main=(0x41, 0x01, 0x00),       # overworld, summer
    grave=(0x41, 0x13, 0x14),      # graveyard
    hut=(0x41, 0x0B, 0x0C),        # Syrup's hut
    north=(0x41, 0x0E, 0x0F),      # Tarm Ruins, north
    desert=(0x41, 0x10, 0x11),     # Samasa Desert
    snake=(0x41, 0x05, 0x05),      # Snake's Remains
)
BASE_GFX = 0x41
ANIMATED = range(0x88, 0x90)       # slots the engine animates: keep in place

# Palette headers per region. All use the same palette numbers for the same jobs.
SUMMER, AUTUMN, GRAVEYARD = range(3)
REGION_PALETTES = [0x11, 0x12, 0x2D]
TRIM, GREEN, BROWN, WATER = 0, 2, 4, 6

# NES square numbers
ROCK = {0x1A, 0x1B, 0x27, 0x32, 0x33, 0x34, 0x35}
WATERS = {0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x15, 0x16, 0x17, 0x18}
FALLS = {0x0F, 0x36}
CAVE, LADDER, BRIDGE, SAND, GRAVES = 0x0C, 0x0A, 0x0B, 0x37, {0x14, 0x29}
TREE, BOULDER, ARMOS = {0x19, 0x28}, {0x13, 0x26}, {0x2A, 0x2B, 0x2C}
GROUNDS = {0x0E, 0x2E, 0x2F, 0x30, 0x31}
STATUES = {0x21, 0x22, 0x23, 0x24, 0x25, 0x2D}
DEAD_TREE = {0x1C, 0x1D, 0x1E, 0x1F, 0x20}
WET = WATERS | FALLS | {BRIDGE}

# Edge pieces: [corner, horizontal edge, vertical edge, fill] metatiles for the
# top-left, top-right, bottom-left and bottom-right quarters.
GRASS = [(0x15, 0x16, 0x18), (0x17, 0x16, 0x19), (0x1A, 0x1B, 0x18), (0x1C, 0x1B, 0x19)]
DIRT = [(0x4D, 0x5F, 0x5D), (0x4E, 0x5F, 0x5E), (0x6D, 0x6F, 0x5D), (0x6E, 0x6F, 0x5E)]
BANK = [(0x05, 0x06, 0x08), (0x07, 0x06, 0x09), (0x0A, 0x0B, 0x08), (0x0C, 0x0B, 0x09)]
# Plateau rim: corner, horizontal, vertical, and the inside of a bend.
RIM = [(0x31, 0x30, 0x52, 0x32), (0x34, 0x30, 0x53, 0x33),
       (0x41, 0x40, 0x52, 0x42), (0x44, 0x40, 0x53, 0x43)]
# Cliff face: left end, middle, right end; the lowest row has its own ends.
FACE, FACE_FOOT = (0x45, 0x54, 0x46), (0x50, 0x54, 0x51)

WALKABLE = GROUNDS | {SAND, LADDER, BRIDGE, 0x0F}

CACTUS = 0x40                  # not a NES square: decor for barren places

# Level entrance: the Snake's Remains door, five squares wide in Seasons, set into
# a three-square block with ordinary cliff edges. Four (sheet, metatile) quarters each.
ENTRANCE = [
    [[("main", 0x31), ("main", 0x30), ("main", 0x50), ("snake", 0xB8)],
     [("main", 0x30), ("main", 0x30), ("snake", 0xB9), ("snake", 0xB9)],
     [("main", 0x30), ("main", 0x34), ("snake", 0xBA), ("main", 0x51)]],
    [[("main", 0x50), ("snake", 0xB3), ("main", 0x50), ("snake", 0xB3)],
     [("snake", 0xEF)] * 4,
     [("snake", 0xB4), ("main", 0x51), ("snake", 0xB4), ("main", 0x51)]]]

# Screen 1F: the wall below the ladder of 0F is false; Link walks through it.
FALSE_WALL = {(0x1F, 7, 0), (0x1F, 7, 1)}

FACE_ROWS = 1                  # how tall every cliff face is, in squares

# The engine's ids for cave mouths: walking up into one triggers a warp. Its upper
# half is solid. The first is the plain hole in the rock, in every region's table.
DOORS, DOOR_COLLISION = (0xE8, 0xEA, 0xE9, 0xED, 0xE6, 0xE7, 0xEE, 0xEF), 0x0C

# Ids the engine gives a meaning to. Water: thrown things sink and river Zoras come
# up in it. Gravestone: a Ghini comes out when Link pushes it.
WATER_IDS, GRAVE_ID = (0xFD, 0xFA), 0xD5

STAIRS = 0xE7                  # stairs in the ground, for secrets that open later
FIRST_CAVE = 0x10              # NES cave numbers below this are the levels
FALLS_FOOT = 0x0F              # the NES lets Link step in here; one hides a cave

# Metatile ids by behaviour. INERT ids do nothing special in the engine, so they
# suit anything that is only solid or only open.
DIGGABLE = [0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F,
            0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x1C,
            0x1D, 0x1E, 0x4D, 0x4E, 0x5D, 0x5E, 0x5F, 0x6D, 0x6E, 0x6F, 0xAF, 0xBF]
INERT = (list(range(0x30, 0x4D)) + [0x50, 0x51, 0x52, 0x53, 0x55, 0x56, 0x57]
         + list(range(0x59, 0x5D)) + list(range(0x60, 0x6D)) + list(range(0x70, 0x7B))
         + list(range(0x80, 0x94)) + [0x97, 0x98, 0x99, 0x9B] + list(range(0x9D, 0xAF))
         + list(range(0xB0, 0xBF)) + [0x00, 0x02, 0x03, 0x1F, 0x21, 0x22, 0x23, 0x24])


def scatter(*key):
    """A repeatable random-looking byte for a map position."""
    return hashlib.md5(bytes(key)).digest()[0]


class Tileset:
    def __init__(self, world, gb):
        self.world = world
        self.sheets = {k: Sheet(gb, *v) for k, v in SHEETS.items()}
        self.index = {}
        for i in range(56):
            self.index.setdefault(world._ow_square(i)[1], i)
        # First match wins for look-alikes except the black square, where the
        # walkable one is the cave mouth.
        self.index[world._ow_square(CAVE)[1]] = CAVE
        self.rooms = [world.overworld_room(r) for r in range(0x80)]
        self.grid = [[[self.index[s] for s in row[DROP + 1:]] for row in r["grid"]]
                     for r in self.rooms]
        self.map = [[self.grid[y // ROWS * 16 + x // W][y % ROWS][x % W]
                     for x in range(16 * W)] for y in range(8 * ROWS)]
        self.nes = [list(row) for row in self.map]
        self.doors = {(x, y) for y in range(8 * ROWS) for x in range(16 * W)
                      if self.map[y][x] in (CAVE, FALLS_FOOT)
                      and self.rooms[self.room_at(x, y)]["cave"]}
        self.secret = {(r % 16 * W + x - DROP - 1, r // 16 * ROWS + y): kind
                       for r in range(0x80) for x, y, kind in self.rooms[r]["special"]}
        self.works = {at for at in self.secret if world.in_this_quest(self.room_at(*at))}
        self._close_sides()
        self._square_corners()
        self.regions = [self._region(r) for r in range(0x80)]
        self._decorate()
        for r in range(0x80):          # a marked rock slides over one patch of bare soil
            for x, y in self._bare(r):
                self.map[y][x] = self.nes[y][x]
                self.patch.add((x, y))
        self._classify()
        # One metatile table per region; tile graphics are shared by all.
        self.metatiles = [{} for _ in REGION_PALETTES]
        self.collision = [bytearray(256) for _ in REGION_PALETTES]
        self.ours = [set() for _ in REGION_PALETTES]       # ids of cacti
        self.pools = [(list(DIGGABLE), list(INERT), list(DOORS[1:])) for _ in REGION_PALETTES]
        self.tiles = {}            # (tile bytes) -> True, in order of first use
        for table, collision in zip(self.metatiles, self.collision):
            table[True, False, tuple(self.whole("main", DOORS[0]))] = DOORS[0]
            collision[DOORS[0]] = DOOR_COLLISION
            table[True, False, tuple(self.whole("main", STAIRS))] = STAIRS
        self.layouts = [self._room(r) for r in range(0x80)]
        self._assign_slots()

    # --- reading the NES map -------------------------------------------------

    def _open(self, x, y):
        return (x, y) in self.doors or self.at(x, y) in WALKABLE

    def reveal(self, room):
        """Where in our rooms a screen's secret appears. The NES puts two stairs in the
        middle of a cliff or a wood; ours are on the nearest ground beside it."""
        kind, (x, y), _ = self.world.entrance(room)
        x -= DROP + 1
        ox, oy = room % 16 * W, room // 16 * ROWS
        if kind == "push rock" and self.nes[oy + y][ox + x] not in GROUNDS:
            x, y = next((a, b) for a, b in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                        if self.nes[oy + b][ox + a] in GROUNDS)
        return x, y

    def _bare(self, room):
        entrance = self.world.entrance(room)
        if not entrance or entrance[0] != "push rock":
            return
        ox, oy = room % 16 * W, room // 16 * ROWS
        x, y = self.reveal(room)
        yield ox + x, oy + y
        for (x, y), kind in self.secret.items():
            if kind == "push rock" and self.room_at(x, y) == room:
                yield x, y - 1
                yield x, y + 1

    def _close_sides(self):
        """Put back side walls that were lost with the dropped column.

        Where the screen to the left (or the edge of the map) is solid, the dropped column
        was this screen's own wall. Without it, walking left would scroll the
        player into the solid square, so the wall takes the next column.
        """
        for y in range(8 * ROWS):
            for x in range(0, 16 * W, W):   # the map's west edge included
                row = self.rooms[self.room_at(x, y)]["grid"][y % ROWS]
                lost = self.index[row[DROP]]
                if self._open(x, y) and not self._open(x - 1, y) and lost not in WALKABLE:
                    self.map[y][x] = lost

    def _decorate(self):
        """Break up large empty stretches of ground, as Seasons does.

        `patch` holds squares of other ground: grass in the graveyard, pale tufts
        elsewhere. They are only looks. Cacti are solid, so they only stand where every
        square around them is open.
        """
        w, h = 16 * W, 8 * ROWS
        plain = GROUNDS | {SAND}

        def free(x, y):
            return all(self.at(x + i, y + j) in plain for i in (-1, 0, 1) for j in (-1, 0, 1))

        def soft(x, y):               # grass may run right up to a headstone
            if 0 <= x < w and 0 <= y < h and self.regions[self.room_at(x, y)] == GRAVEYARD:
                return self.map[y][x] in plain
            return free(x, y)
        self.patch = set()
        for cy in range(0, h, 4):
            for cx in range(0, w, 5):
                if scatter(cx, cy, 4) % 5 > 2:
                    continue
                x0, y0 = cx + scatter(cx, cy, 5) % 5, cy + scatter(cx, cy, 6) % 4
                rx, ry = 1.6 + scatter(cx, cy, 7) % 3 * .6, 1.2 + scatter(cx, cy, 8) % 3 * .5
                self.patch |= {(x, y) for x in range(x0 - 4, x0 + 5) for y in range(y0 - 3, y0 + 4)
                               if ((x - x0) / rx) ** 2 + ((y - y0) / ry) ** 2 <= 1 and soft(x, y)}
        # Fill holes and notches, then drop anything less than two squares thick.
        for _ in range(2):
            self.patch |= {(x, y) for y in range(h) for x in range(w)
                           if self.map[y][x] in plain and (x, y) not in self.patch
                           and sum(p in self.patch for p in
                                   ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))) > 2}
        blocks = [[(x + i, y + j) for i in (0, 1) for j in (0, 1)] for x, y in self.patch]
        self.patch = {p for b in blocks if all(q in self.patch for q in b) for p in b}
        for y in range(2, h - 2):
            for x in range(2, w - 2):
                if self.map[y][x] == SAND and free(x, y) and 1 < x % W < W - 2 \
                        and 1 < y % ROWS < ROWS - 2 and scatter(x, y, 10) % 12 == 0 \
                        and scatter(x, y, 11) % 4:
                    self.map[y][x] = CACTUS

    def _square_corners(self):
        """Open up single squares of rock tucked into the corners of a clearing.

        The NES rounds its corners with them. Seasons never does: its cliffs turn
        at right angles, and it has no art for a cliff one square wide and deep.
        Only opens dead corners, so no route changes. Squares beside caves,
        stairs and secrets stay as they are, and so do those that would leave an
        opening onto something solid on the next screen.
        """
        def rock(*squares):
            return all(self.at(*p) in ROCK for p in squares)

        def clear(*squares):
            return all(self.at(*p) in GROUNDS | {SAND} for p in squares)

        for y in range(1, 8 * ROWS - 1):
            for x in range(1, 16 * W - 1):
                beside = [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
                if not rock((x, y)) or self.secret.keys() & {(x, y), *beside} \
                        or any(self.at(*p) in {CAVE, LADDER, BRIDGE} for p in beside) \
                        or any(self.room_at(*p) != self.room_at(x, y) and not self._open(*p)
                               for p in beside):
                    continue
                for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                    if clear((x + dx, y), (x, y + dy)) \
                            and self.at(x + dx, y + dy) in GROUNDS | {SAND} | GRAVES \
                            and rock((x - dx, y), (x, y - dy), (x - dx, y + dy)) \
                            and self.at(x + dx, y - dy) in ROCK | {CAVE}:
                        self.map[y][x] = self.map[y + dy][x]
                        break
        # Rock nubs across an open screen edge would trap whoever walks over it.
        for y in range(1, 8 * ROWS - 1):
            for right in range(W, 16 * W, W):
                for x, d in ((right, 1), (right - 1, -1)):
                    beyond = next((j for j in (-1, 1) if clear((x, y + j), (x - d, y))), 0)
                    if rock((x, y)) and beyond:
                        nub = [(x, y)]
                        if rock((x + d, y)) and clear((x + 2 * d, y), (x + d, y + beyond)):
                            nub.append((x + d, y))
                        for a, b in nub:
                            self.map[b][a] = self.map[y + beyond][x]
        # A block two squares wide whose foot is one square: finish the block.
        for y in range(2, 8 * ROWS - 2):
            for x in range(2, 16 * W - 2):
                for d in (-1, 1):
                    if rock((x, y), (x, y - 1), (x + d, y - 1)) and 0 < (x + d) % W < W - 1 \
                            and not self._open(x - d, y) and not rock((x - d, y)) \
                            and not rock((x - d, y - 1)) and not rock((x, y + 1)) \
                            and clear((x + d, y), (x + 2 * d, y - 1), (x + 2 * d, y),
                                      (x + d, y + 1), (x + 2 * d, y + 1)) and y % ROWS < ROWS - 1:
                        self.map[y][x + d] = self.map[y][x]

    def _region(self, room):
        r = self.rooms[room]
        if r["palette_outer"] == 0 and r["palette_inner"] == 0:
            return GRAVEYARD
        if room % 16 > 3 or room < 0x40:
            return SUMMER          # the brown woods are all in the west
        trees = [self._nes_palette(room, x, y) for y in range(ROWS) for x in range(W)
                 if self.grid[room][y][x] in TREE]
        return AUTUMN if trees.count(3) * 2 > len(trees) else SUMMER

    def _nes_palette(self, room, x, y):
        inner = 2 <= x + 1 <= 13 and 2 <= y <= 8
        return self.rooms[room]["palette_inner" if inner else "palette_outer"]

    def at(self, x, y):
        """NES square at a map position, or None off the map."""
        return self.map[y][x] if 0 <= x < 16 * W and 0 <= y < 8 * ROWS else None

    def room_at(self, x, y):
        return y // ROWS * 16 + x // W

    def _wooded(self, x, y):
        """Whether this part of the map is forest rather than mountain."""
        room = self.room_at(x, y)
        r = self.rooms[room]
        return 2 in (r["palette_outer"], r["palette_inner"]) or self.regions[room] == AUTUMN

    def _rock_at(self, x, y):
        s = self.at(x, y)
        return s in ROCK or s == CAVE and self.at(x, y - 1) in ROCK | {None}

    def _classify(self):
        w, h = 16 * W, 8 * ROWS
        rock = {(x, y) for y in range(h) for x in range(w) if self._rock_at(x, y)}
        self.rock = rock
        # Every cliff shows the same height of face, so its rim follows its foot.
        self.face = {(x, y) for x, y in rock
                     if any(y + k < h and (x, y + k) not in rock for k in range(1, FACE_ROWS + 1))}
        top = rock - self.face
        for x, y in sorted(top):     # knobs too small for a rim are plain rock
            if (x - 1, y) in top or (x + 1, y) in top:
                continue
            a = b = y
            while (x, a - 1) in top:
                a -= 1
            while (x, b + 1) in top:
                b += 1
            if b - a < 2 and b + 1 < h and (x, b + 1) in self.face:
                self.face.add((x, y))
        self.top = rock - self.face
        self.water = {(x, y) for y in range(h) for x in range(w) if self.map[y][x] in WET}
        # Pair trees up into Seasons' big round ones, then plant plateaus.
        self.big = {}
        trees = {(x, y) for y in range(h) for x in range(w)
                 if self.map[y][x] in TREE and (x, y) not in self.secret}
        self._plant(trees)
        self.inner = {(x, y) for x, y in self.top
                      if self.regions[self.room_at(x, y)] != GRAVEYARD and all((x + i, y + j) in self.top or not (0 <= x + i < w and 0 <= y + j < h)
                         for i in (-1, 0, 1) for j in (-1, 0, 1))}
        # Forest plateaus: a few big trees, some bushes, and flowery grass.
        woods = {p for p in self.inner if self._wooded(*p)}
        self._plant(woods, lambda x, y: scatter(x, y, 1) % 5 < 2)
        self.bushes = {p for p in woods if p not in self.big and scatter(*p, 2) % 6 == 0}
        self.ground = {}
        for y in range(h):
            for x in range(w):
                self.ground[x, y] = self._ground_kind(x, y)

    def _plant(self, spots, chosen=lambda x, y: True):
        for x, y in sorted(spots, key=lambda p: (p[1], p[0])):
            block = [(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)]
            regions = {self.regions[self.room_at(*p)] for p in block if p in spots}
            if len(regions) == 1 and all(p in spots and p not in self.big for p in block) and chosen(x, y):
                for q, p in enumerate(block):
                    self.big[p] = q

    def _ground_kind(self, x, y):
        s, room = self.map[y][x], self.room_at(x, y)
        if s == SAND:
            return "pale" if (x, y) in self.patch else "sand"
        if self.regions[room] == GRAVEYARD:
            return "turf" if (x, y) in self.patch else "paving"
        if (x, y) in self.big or (x, y) in self.bushes:
            return None
        if (x, y) in self.top:       # go by the surroundings, not one screen's edge
            near = [self._wooded(x + i, y + j) for i in range(-2, 3) for j in range(-2, 3)
                    if (x + i, y + j) in self.top]
            return "grass" if sum(near) * 2 > len(near) else "dirt"
        if s not in GROUNDS:
            return None
        if any((x + i, y + j) in self.water for i in (-1, 0, 1) for j in (-1, 0, 1)):
            return "bank"
        if (x, y) in self.patch:
            return "pale"
        return "grass" if self._wooded(x, y) else "dirt"

    # --- drawing ---------------------------------------------------------------

    def q(self, sheet, metatile, quarter, pal=None, light=False):
        """One quarter of a Seasons metatile as (tile key, attributes).

        `light` moves the dark colors one step up: black to brown, brown to tan."""
        slot, data, attr = self.sheets[sheet].quad(metatile, quarter)
        if light:
            data = bytes(b for lo, hi in zip(data[::2], data[1::2]) for b in (lo ^ hi, lo & hi))
        if slot in ANIMATED:
            key = slot
        else:
            key = data
            self.tiles.setdefault(data, True)
        attr &= 0x67
        if pal is not None:
            attr = attr & 0x60 | pal
        return key, attr

    def whole(self, sheet, metatile, pal=None):
        return [self.q(sheet, metatile, i, pal) for i in range(4)]

    def _edged(self, x, y, pieces, fill, same):
        out = []
        for i in range(4):
            dx, dy = i % 2 * 2 - 1, i // 2 * 2 - 1
            v, h = same(x, y + dy), same(x + dx, y)
            m = fill if v and h else pieces[i][2 if v else 1 if h else 0]
            out.append(self.q("main", m, i))
        return out

    def _ground(self, x, y):
        kind = self.ground[x, y]
        noise = scatter(x, y)

        def same(a, b):
            if not (0 <= a < 16 * W and 0 <= b < 8 * ROWS):
                return True
            k = self.ground[a, b]
            if k is None:         # objects sit in a pale patch; walls do not
                planted = (a, b) in self.big or (a, b) in self.bushes
                return self.map[b][a] in {CAVE, LADDER} or (a, b) in self.rock and not planted
            return k == kind or (a, b) in self.rock or kind == "dirt" and k == "sand"
        if kind == "bank":
            def dry(a, b):
                return (a, b) not in self.water or self.at(a, b) == BRIDGE
            return self._edged(x, y, BANK, 0x04, dry)
        if kind == "grass":
            flowers = 3 if (x, y) in self.inner else 24
            fill = 0x0D if noise % flowers == 0 else 0x0E if noise % 3 == 0 else 0x01
            return self._edged(x, y, GRASS, fill, same)
        if kind == "dirt":
            return self._edged(x, y, DIRT, 0x0F if noise % 4 == 0 else 0x11, same)
        if kind == "paving":
            return self.whole("grave", 0x2B)
        if kind == "turf":
            return self.whole("main", 0x0E if noise % 3 == 0 else 0x01)
        if kind == "sand":
            return self.whole("desert", 0xAF)
        if kind == "pale":
            return self.whole("main", 0x04 if noise % 2 else 0x00)
        return self.whole("main", 0x04)

    def _plateau(self, x, y):
        """Plateau top: rim outside, red and cream trim, ground inside."""
        def same(a, b):
            return (a, b) in self.top or not (0 <= a < 16 * W and 0 <= b < 8 * ROWS)
        ground, out = None, []
        for i in range(4):
            dx, dy = i % 2 * 2 - 1, i // 2 * 2 - 1
            v, h, d = same(x, y + dy), same(x + dx, y), same(x + dx, y + dy)
            corner, horiz, vert, bend = RIM[i]
            if not (v and h):
                m = corner if not v and not h else vert if v else horiz
            elif not d:
                m = bend
            else:
                # Inside quarter: trim belongs to the rim on the far side.
                v2, h2 = same(x, y - dy), same(x - dx, y)
                far = RIM[(1 - i // 2) * 2 + i % 2], RIM[i // 2 * 2 + 1 - i % 2], RIM[3 - i]
                if not v2 and not h2:
                    m = far[2][0]
                elif not v2:
                    m = far[0][1]
                elif not h2:
                    m = far[1][2]
                elif not same(x - dx, y - dy):
                    m = far[2][3]
                elif not same(x + dx, y - dy):
                    m = far[0][3]
                elif not same(x - dx, y + dy):
                    m = far[1][3]
                else:
                    ground = ground or self._ground(x, y)
                    out.append(ground[i])
                    continue
            out.append(self.q("main", m, i))
        return out

    def _foot(self, x, y):
        """Row where the cliff face at this square meets the ground."""
        while (x, y + 1) in self.face:
            y += 1
        return y

    def _cliff(self, x, y):
        """Cliff face. It is capped where it meets open ground, and runs straight
        into a side wall. Parts that stand further forward (their foot is lower)
        keep their own edges all the way down, so depth reads correctly."""
        out, foot = [], self._foot(x, y)
        for i in range(4):
            side = x + i % 2 * 2 - 1
            end = side in range(16 * W) and (
                (side, y) not in self.rock or (side, y) in self.face and self._foot(side, y) != foot)
            row = FACE_FOOT if y == foot else FACE
            piece = row[i % 2 * 2 if end else 1]
            if i < 2 and y > 0 and (x, y - 1) not in self.rock:   # rounded cap
                piece = RIM[i][0 if end else 1]
            out.append(self.q("main", piece, i))
        return out

    def _structure(self, x, y):
        """Entrances and the statues or dead trees that go with them."""
        s = self.map[y][x]
        group = STATUES if s in STATUES or self.at(x, y - 1) in STATUES else DEAD_TREE
        inside = group | {CAVE}
        top = y if self.at(x, y - 1) not in group else y - 1
        left = x
        while self.at(left - 1, top) in inside and left > x - 4 \
                and self.at(left, top) not in (0x21, 0x1C):
            left -= 1
        width = 1
        while self.at(left + width, top) in inside and self.at(left + width, top) not in (0x21, 0x1C):
            width += 1
        col, row = x - left, y - top
        if width >= 3:
            if group is DEAD_TREE:
                return self.whole("hut", (0xA0, 0xA1, 0xA2, 0xB0, 0xED, 0xB2)[row * 3 + col])
            if width == 4:            # the double-width entrance
                if col == 0:
                    return self.whole("north", 0xB7 if row else 0xA7)
                col -= 1
            return [self.q(*piece, i) for i, piece in enumerate(ENTRANCE[row][col])]
        if group is DEAD_TREE and width == 1:     # half of it was cropped off
            return self.whole("main", 0xCB)
        if group is DEAD_TREE:
            return self.whole("grave", (0xA1, 0xA2, 0xB1, 0xB2)[row * 2 + col % 2], BROWN)
        return self.whole("north", 0xB7 if row else 0xA7)

    def _leads(self, x, y):
        """Whether Link can stand here, false walls included."""
        return self._open(x, y) or self._false_wall(x, y)

    def _false_wall(self, x, y):
        return (self.room_at(x, y), x % W, y % ROWS) in FALSE_WALL

    def walkable(self, x, y):
        """Whether a square ends up open in the game."""
        return self._leads(x, y)

    def _square(self, x, y):
        """(can walk, can dig, four quarters)"""
        walk, dig, quarters = self._art(x, y)
        return self.walkable(x, y), dig and walk, quarters

    def _art(self, x, y):
        if (x, y) in self.works and self.secret[x, y] == "bombable wall":
            return False, False, self.whole("main", 0xE2)
        if (x, y) in self.works and self.secret[x, y] == "burnable tree":
            return False, False, [self.q("main", 0xCB, i, BROWN, light=i < 2) for i in range(4)]
        if self.map[y][x] == CACTUS:
            return False, False, self.whole("desert", 0xBC)
        s, at = self.map[y][x], (x, y)
        if s in ROCK or s == CAVE and at in self.rock:
            if s == CAVE:          # solid until there is a cave behind it
                return at in self.doors, False, self.whole("main", DOORS[0])
            if at in self.big:
                return False, False, self._big_tree(at)
            if at in self.bushes:
                return False, False, self.whole("main", 0xC4)
            if at in self.inner:   # mountain tops: bare ground, a few boulders
                boulder = scatter(x, y, 0) % 6 == 0 and not self._wooded(x, y)
                return False, False, self.whole("main", 0x64) if boulder else self._ground(x, y)
            return False, False, self._plateau(x, y) if at in self.top else self._cliff(x, y)
        if s in WATERS:
            deep = all((x + i, y + j) in self.water or self.at(x + i, y + j) is None
                       for i in range(-2, 3) for j in range(-2, 3))
            return False, False, self.whole("main", 0xFA if deep else 0xFD)
        if s in FALLS:
            return s == FALLS_FOOT, False, self.whole("main", 0xFE if s == FALLS_FOOT else 0xFF)
        if s in GROUNDS:
            return True, self.ground[at] != "paving", self._ground(x, y)
        if s == SAND:
            return True, True, self._ground(x, y)
        if s in TREE:
            return False, False, self._big_tree(at) if at in self.big else self.whole("main", 0xCB)
        if s in BOULDER:
            return False, False, self.whole("main", 0xC0)
        if s in ARMOS:
            return False, False, self.whole("main", 0x9C)
        if s in GRAVES:
            return False, False, self.whole("grave", 0xD5)
        if s == LADDER:
            return True, False, self.whole("main", 0xD0)
        if s == BRIDGE:
            t = 0x2D if self.at(x, y - 1) != BRIDGE else 0x2E
            b = 0x2E if self.at(x, y + 1) != BRIDGE else 0x2D
            return True, False, [self.q("main", t, 0), self.q("main", t, 1),
                                 self.q("main", b, 2), self.q("main", b, 3)]
        if s in STATUES | DEAD_TREE or s == CAVE:
            return at in self.doors, False, self._structure(x, y)
        raise ValueError(f"no art for NES square {s:02x}")

    def _big_tree(self, at):
        return self.whole("main", (0x70, 0x71, 0x80, 0x81)[self.big[at]])

    def _room(self, room):
        region, rows = self.regions[room], []
        table, collision = self.metatiles[region], self.collision[region]
        digs, inert, doors = self.pools[region]
        for y in range(ROWS):
            row = bytearray(16)
            for x in range(W):
                walk, dig, quads = self._square(room % 16 * W + x, room // 16 * ROWS + y)
                key = walk, dig, tuple(quads)
                if key not in table:
                    at = room % 16 * W + x, room // 16 * ROWS + y
                    door = at in self.doors
                    pool = doors if door else digs if dig and digs else inert
                    if self.at(*at) in WATERS and not walk:
                        pool = [i for i in WATER_IDS if i not in table.values()]
                    elif self.at(*at) in GRAVES:
                        pool = [GRAVE_ID]
                    if not pool:
                        raise ValueError("out of metatile ids")
                    table[key] = pool.pop(0)
                    collision[table[key]] = DOOR_COLLISION if door else 0 if walk else 0x0F
                row[x] = table[key]
                if self.map[room // 16 * ROWS + y][room % 16 * W + x] == CACTUS:
                    self.ours[region].add(table[key])
            rows.append(bytes(row))
        return b"".join(rows)

    def _assign_slots(self):
        """Reuse tiles the base graphics already load; put the rest in free slots."""
        base = self.sheets["main"].vram
        where = {}
        for slot, data in base.items():
            # The village tiles at $60-$7F are not part of the base we rely on.
            if slot not in ANIMATED and not 0x60 <= slot < 0x80:
                where.setdefault(data, slot)
        kept = {where[t] for t in self.tiles if t in where}
        free = [s for s in list(range(0x60, 0x80)) + list(range(0x60)) + list(range(0x80, 0x100))
                if s not in kept and s not in ANIMATED]
        extra = [t for t in self.tiles if t not in where]
        if len(extra) > len(free):
            raise ValueError(f"{len(extra)} tiles for {len(free)} slots")
        self.gfx = dict(zip(free, extra))
        self.slot = {t: where[t] for t in self.tiles if t in where}
        self.slot.update((t, s) for s, t in self.gfx.items())
        # The game draws what Link pushes from the ground's own tiles: a column of two and the
        # next column, from an even number that sprites can reach. So the gravestone has a set.
        spare = [s for s in free[len(extra):] if s >= 0x80]
        self.stone = next(s for s in spare if s % 2 == 0 and {s + 1, s + 2, s + 3} <= set(spare))
        grave = next(q for table in self.metatiles for (_, _, q), i in table.items() if i == GRAVE_ID)
        for s, n in zip((0, 1, 2, 3), (0, 2, 1, 3)):
            tile, attr = grave[n]
            self.gfx[self.stone + s] = _turned(tile, attr)

    def open_collision(self, region):
        """What stops Link in the NES look: all but the things that we added."""
        out = bytearray(self.collision[region])
        for i in self.ours[region]:
            out[i] = 0
        return out

    def mappings(self, region):
        """The engine's 2 KiB metatile table for one region."""
        out = bytearray(2048)
        for (_, _, quads), i in self.metatiles[region].items():
            if i == GRAVE_ID:
                quads = [(self.stone + s, attr & ~0x60) for s, (_, attr) in zip((0, 2, 1, 3), quads)]
            for n, (t, attr) in enumerate(quads):
                out[i * 8 + n] = t if isinstance(t, int) else self.slot[t]
                out[i * 8 + 4 + n] = attr | 0x08         # VRAM bank 1
        return bytes(out)


def _turned(tile, attr):
    """The tile as it looks with these attributes: 0x20 mirrored, 0x40 upside down."""
    rows = [tile[i:i + 2] for i in range(0, 16, 2)]
    if attr & 0x40:
        rows.reverse()
    if attr & 0x20:
        rows = [bytes(int(f"{b:08b}"[::-1], 2) for b in row) for row in rows]
    return b"".join(rows)


def compress_layouts(layouts):
    """Seasons' large-room format: a 4 KiB dictionary plus a stream per room.

    Flag bytes (low bit first) choose between a literal and a dictionary run
    of 3-18 bytes. The game only buffers 176 bytes per room, so the dictionary is
    filled with rows from whichever rooms still do not fit."""
    limit = ROWS * 16
    counts = {}
    for l in layouts:
        for y in range(ROWS):
            row = l[y * 16:y * 16 + 16]
            counts[row] = counts.get(row, 0) + 1
    chosen = [r for r in sorted(counts, key=lambda r: (-counts[r], r)) if counts[r] > 2][:96]
    while True:
        dictionary = b"".join(chosen)
        streams = [_compress(l, dictionary) for l in layouts]
        tight = [i for i, s in enumerate(streams) if len(s) > limit]
        if not tight:
            return dictionary.ljust(0x1000, b"\0"), streams
        for i in tight:
            rows = [layouts[i][y * 16:y * 16 + 16] for y in range(ROWS)]
            rows = [r for r in rows if r not in chosen]
            chosen.append(max(rows, key=lambda r: (counts[r], len(_compress(r, dictionary)))))
        if len(chosen) > 256:
            raise ValueError("room layouts do not fit the game's buffer")


def _compress(layout, dictionary):
    items, pos = [], 0
    while pos < len(layout):
        n = min(18, len(layout) - pos)
        while n >= 3 and dictionary.find(layout[pos:pos + n]) < 0:
            n -= 1
        if n >= 3:
            at = dictionary.find(layout[pos:pos + n])
            items.append((1, bytes((at & 0xFF, at >> 8 | (n - 3) << 4))))
        else:
            n = 1
            items.append((0, layout[pos:pos + 1]))
        pos += n
    out = bytearray()
    for i in range(0, len(items), 8):
        out.append(sum(f << k for k, (f, _) in enumerate(items[i:i + 8])))
        out += b"".join(b for _, b in items[i:i + 8])
    return bytes(out)


def decompress_layout(dictionary, stream):
    out, i = bytearray(), 0
    while True:
        flags = stream[i]
        i += 1
        for k in range(8):
            if flags >> k & 1:
                at, n = stream[i] | (stream[i + 1] & 15) << 8, (stream[i + 1] >> 4) + 3
                out += dictionary[at:at + n]
                i += 2
            else:
                out.append(stream[i])
                i += 1
            if len(out) >= ROWS * 16:
                return bytes(out[:ROWS * 16])
