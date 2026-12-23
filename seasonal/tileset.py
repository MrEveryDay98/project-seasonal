"""Turn NES overworld squares into Game Boy metatiles.

Graphics come from three places: Seasons' own overworld tiles, NES tiles for
things Seasons has no equivalent of, and a few shoreline tiles drawn here.
Mountains and water are drawn per 8x8 quadrant from their neighbours, so the
edges use Seasons' cliff art.
"""
import zlib

from .render import NES, tile_pixels
from .world import COLS, ROWS

DROP = 0                       # NES column left out of every room (docs/design.md)
W = COLS - 1

# Background palettes 2-7, four RGB555 colours each, light to dark.
GROUND = (31, 29, 16)
PALETTES = [
    [GROUND, (12, 26, 6), (2, 14, 4), (0, 0, 0)],        # 2 green
    [GROUND, (3, 12, 31), (0, 3, 17), (0, 0, 0)],        # 3 shoreline
    [GROUND, (24, 17, 4), (14, 9, 4), (0, 0, 0)],        # 4 brown
    [GROUND, (29, 15, 4), (17, 6, 2), (0, 0, 0)],        # 5 autumn
    [(31, 31, 22), (3, 12, 31), (0, 3, 17), (0, 0, 0)],  # 6 water
    [(24, 24, 23), (17, 17, 18), (9, 9, 11), (0, 0, 0)],  # 7 grey
]
GREEN, SHORE, BROWN, AUTUMN, WATER, GREY = range(2, 8)
TERRAIN_PAL = {0: GREY, 1: BROWN, 2: GREEN, 3: BROWN}     # by NES palette
TREE_PAL = {0: GREY, 1: AUTUMN, 2: GREEN, 3: AUTUMN}

BANK1, FLIPX, FLIPY = 0x08, 0x20, 0x40

# NES square indexes
ROCK = {0x1A, 0x1B, 0x27, 0x32, 0x33, 0x34, 0x35}
WATERS = {0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x15, 0x16, 0x17, 0x18}
FALLS = {0x0F, 0x36}
CAVE, LADDER, BRIDGE, SAND = 0x0C, 0x0A, 0x0B, 0x37
TREE, BOULDER = {0x19, 0x28}, {0x13, 0x26}
GROUNDS = {0x0E, 0x2E, 0x2F, 0x30, 0x31}

# Cliff quadrants in Seasons' overworld tiles, for the top-left/bottom-left
# quadrant; right-hand ones are mirrored. (tile, flags)
_CLIFF = {
    ("t", "fill"): (0x83, 0), ("b", "fill"): (0x83, 0),
    ("t", "side"): (0x07, FLIPY), ("b", "side"): (0x07, 0),
    ("t", "edge"): (0x19, 0), ("b", "edge"): (0x17, 0),
    ("t", "corner"): (0x18, 0), ("b", "corner"): (0x15, 0),
    ("t", "inner"): (0x08, 0), ("b", "inner"): (0x09, FLIPX),
}
# Metatile ids whose built-in behaviour suits each use. Everything in SOLID is
# absent from Seasons' overworld tables, so it is just a wall.
GROUND_IDS = [0x04, 0x05, 0x06, 0x07, 0x08, 0x09]          # can be dug
SAND_IDS = [0x11, 0x12]
FLOOR_IDS = [0x00, 0x02, 0x03, 0x1F, 0x21, 0x22, 0x23, 0x24]  # walkable, no digging
SOLID_IDS = (list(range(0x30, 0x4D)) + [0x50, 0x51, 0x52, 0x53, 0x55, 0x56, 0x57]
             + list(range(0x59, 0x5D)) + list(range(0x60, 0x6D)) + list(range(0x70, 0x7B))
             + list(range(0x80, 0x94)) + [0x97, 0x98, 0x99, 0x9B] + list(range(0x9D, 0xAF))
             + list(range(0xB0, 0xBF)))
ANIMATED_SLOTS = set(range(0x88, 0x90))


def rgb555(c):
    return (c[0] | c[1] << 5 | c[2] << 10).to_bytes(2, "little")


def encode_2bpp(px):
    out = bytearray()
    for row in px:
        lo = hi = 0
        for v in row:
            lo, hi = lo << 1 | v & 1, hi << 1 | v >> 1
        out += bytes((lo, hi))
    return bytes(out)


def _shore_tiles():
    """8x8 water with a bank along the top, the left, both, or just the corner."""
    wobble = [0, 0, 1, 1, 1, 0, 0, 1]

    def make(depth):
        px = []
        for y in range(8):
            row = []
            for x in range(8):
                d = depth(x, y)
                row.append(0 if d < 2 else 3 if d < 3 else 2 if d < 4 else 1)
            px.append(row)
        return px
    top = make(lambda x, y: y + wobble[x])
    left = make(lambda x, y: x + wobble[y])
    corner = make(lambda x, y: min(x, y) - max(0, 3 - (x + y) // 2) + 1)
    inner = make(lambda x, y: max(x, y) + 1)
    return dict(edge=top, side=left, corner=corner, inner=inner)


class Tileset:
    def __init__(self, world):
        self.world = world
        self.index = {}
        for i in range(56):
            self.index.setdefault(world._ow_square(i)[1], i)
        # First match wins for look-alikes except the black square, where the
        # walkable one is the cave mouth.
        self.index[world._ow_square(0x0C)[1]] = CAVE
        self.rooms = [world.overworld_room(r) for r in range(0x80)]
        self.grid = [[[self.index[s] for s in row[DROP + 1:]] for row in r["grid"]]
                     for r in self.rooms]
        colors = world.levels[0][3:35]
        self.nes_pixels = tile_pixels(world.rom, True)
        # NES colour index -> Game Boy index, by brightness, for each palette.
        self.shade = {}
        for p in range(4):
            lum = [sum(NES[(colors[p * 4 + i] & 63) * 3:][:3]) for i in range(4)]
            order = sorted(range(4), key=lambda i: -lum[i])
            self.shade[p] = [order.index(i) for i in range(4)]
        self.custom = {}      # name -> pixels, needing a tile slot
        self.metatiles = {}   # quadrants -> id
        self.collision = bytearray(256)
        self.pools = dict(ground=list(GROUND_IDS), sand=list(SAND_IDS),
                          floor=list(FLOOR_IDS), solid=list(SOLID_IDS))
        self.layouts = [self._room(r) for r in range(0x80)]

    def at(self, room, x, y):
        """Square index at a position that may run into a neighbouring room."""
        gx, gy = room % 16 * W + x, room // 16 * ROWS + y
        if not (0 <= gx < 16 * W and 0 <= gy < 8 * ROWS):
            return None
        return self.grid[gy // ROWS * 16 + gx // W][gy % ROWS][gx % W]

    def _terrain(self, room, x, y, same, piece):
        quads = []
        for v, dy in (("t", -1), ("b", 1)):
            for dx in (-1, 1):
                n, h, d = (self.at(room, x + ox, y + oy) for ox, oy in
                           ((0, dy), (dx, 0), (dx, dy)))
                n, h, d = (s is None or s in same for s in (n, h, d))
                kind = ("fill" if d else "inner") if n and h else \
                    "side" if n else "edge" if h else "corner"
                quads.append(piece(v, dx, kind))
        return quads

    def _custom(self, name, pixels):
        self.custom.setdefault(name, pixels)
        return name

    def _nes(self, idx, nes_pal, pal):
        tiles = self.world._ow_square(idx)[1]
        out = []
        for q in (0, 2, 1, 3):  # NES order is by column
            t = tiles[q]
            sh = self.shade[nes_pal]
            px = [[sh[c] for c in row] for row in self.nes_pixels[t]]
            out.append((self._custom(("nes", t, tuple(sh)), px), pal))
        return out

    def _square(self, room, x, y):
        idx = self.grid[room][y][x]
        inner = 2 <= x + 1 <= 13 and 2 <= y <= 8
        np = self.rooms[room]["palette_inner" if inner else "palette_outer"]
        pal, tree = TERRAIN_PAL[np], TREE_PAL[np]

        def cliff(v, dx, kind):
            t, f = _CLIFF[v, kind]
            if dx > 0 and kind != "fill":
                f ^= FLIPX
            return t, f | pal

        def shore(v, dx, kind):
            if kind == "fill":
                return 0x88, WATER
            f = (FLIPY if v == "b" else 0) | (FLIPX if dx > 0 else 0)
            return self._custom(("shore", kind), _shore_tiles()[kind]), f | SHORE

        if idx in ROCK:
            return "solid", self._terrain(room, x, y, ROCK | {CAVE}, cliff)
        if idx in WATERS:
            return "solid", self._terrain(room, x, y, WATERS | FALLS | {BRIDGE, LADDER}, shore)
        if idx in FALLS:
            # The NES lets you step into the foot of the falls.
            return "floor" if idx == 0x0F else "solid", [(0x8D, WATER)] * 4
        if idx in GROUNDS:
            p = pal if pal == GREY else GREEN
            # Sparse grass tufts, placed by position so builds are repeatable.
            if p == GREEN and zlib.crc32(bytes((room, x, y))) % 14 == 0:
                return "ground", [(0x80, GREEN), (0xA3, GREEN | FLIPX), (0xA3, GREEN), (0x80, GREEN)]
            return "ground", [(0x80, p)] * 4
        if idx == SAND:
            return "sand", [(0xCC, BROWN)] * 4
        if idx == CAVE:
            # Solid until there are caves to enter.
            return "solid", [(0x0A, pal), (0x0A, pal | FLIPX), (0x1A, pal), (0x1A, pal | FLIPX)]
        if idx in TREE:
            return "solid", self._nes(idx, np, tree)
        if idx in BOULDER:
            return "solid", [(0x94, pal), (0x96, pal), (0x95, pal), (0x97, pal)]
        if idx in (LADDER, BRIDGE):
            return "floor", self._nes(idx, np, BROWN)
        return "solid", self._nes(idx, np, pal)

    def _room(self, room):
        rows = []
        for y in range(ROWS):
            row = bytearray(16)
            for x in range(W):
                kind, quads = self._square(room, x, y)
                key = kind, tuple(quads)
                if key not in self.metatiles:
                    if not self.pools[kind]:
                        raise ValueError(f"out of {kind} metatile ids")
                    self.metatiles[key] = self.pools[kind].pop(0)
                    if kind == "solid":
                        self.collision[self.metatiles[key]] = 0x0F
                row[x] = self.metatiles[key]
            rows.append(bytes(row))
        return b"".join(rows)

    def finish(self):
        """Give custom tiles the slots nothing else uses.

        Returns (mapping data, collision data, {slot: 16 bytes})."""
        used = {t for _, q in self.metatiles for t, _ in q if isinstance(t, int)}
        free = [s for s in list(range(0x60, 0x80)) + list(range(0x100))
                if s not in used | ANIMATED_SLOTS]
        free = list(dict.fromkeys(free))
        if len(self.custom) > len(free):
            raise ValueError("out of tile slots")
        slot = dict(zip(self.custom, free))
        gfx = {slot[n]: encode_2bpp(px) for n, px in self.custom.items()}
        mapping = bytearray(2048)
        for (_, quads), i in self.metatiles.items():
            for q, (t, attr) in enumerate(quads):
                mapping[i * 8 + q] = slot[t] if t in slot else t
                mapping[i * 8 + 4 + q] = attr | BANK1
        return bytes(mapping), bytes(self.collision), gfx


def compress_layouts(layouts):
    """Seasons' large-room format: a 4 KiB dictionary plus a stream per room.

    Flag bytes (low bit first) choose between a literal and a dictionary run
    of 3-18 bytes. The game only buffers 176 bytes per room."""
    counts = {}
    for l in layouts:
        for y in range(ROWS):
            row = l[y * 16:y * 16 + 16]
            counts[row] = counts.get(row, 0) + 1
    best = sorted(counts, key=lambda r: (-counts[r], r))[:256]
    dictionary = b"".join(best).ljust(0x1000, b"\0")
    streams = []
    for l in layouts:
        out, pos, items = bytearray(), 0, []
        while pos < len(l):
            n = min(18, len(l) - pos)
            while n >= 3 and dictionary.find(l[pos:pos + n]) < 0:
                n -= 1
            if n >= 3:
                at = dictionary.find(l[pos:pos + n])
                items.append((1, bytes((at & 0xFF, at >> 8 | (n - 3) << 4))))
            else:
                n = 1
                items.append((0, l[pos:pos + 1]))
            pos += n
        for i in range(0, len(items), 8):
            out.append(sum(f << k for k, (f, _) in enumerate(items[i:i + 8])))
            out += b"".join(b for _, b in items[i:i + 8])
        if len(out) > ROWS * 16:
            raise ValueError("room layout does not fit the game's buffer")
        streams.append(bytes(out))
    return dictionary, streams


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
