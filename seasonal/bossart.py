"""The looks of Patra and Lanmola, which Seasons does not have.

Each can be drawn from the user's NES ROM, from related creatures of Seasons,
or, given one more ROM, from its nearest relative: Eyesoar of Oracle of Ages for
Patra, the desert Lanmola of Link's Awakening DX for Lanmola. All sources fill
the same list of pictures, so the creatures behave alike whichever is chosen.
"""
import hashlib
from typing import NamedTuple

from .gbrom import GbRom
from .sprites import NesSprites, flip_x, flip_y, mirrored, narrow, oracle_picture, oracle_tiles, pair

AGES_MD5 = "c4639cc61c049e5a085526bb6cac03bb"
AWAKENING_MD5S = (                 # US versions 1.0, 1.1, 1.2
    "07c211479386825042efb4ad31bb525f", "ccbb56212e3dbaa9007d389a17e9d075",
    "7351daa3c0a91d8f6fe2fbcca6182478")
# Only 1.2 was at hand, so make sure that the sprites are where they are in that
AWAKENING_ART = (0x31, 0x5200, 0x100, "3fa829a3bd5372b6ecac90a0e820282d")

SEASONS_GFX = 0x5AFB       # headers of object graphics, bank $3F
BLUE, RED = 1, 2           # sprite palettes of Seasons
FINAL_LEVEL = 9            # the NES has both creatures' tiles in memory there


class Patra(NamedTuple):
    source: str
    body: list              # frames: (duration, picture)
    child: list
    body_palette: int = BLUE
    child_palette: int = RED


class Lanmola(NamedTuple):
    source: str             # red and blue ones differ by palette
    heads: list             # frames facing up, right, down, left
    body: list


def ages_rom(path):
    return _load(path, [AGES_MD5], "Oracle of Ages")


def awakening_rom(path, *art):
    """`art`: (bank, address, length, MD5) of everything that will be read from it."""
    return _load(path, AWAKENING_MD5S, "Link's Awakening DX", art)


def _load(path, md5s, what, art=()):
    with open(path, "rb") as f:
        data = f.read()
    if hashlib.md5(data).hexdigest() not in md5s:
        raise ValueError(f"{path}: not an unmodified US copy of {what} "
                         f"(expected MD5 {' or '.join(md5s)})")
    gb = GbRom(data, check=False)
    if any(hashlib.md5(gb.read(*a[:3])).hexdigest() != a[3] for a in art):
        raise ValueError(f"{path}: the sprites are not where they should be in this version of {what}")
    return gb


def choose(nes, seasons, style="seasons", ages=None, awakening=None):
    """Patra's and Lanmola's art. `ages` and `awakening` are paths of extra ROMs."""
    if style not in ("nes", "seasons"):
        raise ValueError(f"unknown boss art: {style}")
    patra = (patra_ages(ages_rom(ages)) if ages
             else patra_nes(NesSprites(nes, FINAL_LEVEL)) if style == "nes"
             else patra_seasons(seasons))
    lanmola = (lanmola_awakening(awakening_rom(awakening, AWAKENING_ART)) if awakening
               else lanmola_nes(NesSprites(nes, FINAL_LEVEL)) if style == "nes"
               else lanmola_seasons(seasons))
    return patra, lanmola


def patra_nes(sprites):
    body = pair(sprites.tile(0xF8), sprites.tile(0xFA))
    return Patra("the NES game", [(8, body), (8, flip_x(body))],
                 [(4, narrow(sprites.tile(0xFC))), (4, narrow(sprites.tile(0xFE)))])


def lanmola_nes(sprites):
    head = [(127, narrow(sprites.tile(0x9E)))]
    return Lanmola("the NES game", [head] * 4, [(127, narrow(sprites.tile(0xA0)))])


def patra_seasons(gb):
    # The eye that Digdogger turns into, and rings of a Moldorm as the small ones
    eye = oracle_picture(gb, 0x12, 0x62F8, oracle_tiles(gb, SEASONS_GFX + 3 * 0xB3, 3))
    ring = oracle_picture(gb, 0x12, 0x53B7, _moldorm(gb))
    return Patra("Oracle of Seasons", [(127, eye)], [(127, ring)])


def lanmola_seasons(gb):
    # A Moldorm: up, right, down, left of its eight directions, and its larger ring
    tiles = _moldorm(gb)
    heads = [[(127, oracle_picture(gb, 0x12, addr, tiles))]
             for addr in (0x5327, 0x5378, 0x5303, 0x539C)]
    return Lanmola("Oracle of Seasons", heads, [(127, oracle_picture(gb, 0x12, 0x53B7, tiles))])


def _moldorm(gb):
    return oracle_tiles(gb, SEASONS_GFX + 3 * 0x7D)[14 * 16:]


def patra_ages(gb):
    tiles = oracle_tiles(gb, 0x5CD6)
    def picture(addr):
        return oracle_picture(gb, 0x13, addr, tiles)

    def child(addr):
        return oracle_picture(gb, 0x13, addr, tiles, 0x12)
    return Patra("Oracle of Ages (Eyesoar)", [(8, picture(0x57A9)), (8, picture(0x57B6))],
                 [(8, child(0x535E)), (8, child(0x5367))])


def lanmola_awakening(gb):
    data = gb.read(*AWAKENING_ART[:3])             # sprites $70-$7F of the desert
    def tile(n):
        return data[(n - 0x70) * 16:(n - 0x70) * 16 + 32]
    down = mirrored(tile(0x70))
    left = pair(tile(0x72), tile(0x74))
    return Lanmola("Link's Awakening DX",
                   [[(127, p)] for p in (flip_y(down), flip_x(left), down, left)],
                   [(127, mirrored(tile(0x76)))])
