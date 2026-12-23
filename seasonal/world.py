"""Decode NES rooms: layouts, attributes, dungeon membership and both quests.

Grids are lists of rows. A "square" is 16x16 pixels, stored as its four 8x8
tile ids in the order top-left, bottom-left, top-right, bottom-right.
"""
COLS, ROWS = 16, 11
FLOOR_COLS, FLOOR_ROWS = 12, 7
CELLAR_IDS = (0x3E, 0x3F)
ARMOS = 0x2A
TUNE_STAIRS = 6, 5              # where the recorder uncovers stairs, on every screen

DOORS = ["open", "wall", "false wall", "false wall 2", "bombable", "key", "key 2", "shutter"]

# Overworld squares hiding something, by primary square id.
SPECIAL_SQUARES = {
    0xE5: "push rock", 0xE6: "bombable wall", 0xE7: "burnable tree",
    0xE8: "push gravestone", 0xE9: "armos", 0xEA: "armos with stairs",
}
# Letters by tile number. $24 is a space and $25 one that takes no time to draw.
TEXT_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ    ,!'&.\"?-".ljust(64)
_TILE_OBJECT_PRIMARY = dict(zip(range(0xE5, 0xEB), (0xC8, 0xD8, 0xC4, 0xBC, 0xC0, 0xC0)))


def type1(first):
    return tuple((first + i) & 0xFF for i in range(4))


class World:
    def __init__(self, rom, quest=1):
        if quest not in (1, 2):
            raise ValueError("quest must be 1 or 2")
        self.rom, self.quest = rom, quest
        r = rom.read
        self.primary_ow = r(5, 0xA97C, 56)
        self.secondary_ow = r(5, 0xA9B4, 64)
        self.primary_uw = r(5, 0xA718, 8)
        self.col_dir_ow = [rom.word(6, 0x9D0F + 2 * i) for i in range(16)]
        self.col_dir_cellar = [0xA3D4] + self.col_dir_ow[1:]
        self.col_dir_uw = [rom.word(5, 0xA704 + 2 * i) for i in range(10)]
        self.walkable_tiles = set(r(7, 0xEDEB, 9))
        self.first_unwalkable_ow = r(5, 0xB058, 1)[0]
        self._block_ptrs = [rom.word(6, (0x8000 if quest == 1 else 0x802A) + 2 * i)
                            for i in range(10)]
        self.ow = self._ow_block()
        self.levels = [self._level_info(n) for n in range(10)]

    # -- raw blocks --------------------------------------------------------
    def _ow_block(self):
        block = bytearray(self.rom.read(6, self._block_ptrs[0], 768))
        if self.quest == 2:
            offs = self.rom.read(6, 0x815F, 8)
            vals = self.rom.read(6, 0x8167, 8)
            for o, v in zip(offs, vals):
                block[0x80 + o] = v  # one offset runs past table B on purpose
            # Immediates in the game's second-quest patch routine.
            a, d, f = 0, 0x180, 0x280
            for o, v in ((d + 11, 0x7B), (d + 60, 0x7B), (d + 116, 0x5A),
                         (a + 60, 0x72), (a + 116, 0x72), (f + 60, 1), (f + 116, 0)):
                block[o] = v
        return bytes(block)

    def _level_info(self, level):
        info = bytearray(self.rom.read(6, self.rom.word(6, 0x8014 + 2 * level), 252))
        if self.quest == 2 and level:
            src = self.rom.word(6, 0x83A4 + 2 * (level - 1))
            size = self.rom.read(6, 0x83B6 + level - 1, 1)[0] + 1
            info[0x29:0x29 + size] = self.rom.read(6, src, size)
        return bytes(info)

    def level_number(self, slot):
        """The number shown to the player. Quest 2 stores some levels in swapped slots."""
        return self.levels[slot][0x33]

    def block(self, level):
        return self.ow if level == 0 else self.rom.read(6, self._block_ptrs[level], 768)

    def attrs(self, level, room):
        b = self.block(level)
        return [b[t * 0x80 + room] for t in range(6)]

    # -- layouts -----------------------------------------------------------
    def _column(self, base, index):
        """Address of the index-th column in a heap; bit 7 marks column starts."""
        addr = base
        while True:
            if self.rom.read(5, addr, 1)[0] & 0x80:
                if index == 0:
                    return addr
                index -= 1
            addr += 1

    def _ow_square(self, idx):
        """Returns (primary, tiles)."""
        if idx >= len(self.primary_ow):
            raise ValueError(f"square index {idx} out of range")
        primary = self.primary_ow[idx]
        if idx < 0x10:
            return primary, tuple(self.secondary_ow[idx * 4:idx * 4 + 4])
        return primary, type1(_TILE_OBJECT_PRIMARY.get(primary, primary))

    def _wide_layout(self, desc, directory):
        cols, special = [], []
        # The repeat flag carries over between columns, as in the original.
        repeat = False
        for x, d in enumerate(desc):
            addr = self._column(directory[d >> 4], d & 15)
            col = []
            for y in range(ROWS):
                s = self.rom.read(5, addr, 1)[0]
                primary, tiles = self._ow_square(s & 0x3F)
                if primary in SPECIAL_SQUARES:
                    special.append((x, y, SPECIAL_SQUARES[primary]))
                col.append(tiles)
                repeat = bool(s & 0x40) and not repeat
                if not repeat:
                    addr += 1
            cols.append(col)
        return [[c[y] for c in cols] for y in range(ROWS)], special

    def overworld_layout(self, room):
        layout = self.attrs(0, room)[3] & 0x7F
        return self._wide_layout(self.rom.read(5, 0x9418 + layout * 16, 16), self.col_dir_ow)

    def cave_layout(self, n):
        return self._wide_layout(self.rom.read(5, 0x9BA8 + n * 16, 16), self.col_dir_ow)[0]

    def cellar_layout(self, n):
        return self._wide_layout(self.rom.read(5, 0xA3B4 + n * 16, 16), self.col_dir_cellar)[0]

    def floor_layout(self, layout):
        """12x7 floor of a dungeon room; the walls around it are not included."""
        cols = []
        for d in self.rom.read(5, 0xA0DE + layout * 12, 12):
            addr = self._column(self.col_dir_uw[d >> 4], d & 15)
            col, repeats = [], 0
            for _ in range(FLOOR_ROWS):
                s = self.rom.read(5, addr, 1)[0]
                p = self.primary_uw[s & 7]
                col.append(type1(p) if 0x70 <= p < 0xF3 else (p,) * 4)
                if repeats == (s >> 4) & 7:
                    repeats, addr = 0, addr + 1
                else:
                    repeats += 1
            cols.append(col)
        return [[c[y] for c in cols] for y in range(FLOOR_ROWS)]

    def cave_text(self, cave):
        """What the person in a cave says, as one line in capitals."""
        return self._line(self.rom.read(1, 0x85A2 + cave - 0x10, 1)[0] & 0x3F)

    def cave_replies(self, cave):
        """What is said for each of the three prices in the caves that sell advice."""
        return [self._line(s) for s in self.rom.read(1, 0x893B + 3 * (cave - 0x1B), 3)]

    def cave_wares(self, cave):
        """The three things on offer in a cave as (item id or None, price)."""
        at = 3 * (cave - 0x10)
        items = [self.attrs(0, at + i)[4] & 0x3F for i in range(3)]
        return [(None if n == 0x3F else n, self.attrs(0, at + 60 + i)[4])
                for i, n in enumerate(items)]

    def person_text(self, level, person):
        """What an old man in a level says; `person` is his monster number."""
        if person == 0x51:
            return self._line(0x36)                # he wants life or money, whatever the level
        table = {1: 0x8A1B, 2: 0x8A1B, 5: 0x8A1B, 7: 0x8A1B, 9: 0x8A80}.get(level, 0x8A61)
        return self._line(self.rom.read(1, table + person - 0x4B, 1)[0])

    def hungry_text(self):
        return self._line(0x24)

    def _line(self, selector):
        at, text = self.rom.word(1, 0x8000 + selector), ""
        for c in self.rom.read(1, at, 200):
            text += TEXT_CHARS[c & 0x3F] + (" " if c & 0xC0 else "")
            if c & 0xC0 == 0xC0:           # the top bits mark the end of a line
                return " ".join(text.split())
        raise ValueError(f"no end to text {selector:02x}")

    def in_this_quest(self, room):
        """Whether the secret of an overworld screen works in this quest."""
        return self.attrs(0, room)[5] >> 6 in (0, self.quest)

    def entrance(self, room):
        """How a screen's cave or level is entered, or None if it cannot be in this quest:
        (kind, square, square where Link comes out), on the full 16-wide screen.
        For a secret, the square is where its stairs or hole appear."""
        a, r = self.attrs(0, room), self.overworld_room(room)
        if not r["cave"]:
            return None
        tunes = self.rom.read(7, 0xEF66, 11)       # the first quest has the first, the second the rest
        if room in (tunes[:1] if self.quest == 1 else tunes[1:]):
            return "flute", TUNE_STAIRS, (r["exit_x"], r["exit_y"])
        if not self.in_this_quest(room):
            return None
        out = r["exit_x"], r["exit_y"]
        dark = self._ow_square(0x0C)[1]
        if r["grid"][out[1]][out[0]] == dark or room == 0x1A:   # 1A: behind the falls
            return "open", out, out
        squares = {kind: (x, y) for x, y, kind in r["special"]}
        for kind in "bombable wall", "burnable tree":
            if kind in squares:
                return kind, squares[kind], out
        places = self.levels[0][0x29:0x2D]
        at = places[a[5] >> 4 & 3]
        at = at >> 4, (at & 15) - 4
        for kind in "push rock", "push gravestone":
            if kind in squares:
                return kind, at, out
        ids, columns = self.rom.read(4, 0x8CB2, 7), self.rom.read(4, 0x8CB9, 7)
        if room in ids:
            x = columns[ids.index(room)] >> 4
            if r["grid"][4][x] == self._ow_square(ARMOS)[1]:
                return "armos", (x, 4), out
        return None

    def roads(self):
        """The four screens joined by the caves with three stairs, in order."""
        return tuple(self.levels[0][0x34:0x38])

    # -- interpretation ----------------------------------------------------
    def tile_walkable_ow(self, tile):
        return tile < self.first_unwalkable_ow or tile in self.walkable_tiles

    def square_walkable_ow(self, sq):
        """Link collides with the lower half of a square."""
        return self.tile_walkable_ow(sq[1]) and self.tile_walkable_ow(sq[3])

    def _monsters(self, a, level):
        mid = (a[2] & 0x3F) | (0x40 if a[3] & 0x80 else 0)
        count = self.levels[level][0x24 + (a[2] >> 6)]
        if 0x32 <= mid < 0x62:
            count = 1
        if mid == 0:
            return []
        if mid >= 0x62:
            ptr = self.rom.word(5, 0x873F + 2 * (mid - 0x62))
            return list(self.rom.read(5, ptr, count))
        return [mid] * count

    def overworld_room(self, room):
        a = self.attrs(0, room)
        grid, special = self.overworld_layout(room)
        return dict(room=room, layout=a[3] & 0x7F, grid=grid, special=special,
                    cave=a[1] >> 2, exit_x=a[0] >> 4, exit_y=(a[5] & 7) + 1,
                    monsters=self._monsters(a, 0), edge_spawn=bool(a[5] & 8),
                    palette_outer=a[0] & 3, palette_inner=a[1] & 3)

    def doors(self, level, room):
        a = self.attrs(level, room)
        return dict(N=a[0] >> 5, S=(a[0] >> 2) & 7, W=a[1] >> 5, E=(a[1] >> 2) & 7)

    def is_cellar(self, level, room):
        return self.attrs(level, room)[3] & 0x3F in CELLAR_IDS

    def dungeon_room(self, level, room):
        a = self.attrs(level, room)
        layout = a[3] & 0x3F
        if layout in CELLAR_IDS:
            return dict(room=room, cellar=layout - 0x3E, left=a[0], right=a[1], item=a[4] & 0x1F,
                        out=((a[2] >> 4) - 2, (a[2] & 15) - 6),      # where Link comes up, on the floor
                        grid=self.cellar_layout(layout - 0x3E))
        return dict(room=room, layout=layout, grid=self.floor_layout(layout),
                    doors={k: DOORS[v] for k, v in self.doors(level, room).items()},
                    monsters=self._monsters(a, level), item=a[4] & 0x1F, dark=bool(a[4] & 0x80),
                    push_block=bool(a[3] & 0x40), trigger=a[5] & 7,
                    palette_outer=a[0] & 3, palette_inner=a[1] & 3)

    def dungeon_rooms(self, level):
        """Rooms reachable from the entrance through anything but a plain wall."""
        info = self.levels[level]
        start = info[0x2F]
        cellars = [c for c in info[0x34:0x3E] if c < 0x80]
        if level == 3 and self.quest == 1:                     # missing from its list, though its stairs lead there
            cellars.append(0x0F)
        step = dict(N=-16, S=16, W=-1, E=1)
        seen, todo = set(), [start]
        while todo:
            r = todo.pop()
            if r in seen:
                continue
            seen.add(r)
            for side, kind in self.doors(level, r).items():
                n = r + step[side]
                if kind == 1 or not 0 <= n < 0x80 or (side in "EW" and n >> 4 != r >> 4):
                    continue
                if not self.is_cellar(level, n):
                    todo.append(n)
            for c in cellars:
                left, right = self.attrs(level, c)[:2]
                if r in (left, right):
                    seen.add(c)
                    todo += [x for x in (left, right) if x < 0x80]
        return sorted(seen)
