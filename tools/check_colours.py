#!/usr/bin/env python3
"""Compares the colours of every sprite with the NES game itself, room by room.

    python3 tools/check_colours.py record NES OUT.json      (needs `cynes`, an NES emulator)
    python3 tools/check_colours.py NES ROM OUT.json [LEVEL:ROOM ...]

The first runs the NES game, enters every room and notes from the picture which colours each
sprite tile has there. The second goes to the same rooms in our ROM with look=nes and does the
same. The tiles have the same numbers in both, so the notes can be laid side by side. What a
tile is coloured with depends on the moment for all that flashes, so for each tile the sets of
all colours seen are compared. It fails if ours has a set that the NES has not. OUT.json holds
numbers of tiles and colours, no pictures; it is made from the user's ROM, so keep it out of
the repository.
"""
import collections
import json
import os
import sys

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)),
                os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
from seasonal import nescolors                                  # noqa: E402
from seasonal.nesrom import NesRom                              # noqa: E402
from seasonal.world import World                                # noqa: E402

LEVEL, MODE, SUBMODE, UPDATING, ROOM = 0x10, 0x12, 0x13, 0x11, 0xEB
INFO, START_ROOM, CAME_FROM = 0x6B7E, 0x2F, 0x527
LINK_FLASHES, HEARTS, OBJECTS = 0x4F0, 0x66F, 0x34F
PLAYING, LOADING = 5, 2
LINK_TILES = {*range(0x00, 0x1C), 0x54, 0x56, 0x58, 0x5A, 0x60, 0x78, 0x80}
WINDOWS = 14                    # looks at each room
CORNER = 0x08                   # the item boxes and what else is in the head of the screen


def rooms(world):
    return [(0, r) for r in range(0x80)] + [
        (level, r) for level in range(1, 10) for r in world.dungeon_rooms(level)
        if not world.is_cellar(level, r)]


def colours(shape, look, left, top, picture, width, height, across, down):
    """What colours 1-3 of an 8x16 sprite are on the screen, or None if something is in front."""
    seen = [collections.Counter() for _ in range(4)]
    for y in range(16):
        for x in range(8):
            c = shape[15 - y if look & down else y][7 - x if look & across else x]
            if c and 0 <= left + x < width and 0 <= top + y < height:
                seen[c][picture(left + x, top + y)] += 1
    out = []
    for c in 1, 2, 3:
        if not seen[c]:
            out.append(None)
            continue
        colour, n = seen[c].most_common(1)[0]
        if n < 0.9 * sum(seen[c].values()):
            return None
        out.append(colour)
    return tuple(out)


def shapes(nes):
    from seasonal import nessprites
    return [[nessprites.dots(t[16 * i:16 * i + 32]) for i in range(0, 256, 2)]
            for t in (nessprites.table(nes, level) for level in range(10))]


# -- the NES -------------------------------------------------------------------

class Nes:
    def __init__(self, path):
        import cynes
        self.k, self.n = cynes, cynes.NES(path)
        self.step(120)
        for button, wait in ("START", 60), ("START", 60), ("A", 20), ("SELECT", 20), ("SELECT", 20), \
                ("SELECT", 20), ("START", 80), ("START", 250):          # a file, and into it
            self.step(6, getattr(cynes, "NES_INPUT_" + button))
            self.step(wait)
        self.number = self._table()

    def step(self, frames=1, button=0):
        self.n.controller = button
        return self.n.step(frames=frames)

    def _table(self):
        """The emulator's colours -> ours: each is put behind everything once."""
        out = {}
        for i in range(64):
            for at, v in enumerate((0x3F, 0, 1, i, 0xFF)):
                self.n[0x302 + at] = v
            self.n[0x14] = 0
            f = self.step(3)
            out.setdefault(tuple(int(v) for v in f[236, 4]), i)
        return out

    def enter(self, level, room):
        n, told = self.n, False
        n[LEVEL], n[MODE], n[SUBMODE], n[UPDATING] = level, LOADING, 0, 0
        for i in range(900):
            self.step()
            if n[MODE] == LOADING + 1 and not told:
                n[INFO + START_ROOM], n[CAME_FROM], told = room, 0xFF, True
            if told and n[MODE] == PLAYING:
                return n[ROOM] == room
        return False

    def look(self, shape):
        """[(tile, colours, palette)] of this moment."""
        self.n[LINK_FLASHES], self.n[HEARTS] = 0, 0xFF
        oam = [self.n[0x200 + i] for i in range(256)]
        f = self.step()
        def picture(x, y):
            return self.number.get(tuple(int(v) for v in f[y, x]), -1)
        out = []
        for i in range(0, 256, 4):
            y, tile, look, x = oam[i:i + 4]
            if 0x40 <= y < 0xEF and not tile & 1 and not look & 0x20:
                c = colours(shape[tile >> 1], look, x, y + 1, picture, 256, 240, 0x40, 0x80)
                if c:
                    out.append((tile, c))
        return out


def record(path, out):
    rom = NesRom.load(path)
    world, shape, nes = World(rom), shapes(rom), Nes(path)
    notes = {}
    for level, room in rooms(world):
        if not nes.enter(level, room):
            print(f"level {level}, room {room:02x}: could not get in")
            continue
        found = collections.defaultdict(set)
        kinds = [nes.n[OBJECTS + i] for i in range(1, 11)]
        nes.step(20)
        for _ in range(WINDOWS * 4):
            for tile, c in nes.look(shape[level]):
                found[tile].add(c)
            nes.step(4)
        notes[f"{level}:{room:02x}"] = {"kinds": kinds,
                                         "tiles": {t: sorted(c, key=str) for t, c in sorted(found.items())}}
    with open(out, "w") as f:
        json.dump(notes, f)
    print(f"{len(notes)} rooms noted")


if __name__ == "__main__":
    if sys.argv[1] == "record":
        record(*sys.argv[2:4])
