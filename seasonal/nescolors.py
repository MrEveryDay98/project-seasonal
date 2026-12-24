"""The NES's colours, for everything that is drawn as on the NES.

The console puts out a picture, not numbers, so there is no exact palette. This is the
one the NESdev wiki gives for the console's usual picture chip.
"""
from functools import cache

NES = bytes.fromhex(
    "666666002a881412a73b00a45c007e6e0040670600561d00333500 0b4800005200004f0800404d000000000000000000"
    "adadad155fd94240ff7527fea01accb71e7bb531209949 006b6d00388700 0c9300008f32007c8d000000000000000000"
    "fffeff64b0ff9290ffc676fff36afffe6eccfe8170ea9e22bcbe0088d8005ce43045e08248cdde4f4f4f000000000000"
    "fffeffc0dfffd3d2ffe8c8fffbc2fffec4eafeccc5f7d8a5e4e594cfef96bdf4abb3f3ccb5ebf2b8b8b8000000000000"
    .replace(" ", ""))


def rgb(index):
    """(red, green, blue), 0-255 each."""
    return tuple(NES[(index & 63) * 3:(index & 63) * 3 + 3])


@cache
def rgb555(index):
    """The same as the Game Boy Color has it, 0-31 each."""
    return tuple((c * 31 + 127) // 255 for c in rgb(index))


def words(indexes):
    """Colours as the game keeps them: two bytes each, four to a palette."""
    return b"".join((r | g << 5 | b << 10).to_bytes(2, "little") for r, g, b in map(rgb555, indexes))
