#!/usr/bin/env python3
"""Compares the colours of the monsters with those in the NES game itself.

    python3 tools/check_colours.py record NES OUT.json [PART/PARTS]    (needs `cynes`)
    python3 tools/check_colours.py compare NES ROM OUT.json ...

The first runs the NES game in an emulator, enters rooms and notes from the picture which
colours each sprite tile has there. The second goes to the same rooms in our ROM with look=nes.
The tiles have the same numbers in both, so the notes can be laid side by side. Not every room
is entered: one for each kind of monster in each level, and outdoors for each kind with each
fourth palette, and all that have a boss. Where something flashes a tile has several sets of
colours; it fails if ours has a set that the NES has not. A few looks do not catch everything:
what one tile of a monster has the others may have, and so may the same tile in another room
of the level; what has three sets goes through all
four palettes. OUT.json holds numbers of tiles and
colours, no pictures; it is made from the user's ROM, so keep it out of the repository.
"""
import collections
import json
import os
import sys

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)),
                os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
from playtest import Game, QUEST                                       # noqa: E402
from seasonal import dungeons, nescolors, nespictures, nessprites, options   # noqa: E402
from seasonal.nesrom import NesRom                              # noqa: E402
from seasonal.world import World                                # noqa: E402

LEVEL, MODE, SUBMODE, UPDATING, ROOM = 0x10, 0x12, 0x13, 0x11, 0xEB
INFO, START_ROOM, CAME_FROM = 0x6B7E, 0x2F, 0x527
LINK_FLASHES, HEARTS, OBJECTS = 0x4F0, 0x66F, 0x34F
PLAYING, LOADING = 5, 2
LOOKS = 48                      # at each room, five frames apart


def rooms(world):
    """(level, room) of enough rooms to see every kind of monster with every fourth palette."""
    out, seen = [], set()
    outdoors = [(0, r, world.overworld_room(r)) for r in range(0x80)]
    inside = [(level, r, world.dungeon_room(level, r)) for level in range(1, 10)
              for r in world.dungeon_rooms(level) if not world.is_cellar(level, r)]
    for level, room, what in outdoors + inside:
        row = nessprites.row_of_room(world.rom, level, what["monsters"]) if level \
            else nessprites.row_outdoors(world.rom, what)
        new = {(level, row, kind) for kind in what["monsters"]} - seen
        if new:
            out.append((level, room))
            seen |= new
    return out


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
    return [[nessprites.dots(t[16 * i:16 * i + 32]) for i in range(0, 256, 2)]
            for t in (nessprites.table(nes, level) for level in range(10))]


# -- the NES -------------------------------------------------------------------
QUEST_NUMBERS = 0x62D                   # one for each file


class Nes:
    def __init__(self, path):
        import cynes
        self.k, self.n = cynes, cynes.NES(path)
        self.step(120)
        for button, wait in ("START", 60), ("START", 60), ("A", 20), ("SELECT", 20), ("SELECT", 20), \
                ("SELECT", 20), ("START", 80), ("START", 250):          # a file, and into it
            self.step(6, getattr(cynes, "NES_INPUT_" + button))
            self.step(wait)
        self.n[QUEST_NUMBERS] = QUEST - 1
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
            out.setdefault(tuple(int(v) for v in f[4, 4]), i)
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


def record(path, out, part="1/1"):
    rom = NesRom.load(path)
    world, shape, nes = World(rom, QUEST), shapes(rom), Nes(path)
    first, parts = map(int, part.split("/"))
    notes = {}
    for level, room in rooms(world)[first - 1::parts]:
        if not nes.enter(level, room):
            print(f"level {level}, room {room:02x}: could not get in")
            continue
        found = collections.defaultdict(set)
        nes.step(20)
        for _ in range(LOOKS):
            for tile, c in nes.look(shape[level]):
                found[tile].add(tuple(-1 if i is None else i for i in c))
            nes.step(4)
        notes[f"{level}:{room:02x}"] = {t: sorted(c) for t, c in sorted(found.items())}
    with open(out, "w") as f:
        json.dump(notes, f)
    print(f"{len(notes)} rooms noted")


# -- ours ----------------------------------------------------------------------

def hardware(m):
    """The palettes of the sprites as the console has them. In a dark room the game's own copy
    is dimmed, but the sprites are not."""
    at, out = m[0xFF6A], []
    for i in range(64):
        m[0xFF6A] = i
        out.append(m[0xFF6B])
    m[0xFF6A] = at
    return bytes(out)


def families():
    """{tile: all tiles that some monster, or what it throws, has besides it}"""
    out = collections.defaultdict(set)
    for what in [*nespictures.ENEMIES.values(), *nespictures.PARTS.values()]:
        tiles = {s.tile & 0xFE for p in plain(what) for s in p.sprites}
        for t in tiles:
            out[t] |= tiles
    return out


def plain(what):
    """The pictures in what nespictures.py has for something."""
    if isinstance(what, nespictures.Picture):
        return [what]
    if isinstance(what, nespictures.Timed):
        return plain(what.first) + plain(what.later)
    if isinstance(what, nespictures.If):
        return plain(what.then) + plain(what.other)
    return [p for w in (what.values() if isinstance(what, dict) else what) for p in plain(w)]


def ours(g, shape):
    """The same as Nes.look, but from the sprites' own data."""
    m = g.gb.memory
    palette = hardware(m)
    out = set()
    for i in range(0xFE00, 0xFEA0, 4):
        y, x, tile, look = m[i:i + 4]
        if 16 < y < 160 and 0 < x < 168 and not look & 8:
            used = {c for line in shape[tile >> 1] for c in line}
            at = 8 * (look & 7)
            out.add((tile & 0xFE, tuple(palette[at + 2 * c:at + 2 * c + 2] if c in used else b"" for c in (1, 2, 3))))
    return out


def enter(g, key):
    for i, v in enumerate((0x80 | key[0], key[1], 0, 0xA7 if key[0] == 5 or key[1] > 0x7F else 0x75, 3)):
        g.gb.memory[0xCC63 + i] = v
    g.gb.tick(120, True)         # until it is light


def show(sets):
    return " / ".join(sorted("-".join(c[::-1].hex() or "...." for c in s) for s in sets))


def compare(path, rom, *files):
    nes = NesRom.load(path)
    world, shape = World(nes, QUEST), shapes(nes)
    levels, notes = dungeons.Levels(world), {}
    for file in files:
        with open(file) as f:
            notes.update(json.load(f))
    ids = {(level, levels.rooms[key]["room"]): key for key, level in levels.level_of.items() if key in levels.rooms}
    known, compared = {}, set()
    for name, tiles in notes.items():
        for tile, sets in tiles.items():
            known[name, int(tile)] = {tuple(b"" if i < 0 else nescolors.words([i]) for i in c) for c in sets}
    g, family, bad, good = Game(rom), families(), 0, 0
    g.new_game()
    g.gb.memory[options.LOOK] = 1
    for name in notes:
        level, room = int(name[0]), int(name[2:], 16)
        key = ids[level, room] if level else (4, room)
        enter(g, key)
        found = set()
        for _ in range(60):
            g.gb.tick(4, True)
            g.heal()
            found |= ours(g, shape[level])
        rows = hardware(g.gb.memory)[:32]
        rows = {tuple(rows[i + 2 * c:i + 2 * c + 2] for c in (1, 2, 3)) for i in range(0, 32, 8)}
        for tile in sorted({t for t, _ in found}):
            have, want = {c for t, c in found if t == tile}, known.get((name, tile))
            if want is None:                    # the NES did not show it here
                continue
            allowed = set().union(*(known.get((name, t), ()) for t in {tile} | family[tile]))
            allowed |= set().union(*(sets for (n, t), sets in known.items() if t == tile and n[0] == name[0]))
            if len(allowed) > 2:
                allowed |= rows
            other = {h for h in have if not any(all(not x or not y or x == y for x, y in zip(h, a)) for a in allowed)}
            compared.add(tile)
            good, bad = good + (not other), bad + bool(other)
            if other:
                print(f"level {level}, room {room:02x} (ours {key[0]}:{key[1]:02x}), tile {tile:02x}: "
                      f"{show(other)}, the NES has {show(want)}")
    g.close()
    print(f"{len(notes)} rooms, {good} tiles have the NES's colours, {bad} have not")
    left = [f"{i:02x}" for i, what in nespictures.ENEMIES.items()
            if (tiles := {s.tile & 0xFE for p in plain(what) for s in p.sprites}) and not tiles & compared]
    print("our monsters (Seasons' numbers) never seen in both:", " ".join(left) or "none")
    return bool(bad)


if __name__ == "__main__":
    what = {"record": record, "compare": compare}[sys.argv[1]]
    sys.exit(what(*sys.argv[2:]))
