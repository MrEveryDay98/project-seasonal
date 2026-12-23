"""Unit tests on made-up data; no ROM needed. See tools/crosscheck_6502.py for
the check against a real ROM."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from seasonal import width  # noqa: E402
from seasonal.nesrom import NesRom, RomError  # noqa: E402
from seasonal.world import World  # noqa: E402


def fake_rom(patches=()):
    prg = bytearray(0x20000)

    def put(bank, addr, data):
        o = bank * 0x4000 + addr - (0xC000 if bank == 7 else 0x8000)
        prg[o:o + len(data)] = bytes(data)

    def words(*w):
        return b"".join(x.to_bytes(2, "little") for x in w)
    ptrs = words(0x8400, *[0x8700] * 6, *[0x8A00] * 3)
    put(6, 0x8000, ptrs)
    put(6, 0x802A, ptrs)
    put(6, 0x8014, words(*[0x9300] * 10))
    put(6, 0x9D0F, words(*[0x9BD8] * 16))
    put(5, 0x9F9C, words(0x9418))
    put(5, 0xA704, words(*[0xA2D6] * 10))
    put(5, 0xA97C, [0x24] * 16 + [0x90, 0xE6] + [0x24] * 38)
    put(5, 0xA718, [0xB0, 0x74, 0x94, 0xB4, 0x70, 0x68, 0xF4, 0x24])
    put(5, 0xB058, [0x89])
    for p in patches:
        put(*p)
    return NesRom(b"NES\x1a\x08\x00" + bytes(10) + bytes(prg))


def test_rejects_other_files():
    with pytest.raises(RomError):
        NesRom(b"not a rom")
    with pytest.raises(RomError, match="not where it should be"):
        NesRom(b"NES\x1a\x08" + bytes(11 + 0x20000))


def test_overworld_column_repeat_and_index():
    # Column 0: eleven of square 0x10. Column 1: square 0x11 twice, then 0x10.
    heap = [0x90 | 0x40] + [0x10 | 0x40] * 4 + [0x10] + [0x91 | 0x40] + [0x10 | 0x40] * 4 + [0x10]
    w = World(fake_rom([(5, 0x9BD8, heap), (5, 0x9418, [0x01] + [0x00] * 15)]))
    grid, special = w.overworld_layout(0)
    assert grid[0][1] == (0x90, 0x91, 0x92, 0x93)
    assert [row[0][0] for row in grid] == [0xD8, 0xD8] + [0x90] * 9
    assert special == [(0, 0, "bombable wall"), (0, 1, "bombable wall")]


def test_dungeon_column_repeat():
    # Block x3, stairs x1, then floor x3.
    w = World(fake_rom([(5, 0xA2D6, [0x80 | 0x20, 0x04, 0x21])]))
    grid = w.floor_layout(0)
    assert [row[0][0] for row in grid] == [0xB0] * 3 + [0x70] + [0x74] * 3


class FakeWorld:
    def __init__(self, room):
        self.room = room

    def overworld_room(self, r):
        return dict(grid=self.room, special=[])

    def square_walkable_ow(self, sq):
        return sq[0] == 1


def grid(rows):
    return [[(1,) * 4 if c == "." else (2,) * 4 for c in r] for r in rows]


def test_width_detects_path_through_dropped_column():
    # The two halves of the room only connect through column 0.
    rows = ["." * 16] * 5 + ["." + "#" * 15] + ["." * 16] * 5
    w = FakeWorld(grid(rows))
    assert len(width.analyse(w, 0)["split"]) == 128
    assert width.analyse(w, 15)["split"] == []


def test_width_detects_closed_and_opened_crossings():
    rows = ["." + "#" + "." * 14] * 11
    r = width.analyse(FakeWorld(grid(rows)), 0)
    assert len(r["lost"]) == 120 and all(x["closed"] for x in r["lost"])
    rows = ["#" + "." * 15] * 11
    r = width.analyse(FakeWorld(grid(rows)), 0)
    assert len(r["gained"]) == 120 and all(x["opened"] for x in r["gained"])
