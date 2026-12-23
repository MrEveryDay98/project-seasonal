"""Read tile art out of the Seasons ROM.

A `Sheet` is one of the game's tilesets: 256 metatiles of four 8x8 tiles each.
Nothing is stored here but where to look; the art comes from the user's ROM.
"""

GFX_TABLE = (1, 0x6926)
UNIQUE_TABLE = (4, 0x595E)
LAYOUT_TABLE = (1, 0x7964)
DICTIONARY_TABLE = (1, 0x794E)
MAPPING_TABLE, MAPPING_TILES, MAPPING_ATTRS = 0x4004, 0x5ADA, 0x769E   # bank $17


class Stream:
    """Reads that run on into the next ROM bank."""

    def __init__(self, gb, bank, addr):
        self.data, self.pos = gb.data, gb.offset(bank, addr)

    def byte(self):
        self.pos += 1
        return self.data[self.pos - 1]


def decompress(gb, bank_mode, addr, size, pad=False):
    """Graphics decompression; the top two bits of the bank select the method.

    With `pad`, data that ends early is filled up with blank tiles.
    """
    s, mode, out = Stream(gb, bank_mode & 0x3F, addr), bank_mode >> 6, bytearray()
    if mode == 0:
        return bytes(s.byte() for _ in range(size))
    if mode == 2:                     # per tile: a repeated byte plus a bitmap
        while len(out) < size:
            hi, lo = s.byte(), s.byte()
            if not hi | lo:
                out += bytes(s.byte() for _ in range(16))
                continue
            common, bits = s.byte(), hi << 8 | lo
            for i in range(15, -1, -1):
                out.append(common if bits >> i & 1 else s.byte())
        return bytes(out)
    while len(out) < size:            # back-references, short or long form
        flags = s.byte()
        for i in range(7, -1, -1):
            if len(out) >= size:
                break
            if not flags >> i & 1:
                out.append(s.byte())
                continue
            a = s.byte()
            if mode == 1:
                back, n = a & 0x1F, a >> 5
                n = n + 1 if n else s.byte()
            else:
                b = s.byte()
                back, n = a | (b & 7) << 8, b >> 3
                n = n + 2 if n else s.byte()
            if back >= len(out) and pad:          # nothing so far back: past the end
                return bytes(out).ljust(size, b"\0")
            for _ in range(n or 256):
                out.append(out[-1 - back])
    return bytes(out[:size])


def _word(gb, bank, addr):
    return int.from_bytes(gb.read(bank, addr, 2), "little")


def _load_header(gb, table, index, vram):
    bank, at = table[0], _word(gb, table[0], table[1] + 2 * index)
    while True:
        src, hi, lo, dhi, dlo, n = gb.read(bank, at, 6)
        at += 6
        dest = (dhi << 8 | dlo) & 0xFFF0
        if src and dlo & 15 == 1 and 0x8000 <= dest < 0x9800:
            data = decompress(gb, src, hi << 8 | lo, ((n & 0x7F) + 1) * 16)
            for i in range(0, len(data), 16):
                vram[(dest + i - 0x8000 >> 4) & 0xFF] = data[i:i + 16]
        if not n & 0x80:
            return


def _unpack_layout(gb, index, part):
    """Part 0 holds the metatiles' definitions, part 1 their collisions."""
    at = _word(gb, 1, LAYOUT_TABLE[1] + 2 * index) + 8 * part
    d, bank, hi, lo, _, _, shi, slo = gb.read(1, at, 8)
    size = (shi & 0x7F) << 8 | slo
    dbank, dhi, dlo = gb.read(1, _word(gb, 1, DICTIONARY_TABLE[1] + 2 * d), 3)
    base = gb.offset(dbank & 0x3F, dhi << 8 | dlo)
    s, out = Stream(gb, bank, hi << 8 | lo), bytearray()
    while len(out) < size:
        flags = s.byte()
        for k in range(8):
            if len(out) >= size:
                break
            if not flags >> k & 1:
                out.append(s.byte())
                continue
            if dbank & 0x80:
                n, a, b = s.byte(), s.byte(), s.byte()
            else:
                a, b = s.byte(), s.byte()
                n, b = (b >> 4) + 3, b & 15
            o = base + (a | b << 8)
            out += gb.data[o:o + (n or 256)]
    return out[:size]


def tileset_collisions(gb, index):
    return bytes(_unpack_layout(gb, index, 1))


def tileset_layout(gb, index):
    """Metatile definitions: 256 entries of four tiles then four attributes."""
    out, result = _unpack_layout(gb, index, 0), []
    for i in range(256):
        e = MAPPING_TABLE + 3 * (out[2 * i] | out[2 * i + 1] << 8)
        a, b, c = gb.read(0x17, e, 3)
        tiles = gb.read(0x17, MAPPING_TILES + 4 * (a | (b >> 4) << 8), 4)
        attrs = gb.read(0x17, MAPPING_ATTRS + 4 * (c | (b & 15) << 8), 4)
        result.append((tiles, attrs))
    return result


class Sheet:
    def __init__(self, gb, gfx, unique, layout):
        self.vram = {}
        _load_header(gb, GFX_TABLE, gfx, self.vram)
        if unique:
            _load_header(gb, UNIQUE_TABLE, unique, self.vram)
        self.metatiles = tileset_layout(gb, layout)

    def quad(self, metatile, q):
        """(tile number, its 16 bytes, attributes) for one 8x8 quarter."""
        tiles, attrs = self.metatiles[metatile]
        return tiles[q], self.vram.get(tiles[q], bytes(16)), attrs[q]
