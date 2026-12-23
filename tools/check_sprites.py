#!/usr/bin/env python3
"""Checks that with look=nes nothing on the screen is made of any but the NES's sprites:
    python3 tools/check_sprites.py NES ROM [overworld|levels|items]

It visits every room of the overworld and of the levels, uses every item, and compares each
sprite the screen shows with the NES's own table as it is in the user's ROM. It also lists
what asked for a picture that nespictures.py does not know, which is then left out.
"""
import argparse
import collections
import os
import sys

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)),
                os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
from playtest import Game                                       # noqa: E402
from seasonal import dungeons, nespictures as pictures, nessprites, options  # noqa: E402
from seasonal.items import BOMBS, BOOMERANG, ITEMS, OURS, ROD, SWORD, BOW, CANDLE, FLUTE, BAIT  # noqa: E402
from seasonal.nesrom import NesRom                              # noqa: E402
from seasonal.world import World                                # noqa: E402

HUD_TILES = range(0x78, 0x80)             # in the second bank: what the buttons hold, not our business
CLASSES = {0xF5: ("interaction", pictures.INTERACTIONS), 0xF7: ("enemy", pictures.ENEMIES),
           0x37: ("part", pictures.PARTS), 0x61: ("item", pictures.ITEMS)}
USED, FIELD = {BOMBS, BOOMERANG, ROD, SWORD, BOW, CANDLE, FLUTE, BAIT}, 0x77
FIRST_SLOTS = 0xC680                      # the two buttons, then the bag


class Watch:
    def __init__(self, nes, path):
        self.g = Game(path)
        self.m = self.g.gb.memory
        self.tables = [nessprites.table(nes, level) for level in range(10)]
        self.extras = nessprites.extras(nes)
        self.wrong, self.unknown = {}, {}      # what: [times, the first place]
        self.seen, self.crowded, self.where = 0, 0, ""
        self.g.new_game()
        self.m[options.LOOK] = 1
        self.g.gb.hook_register(nessprites.BANK, nessprites.CODE_AT, self._asked, None)

    def _asked(self, _):
        """An object wants the picture of a frame. Is it one we know?"""
        r = self.g.gb.register_file
        name, known = CLASSES[r.HL & 0xFF]
        at = r.D << 8 | r.E
        if known.get(self.m[at]) is None:
            self._note(self.unknown, f"{name} {self.m[at]:02x} sub {self.m[at + 1]:02x} frame {r.C // 2}")

    def _note(self, found, what):
        found.setdefault(what, [0, self.where])[0] += 1

    def tick(self, frames, step=1):
        for _ in range(0, frames, step):
            self.g.gb.tick(step, True)
            self.look()

    def look(self):
        m = self.m
        if not m[0xFF40] & 0x80 or m[0xCC02]:              # screen off, or a menu
            return
        level = m[nessprites.DUNGEON]
        table = self.tables[level if level < 10 else 0]
        lines = collections.Counter()
        oam = bytes(m[0xFE00:0xFEA0])
        for i in range(0, 160, 4):
            y, x, tile, look = oam[i:i + 4]
            if not 0 < y < 160 or not 0 < x < 168:
                continue
            if look & 8 and y == 16 and tile in HUD_TILES:
                continue
            lines.update(range(max(y - 16, 0), y))
            tile &= 0xFE
            bank = look >> 3 & 1
            good = table if not bank else self.extras
            at = 0x8000 + 16 * tile
            self.seen += 1
            if bytes(m[bank, at:at + 32]) != good[16 * tile:16 * tile + 32]:
                self._note(self.wrong, f"tile {bank}:{tile:02x} palette {look & 7}")
        if lines and max(lines.values()) > 10:
            self.crowded += 1

    def warp(self, group, room, y=0x58, x=0x78):
        for i, v in enumerate((0x80 | group, room, 0, y & 0xF0 | x >> 4, 3)):
            self.m[0xCC63 + i] = v
        self.where = f"{group}:{room:02x}"
        self.g.gb.tick(60, True)
        self.tick(100, 3)
        self.g.heal()


def overworld(w):
    for room in range(0x80):
        w.warp(4, room)


def levels(w, world):
    for group, room, _, _ in dungeons.monsters(world):
        w.warp(group, room)


def items(w):
    """Every item lying there, held up, and used in four directions; Link hurt and dying."""
    g, m = w.g, w.m
    m[0xC6AA] = m[0xC6AB] = 0x30                                # bombs
    for level in 1, 2, 3:
        for address in 0xC6A9, 0xC6AC, 0xC6AE, 0xC6B1:          # shield, sword, candle, boomerang
            m[address] = min(level, 3 if address == 0xC6AC else 2)
        for i in {i.treasure: i for i in ITEMS.values() if i.treasure in USED}.values():
            w.warp(4, FIELD)
            w.where = f"using {i.name}, level {level}"
            m[0xC692 + i.treasure // 8] |= 1 << i.treasure % 8
            m[0xC6A5] = 0x99                                    # rupees, for arrows
            for way in "up", "right", "down", "left":
                clear(m)
                g.press(way, hold=2, wait=2)
                m[FIRST_SLOTS], m[0xCBEA] = i.treasure, 0xFF
                w.tick(3)
                g.gb.button_press("b")
                w.tick(20)
                g.gb.button_release("b")
                w.tick(70)
    for n, i in ITEMS.items():
        w.warp(4, FIELD, 0x68)
        w.where = f"picking up {i.name}"
        clear(m)
        a = next(a for a in range(0xD240, 0xE040, 0x100) if not m[a])
        for at, v in (0, 1), (1, 0x60), (2, i.treasure), (3, OURS + n), (0x0B, 0x50), (0x0D, 0x78):
            m[a + at] = v
        w.tick(10)
        m[0xD00B] = 0x54
        w.tick(40)
        for _ in range(6):
            g.press("a", wait=20)
    w.warp(4, 0x67)
    w.where = "dying"
    m[0xC6A2] = 0
    w.tick(300)


def clear(m):
    """Take every monster away."""
    for a in range(0xD080, 0xE080, 0x100):
        m[a:a + 0x40] = [0] * 0x40


def main():
    p = argparse.ArgumentParser()
    p.add_argument("nes")
    p.add_argument("rom")
    p.add_argument("what", nargs="?", choices=("overworld", "levels", "items"))
    a = p.parse_args()
    nes = NesRom.load(a.nes)
    w = Watch(nes, a.rom)
    if a.what in (None, "overworld"):
        overworld(w)
    if a.what in (None, "levels"):
        levels(w, World(nes))
    if a.what in (None, "items"):
        items(w)
    print(f"{w.seen} sprites seen; {w.crowded} frames with more than ten in a line")
    for name, found in ("not from the NES", w.wrong), ("without a picture", w.unknown):
        print(f"{len(found)} {name}")
        for text, (n, where) in sorted(found.items()):
            print(f"  {n:5} times {text}, first in {where}")
    return bool(w.wrong)


if __name__ == "__main__":
    sys.exit(main())
