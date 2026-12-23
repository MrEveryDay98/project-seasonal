"""Sprites from the NES and from other Game Boy games, for use in Seasons.

A picture is a list of `Part`s: 8x16 pieces, each placed by the offset of its top
left corner from the object's middle. A `Sheet` collects the tiles of several
pictures (each tile once) and gives the data the game wants: graphics, and per
picture the list of sprites that make it up. What a creature does is not known
here; a picture set can be swapped without touching its code.

The game's sprite palettes all run: 0 transparent, 1 dark, 2 the main colour,
3 light. NES sprite palettes run the same way.
"""
from typing import NamedTuple

from .art import decompress

FLIP_X, FLIP_Y = 0x20, 0x40


class Part(NamedTuple):
    y: int
    x: int
    tile: bytes                 # 32 bytes: two Game Boy tiles, the upper one first
    flags: int = 0              # flips; bits 0-2 are added to the object's palette


def pair(left, right, flags=0):
    """A 16x16 picture of two halves."""
    return [Part(-8, -8, left, flags), Part(-8, 0, right, flags)]


def mirrored(half, flags=0):
    """A symmetrical 16x16 picture: one half, and the same turned over."""
    return [Part(-8, -8, half, flags), Part(-8, 0, half, flags ^ FLIP_X)]


def narrow(tile, flags=0):
    return [Part(-8, -4, tile, flags)]


def flip_x(picture):
    return [Part(p.y, -8 - p.x, p.tile, p.flags ^ FLIP_X) for p in picture]


def flip_y(picture):
    return [Part(-16 - p.y, p.x, p.tile, p.flags ^ FLIP_Y) for p in picture]


# -- NES -----------------------------------------------------------------------

def from_nes(data, colors=(0, 1, 2, 3)):
    """NES pattern tiles (two bit planes one after the other) as Game Boy tiles.

    `colors` gives the new number of each of the four colours.
    """
    out = bytearray()
    for at in range(0, len(data), 16):
        for low, high in zip(data[at:at + 8], data[at + 8:at + 16]):
            a = b = 0
            for bit in range(8):
                c = colors[(low >> bit & 1) | (high >> bit & 1) << 1]
                a |= (c & 1) << bit
                b |= (c >> 1) << bit
            out += bytes([a, b])
    return bytes(out)


class NesSprites:
    """The sprite tiles the NES has in memory in a level, by their numbers there."""

    LEVELS, BOSSES, COMMON = 0x8000, 0x8014, 0x802A        # bank 3: where each set is

    def __init__(self, rom, level):
        self.parts = [
            (0x8E, rom.read(3, rom.word(3, self.COMMON), 0x100)),
            (0x9E, rom.read(3, rom.word(3, self.LEVELS + 2 * level), 0x220)),
            (0xC0, rom.read(3, rom.word(3, self.BOSSES + 2 * level), 0x400)),
        ]

    def tile(self, number, colors=(0, 1, 2, 3)):
        """The 8x16 sprite with an (even) number."""
        for first, data in reversed(self.parts):
            if number >= first:
                at = (number - first) * 16
                return from_nes(data[at:at + 32], colors)
        raise ValueError(f"no NES sprite {number:02X} here")


# -- the Oracle games ----------------------------------------------------------

def oracle_tiles(gb, header, count=1):
    """Tiles of `count` object graphics headers (addresses in bank $3F), as one run."""
    out = bytearray()
    for i in range(count):
        bank, hi, lo = gb.read(0x3F, header + 3 * i, 3)
        # Short ones do not fill their 32 tiles; the game reads rubbish there
        out += decompress(gb, bank, (hi & 0x7F) << 8 | lo, 0x200, pad=True)
    return bytes(out)


def oracle_picture(gb, bank, addr, tiles, base=0):
    """One of the game's own pictures; `addr` is that of its list of sprites."""
    n = gb.read(bank, addr, 1)[0]
    out = []
    for i in range(n):
        y, x, tile, flags = gb.read(bank, addr + 1 + 4 * i, 4)
        at = (tile + base) * 16
        out.append(Part((y ^ 0x80) - 0x80 - 16, (x ^ 0x80) - 0x80 - 8, tiles[at:at + 32], flags))
    return out


# -- output ----------------------------------------------------------------------

class Sheet:
    """The graphics of one creature: at most 32 tiles, one slot in video memory."""

    def __init__(self):
        self.tiles, self.pictures = [], []

    def add(self, picture):
        """Returns the picture's number."""
        out = bytearray([len(picture)])
        for p in picture:
            if p.tile not in self.tiles:
                self.tiles.append(p.tile)
            out += bytes([p.y + 16 & 0xFF, p.x + 8 & 0xFF, 2 * self.tiles.index(p.tile), p.flags])
        if len(self.tiles) > 16:
            raise ValueError("too many tiles for one creature")
        self.pictures.append(bytes(out))
        return len(self.pictures) - 1

    @property
    def graphics(self):
        return b"".join(self.tiles).ljust(0x200, b"\0")


def animation(*frames):
    """(duration, picture) pairs, over and over."""
    out = b"".join(bytes([n, 2 * picture, 0]) for n, picture in frames)
    return out + (-len(out) - 1 & 0xFFFF).to_bytes(2, "big")
