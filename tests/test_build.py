"""Tests for the ROM builder that need no game data."""
import random

import pytest

from seasonal import caves, enemies, mapscreen  # noqa: E402
from seasonal.art import decompress
from seasonal.gbrom import GbRom
from seasonal.tileset import compress_layouts, decompress_layout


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


def test_cave_room():
    room = caves.layout()
    assert len(room) == 11 * 16 and set(room[15::16]) == {0}
    assert room[10 * 16 + 7] == 0xE6                  # the way out, below the item


def test_cave_text():
    assert caves.game_text("ONE TWO! THREE FOUR FIVE.") == b"One two! Three\x01four five."
    assert caves.game_text("PAY AND I'LL GO.") == b"Pay and I'll go."


def test_forked_cave_has_three_stairs():
    room = caves.layout(caves.ROAD_STAIRS)
    assert [i for i in range(176) if room[i] == caves.STAIRS] == [0x75, 0x77, 0x79]


def test_scripts_resolve_labels():
    script = ["top:", 0xCC, 0x71, 1, "end", "goto top", "end:", 0]
    assert caves.script_bytes(script, 0x6000) == bytes.fromhex("cc710108 60f0 6000 00".replace(" ", ""))


def test_money_game_outcomes_are_the_original_ones():
    assert sorted(n if won else -n for n, won in caves.OUTCOMES) == [-40, -10, -10, -10, 20, 50]


def test_graphics_decompression():
    gb = blank()
    # Short back-references: literal 7, then copy 5 bytes from distance 1.
    gb.write(5, 0x4000, bytes([0b01000000, 7, 4 << 5]))
    assert decompress(gb, 0x45, 0x4000, 6) == bytes([7] * 6)
    # Bitmap mode: bytes flagged 1 repeat the common value.
    gb.write(5, 0x5000, bytes([0xFF, 0xFE, 9, 3]))
    assert decompress(gb, 0x85, 0x5000, 16) == bytes([9] * 15 + [3])
    # Raw data runs on into the next bank.
    gb.write(5, 0x7FFF, b"a")
    gb.write(6, 0x4000, b"b")
    assert decompress(gb, 0x05, 0x7FFF, 2) == b"ab"

class OneRoom:
    """A screen of open ground with one square of something else."""
    def __init__(self, monsters, square=None, attrs=0):
        self.monsters, self.square, self.flags = monsters, square, attrs
        self.layouts = [bytes([4] * 15 + [0]) * 5 + bytes([0x4A] + [4] * 14 + [0])
                        + bytes([4] * 15 + [0]) * 5]

    def overworld_room(self, room):
        return {"monsters": self.monsters}

    def attrs(self, level, room):
        return [self.flags]

    def at(self, x, y):
        return self.square if (x, y) == (0, 5) and self.square else min(enemies.GROUNDS)


def objects(*args):
    r = OneRoom(*args)
    return enemies.room_objects(r, r, 0)


def test_monsters_are_grouped_by_kind():
    assert objects([]) == b"\xFF"
    assert objects([7, 8, 7]) == bytes([0xF6, 2 << 5, 9, 0, 0xF6, 1 << 5, 9, 1, 0xFF])


def test_every_nes_overworld_monster_has_a_counterpart():
    assert set(enemies.KINDS) == {1, 2, 3, 4, 7, 8, 9, 0xA, 0xD, 0xE, 0xF, 0x10, 0x1A, 0x21}


def test_zora_needs_water_and_statues_become_armos():
    water, statue = min(enemies.WATERS), min(enemies.ARMOS)
    assert objects([], None, 8) == b"\xFF"
    assert objects([], water, 8) == bytes([0xF7, 3, 8, 0, 0, 0, 0xFF])
    assert objects([], statue) == bytes([0xF7, 1, 0x1D, 0, 0x4A, 4, 0xFF])



def test_map_tile_choice():
    sea, meadow = [mapscreen.WATER] * 49, [mapscreen.GRASS] * 49
    shore = [mapscreen.WATER] * 21 + [mapscreen.PALE] * 28
    tiles = {(1, 0): sea, (2, 0): meadow, (3, 0): shore}

    def picture(classes):
        return [[float(c == k) for k in range(5)] for c in classes]
    assert mapscreen._best(picture(meadow), tiles) == (2, 0)
    assert mapscreen._best(picture(sea[:28] + shore[28:]), tiles) == (3, 0)
