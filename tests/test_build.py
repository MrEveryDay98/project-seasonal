"""Tests for the ROM builder that need no game data."""
import random

import pytest

from seasonal.gbrom import GbRom
from seasonal.tileset import compress_layouts, decompress_layout, encode_2bpp


def blank():
    return GbRom(bytes(0x100000), check=False)


def test_rejects_other_roms():
    with pytest.raises(ValueError):
        GbRom(bytes(0x100000))


def test_write_checks_old_bytes_and_bank_limits():
    gb = blank()
    gb.write(4, 0x4000, b"ab", expect=b"\0\0")
    assert gb.data[0x10000:0x10002] == b"ab"
    with pytest.raises(ValueError):
        gb.write(4, 0x4000, b"c", expect=b"x")
    with pytest.raises(ValueError):
        gb.write(4, 0x7FFF, b"cd")
    with pytest.raises(ValueError):
        gb.write_free(4, 0x4000, b"zz")


def test_header_and_checksums():
    gb = blank()
    gb.expand()
    out = gb.finish("TEST")
    assert len(out) == 0x200000 and out[0x148] == 6
    x = 0
    for b in out[0x134:0x14D]:
        x = (x - b - 1) & 0xFF
    assert out[0x14D] == x
    total = sum(out) - out[0x14E] - out[0x14F]
    assert int.from_bytes(out[0x14E:0x150], "big") == total & 0xFFFF


def test_layout_compression_round_trip():
    rnd = random.Random(1)
    rows = [bytes([rnd.randrange(256) for _ in range(15)] + [0]) for _ in range(60)]
    layouts = [b"".join(rnd.choice(rows) for _ in range(11)) for _ in range(128)]
    dictionary, streams = compress_layouts(layouts)
    assert len(dictionary) == 0x1000
    assert [decompress_layout(dictionary, s) for s in streams] == layouts


def test_encode_2bpp():
    assert encode_2bpp([[0, 1, 2, 3, 0, 0, 0, 3]]) == bytes([0b01010001, 0b00110001])
