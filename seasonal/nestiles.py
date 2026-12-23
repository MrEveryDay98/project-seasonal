"""Pictures made of the NES's tiles, in the form the Game Boy keeps them."""
from .render import tile_pixels


def tile(rows):
    """8x8 dots as the Game Boy's 16 bytes."""
    return bytes(sum((d >> plane & 1) << 7 - i for i, d in enumerate(row))
                 for row in rows for plane in (0, 1))


def dots(data):
    """The same back again."""
    return [[(low >> 7 - i & 1) | (high >> 7 - i & 1) << 1 for i in range(8)]
            for low, high in zip(data[::2], data[1::2])]


def patterns(rom, overworld):
    """The 256 background tiles of the overworld or of the levels."""
    return [tile(rows) for rows in tile_pixels(rom, overworld)]


def recoloured(data, order):
    """A tile with other numbers for its four colours."""
    return tile([[order[d] for d in row] for row in dots(data)])


class Sheet:
    """Tiles for one set of rooms or one screen, with the palettes that go with them, and
    drawings: squares of four tiles, eight bytes each as in the game's metatile tables."""

    def __init__(self, palettes, first=0x80, bank=1, reserved=()):
        self.palettes = dict(palettes)          # number: four NES colours
        self.bank, self.where, self.tiles = bank, {}, {}
        self.free = [(first + i) & 0xFF for i in range(256)]
        self.free = [s for s in self.free if s not in reserved]
        self.numbers, self.drawings = {}, []

    def slot(self, data):
        if data not in self.where:
            if not self.free:
                raise ValueError("too many tiles for one set")
            self.put(self.free[0], data)
        return self.where[data]

    def put(self, slot, data):
        """A tile whose number is not ours to choose."""
        self.tiles[slot] = data
        self.where.setdefault(data, slot)
        if slot in self.free:
            self.free.remove(slot)

    def square(self, quarters):
        """The number of a drawing: top left, top right, bottom left, bottom right, each a
        tile and its palette, with $20 or $40 added if it is turned over."""
        data = bytes(self.slot(t) for t, _ in quarters) + bytes(p | self.bank << 3 for _, p in quarters)
        if data not in self.numbers:
            self.numbers[data] = len(self.drawings)
            self.drawings.append(data)
        return self.numbers[data]

    def runs(self):
        """(place in video memory, tiles in a row)"""
        out = []
        for s in sorted(self.tiles, key=lambda s: (s + 0x80) & 0xFF):
            at = (0x8000 if s >= 0x80 else 0x9000) + 16 * s
            if out and out[-1][0] + len(out[-1][1]) == at and len(out[-1][1]) < 128 * 16:
                out[-1][1].extend(self.tiles[s])
            else:
                out.append((at, bytearray(self.tiles[s])))
        return [(at, bytes(d)) for at, d in out]
