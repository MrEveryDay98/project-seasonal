"""Draw decoded maps to PNG using the ROM's own graphics."""
import struct
import zlib

from .world import COLS, ROWS

# Approximate NES palette (the console outputs video, so there is no exact one).
NES = bytes.fromhex(
    "666666002a881412a73b00a45c007e6e0040670600561d00333500 0b4800005200004f0800404d000000000000000000"
    "adadad155fd94240ff7527fea01accb71e7bb531209949 006b6d00388700 0c9300008f32007c8d000000000000000000"
    "fffeff64b0ff9290ffc676fff36afffe6eccfe8170ea9e22bcbe0088d8005ce43045e08248cdde4f4f4f000000000000"
    "fffeffc0dfffd3d2ffe8c8fffbc2fffec4eafeccc5f7d8a5e4e594cfef96bdf4abb3f3ccb5ebf2b8b8b8000000000000"
    .replace(" ", ""))


def write_png(path, w, h, rgb):
    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))
    raw = b"".join(b"\0" + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def tile_pixels(rom, overworld):
    chr_ = (rom.read(2, 0x877F, 0x700) + rom.read(3, 0x893B if overworld else 0x811B, 0x820)
            + rom.read(2, 0x8E7F, 0xE0))
    out = []
    for t in range(256):
        c = chr_[t * 16:t * 16 + 16]
        out.append([[(c[y] >> (7 - x) & 1) | (c[y + 8] >> (7 - x) & 1) << 1 for x in range(8)]
                    for y in range(8)])
    return out


class Canvas:
    def __init__(self, w, h):
        self.w, self.h, self.px = w, h, bytearray(w * h * 3)

    def rect(self, x, y, w, h, rgb):
        for yy in range(y, y + h):
            self.px[(yy * self.w + x) * 3:(yy * self.w + x + w) * 3] = bytes(rgb) * w

    def square(self, x, y, sq, tiles, colors):
        for i, t in enumerate(sq):
            ox, oy = x + (i >> 1) * 8, y + (i & 1) * 8
            for yy in range(8):
                row = b"".join(colors[p] for p in tiles[t][yy])
                o = ((oy + yy) * self.w + ox) * 3
                self.px[o:o + 24] = row

    def save(self, path):
        write_png(path, self.w, self.h, bytes(self.px))


def palettes(info):
    cols = info[3:35]
    return [[NES[(cols[p * 4 + i] & 63) * 3:(cols[p * 4 + i] & 63) * 3 + 3] for i in range(4)]
            for p in range(4)]


def render_overworld(world, path, drop=None):
    keep = [x for x in range(COLS) if x != drop]
    rw, rh = len(keep) * 16, ROWS * 16
    cv = Canvas(rw * 16, rh * 8)
    tiles, pal = tile_pixels(world.rom, True), palettes(world.levels[0])
    for r in range(0x80):
        room = world.overworld_room(r)
        for y, row in enumerate(room["grid"]):
            for i, x in enumerate(keep):
                inner = 2 <= x <= 13 and 2 <= y <= 8
                p = pal[room["palette_inner" if inner else "palette_outer"]]
                cv.square((r % 16) * rw + i * 16, (r // 16) * rh + y * 16, row[x], tiles, p)
    cv.save(path)


DOOR_COLORS = {0: (230, 230, 230), 2: (120, 90, 200), 3: (120, 90, 200), 4: (90, 170, 230),
               5: (240, 190, 40), 6: (240, 190, 40), 7: (220, 80, 60)}


def render_dungeon(world, level, path):
    """Floors in place on the 16x8 grid; walls are blank and doors are coloured tabs."""
    rooms = [r for r in world.dungeon_rooms(level) if not world.is_cellar(level, r)]
    x0, x1 = min(r % 16 for r in rooms), max(r % 16 for r in rooms)
    y0, y1 = min(r // 16 for r in rooms), max(r // 16 for r in rooms)
    cv = Canvas((x1 - x0 + 1) * 256, (y1 - y0 + 1) * 176)
    tiles, pal = tile_pixels(world.rom, False), palettes(world.levels[level])
    for r in rooms:
        room = world.dungeon_room(level, r)
        ox, oy = (r % 16 - x0) * 256, (r // 16 - y0) * 176
        cv.rect(ox + 4, oy + 4, 248, 168, (45, 45, 60))
        for y, row in enumerate(room["grid"]):
            for x, sq in enumerate(row):
                cv.square(ox + 32 + x * 16, oy + 32 + y * 16, sq, tiles, pal[room["palette_inner"]])
        spots = dict(N=(120, 0, 16, 32), S=(120, 144, 16, 32), W=(0, 80, 32, 16), E=(224, 80, 32, 16))
        for side, kind in world.doors(level, r).items():
            if kind != 1:
                x, y, w, h = spots[side]
                cv.rect(ox + x, oy + y, w, h, DOOR_COLORS[kind])
    cv.save(path)
