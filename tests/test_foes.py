"""Tests for the dungeon monsters' tables and sprites that need no game data."""
import hashlib

import pytest

from seasonal import bossart
from seasonal.foes import DUNGEON_KINDS, objects, statues
from seasonal.gbrom import GbRom
from seasonal.sprites import (FLIP_X, FLIP_Y, NesSprites, Part, Sheet, animation, flip_x, flip_y,
                              from_nes, mirrored, narrow, oracle_picture, pair)


def tile(n):
    return bytes([n]) * 32


def test_object_lists():
    assert objects([0x2A] * 5) == bytes([0xF6, 5 << 5, 0x31, 0])
    assert objects([0x2B, 0x2B]) == bytes([0xF6, 2 << 5 | 3, 0x15, 0])       # does not count
    assert objects([0x27] * 8) == bytes([0xF7, 0, 0x28, 0, 8, 0])
    assert len(objects([0x31] * 3)) == 18                                    # three places
    assert len(objects([0x37])) == 30                                        # with four fires
    assert objects([0x3C]) == bytes([0xF7, 0, 0x7D, 0, 0x58, 0x78])
    assert objects([0, 0x35, 0x4B]) == b""
    assert statues(0x44) == bytes([0xF7, 3, 0x50, 0, 0x44, 0])
    for kind in DUNGEON_KINDS.values():
        assert all(0x10 <= y < 0xA0 and 0x10 <= x < 0xE0 for y, x in kind.at)


def test_nes_tiles_become_game_boy_tiles():
    planes = bytes(range(8)) + bytes(range(100, 108))
    assert from_nes(planes)[:4] == bytes([0, 100, 1, 101])
    # colours 1 and 2 change places: so do the planes, where only one of them is set
    assert from_nes(bytes([0xF0] * 8 + [0x0F] * 8), (0, 2, 1, 3)) == bytes([0x0F, 0xF0] * 8)


class Nes:
    def word(self, bank, addr):
        return {NesSprites.LEVELS + 18: 0x9000, NesSprites.BOSSES + 18: 0xA000,
                NesSprites.COMMON: 0xB000}[addr]

    def read(self, bank, addr, n):
        return bytes([addr >> 8]) * n


def test_nes_sprites_by_number():
    s = NesSprites(Nes(), 9)
    assert [s.tile(n)[0] for n in (0x90, 0x9E, 0xF8)] == [0xB0, 0x90, 0xA0]
    with pytest.raises(ValueError):
        s.tile(0x20)


def test_flips_keep_the_place():
    picture = [Part(-8, -12, tile(1)), Part(-6, 4, tile(2))]
    assert flip_x(picture) == [Part(-8, 4, tile(1), FLIP_X), Part(-6, -12, tile(2), FLIP_X)]
    assert flip_y(narrow(tile(1))) == [Part(-8, -4, tile(1), FLIP_Y)]
    assert flip_x(flip_x(picture)) == picture
    assert flip_x(mirrored(tile(1))) == [Part(-8, 0, tile(1), FLIP_X), Part(-8, -8, tile(1))]


def test_sheet_keeps_each_tile_once_and_can_be_read_back():
    sheet = Sheet()
    pictures = [pair(tile(1), tile(2)), pair(tile(2), tile(1), FLIP_X), mirrored(tile(3))]
    assert [sheet.add(p) for p in pictures] == [0, 1, 2]
    assert len(sheet.tiles) == 3 and len(sheet.graphics) == 0x200
    assert sheet.pictures[0] == bytes([2, 8, 0, 0, 0, 8, 8, 2, 0])
    gb = GbRom(bytes(0x100000), check=False)
    for i, data in enumerate(sheet.pictures):
        gb.write(0x12, 0x4000 + 64 * i, data)
        assert oracle_picture(gb, 0x12, 0x4000 + 64 * i, sheet.graphics) == pictures[i]
    with pytest.raises(ValueError):
        for n in range(4, 20):
            sheet.add(narrow(tile(n)))


def test_animation_goes_back_to_its_start():
    data = animation((8, 0), (4, 3))
    assert data == bytes([8, 0, 0, 4, 6, 0, 0xFF, 0xF9])
    # the game adds the offset to the address of its second byte
    assert 7 + int.from_bytes(data[6:], "big") - 0x10000 == 0


def test_extra_roms_are_checked(tmp_path, monkeypatch):
    path = tmp_path / "other.gbc"
    path.write_bytes(bytes(0x100000))
    with pytest.raises(ValueError, match="Ages"):
        bossart.choose(Nes(), None, ages=path)
    with pytest.raises(ValueError, match="Awakening"):
        bossart.choose(Nes(), None, style="nes", awakening=path)
    # a known version with something else in the place of the sprites
    monkeypatch.setattr(bossart, "AWAKENING_MD5S", [hashlib.md5(bytes(0x100000)).hexdigest()])
    with pytest.raises(ValueError, match="where they should be"):
        bossart.choose(Nes(), None, style="nes", awakening=path)
    with pytest.raises(ValueError, match="unknown"):
        bossart.choose(Nes(), None, style="snes")


def test_awakening_lanmola_layout():
    gb = GbRom(bytes(0x100000), check=False)
    for n in range(0x70, 0x80):
        gb.write(0x31, 0x5200 + 16 * (n - 0x70), bytes([n]) * 16)
    art = bossart.lanmola_awakening(gb)
    up, right, down, left = (head[0][1] for head in art.heads)
    assert up == flip_y(down) and right == flip_x(left)
    assert [p.tile[0] for p in left] == [0x72, 0x74] and down[1].flags == FLIP_X
    assert art.body[0][1][0].tile[0] == 0x76
