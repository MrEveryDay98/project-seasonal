"""The nine levels, built from the NES dungeon maps with Seasons' dungeon parts.

Room r of Levels 1-6 is room $80|r of group 4, and of Levels 7-9 room $80|r of
group 5, so each room has its own flags for doors, walls and items. The NES floor
of 12x7 squares grows to 13x9 inside a wall one square thick: one column is drawn
twice, which puts the doors in the middle of the room, and one row on each side of
the middle.
"""
from . import ending, foes, items
from .art import decompress, tileset_collisions, tileset_layout
from .asm import assemble
from .caves import entrances, game_text, write_layouts
from .items import BAIT, ITEMS
from .second import SWORD_LOST
from .tileset import compress_layouts

W, ROWS = 15, 11
FLOOR_W, FLOOR_H = 13, 9
OVERWORLD_GROUP = 4
ITEM_FLAG = 0x20
NOTHING, KEY, HEART, TRIFORCE = 0x03, 0x19, 0x1A, 0x1B       # NES item numbers

LAYOUT_BANKS = {4: 0x50, 5: 0x52}
LAYOUT_GROUPS = {4: 6, 5: 3}      # entries of the game's layout table that nothing else uses
CODE_BANK = 0x54
LISTS, LISTS_END = 0x6B00, 0x7E00          # object lists, in bank $11
OBJECT_BANK = 0x11

TILESETS, CELLAR_TILESETS = 0x36, 0x55      # Level n uses entry n past these
# The Seasons dungeon each level takes its looks from, as an entry of the game's
# tileset table, and its music.
LOOKS = {1: 0x39, 2: 0x41, 3: 0x37, 4: 0x36, 5: 0x3A, 6: 0x3C, 7: 0x3E, 8: 0x3B, 9: 0x44}
CELLAR_LOOKS = 0x57, 0x3D
MUSIC = {1: 0x13, 2: 0x14, 3: 0x15, 4: 0x16, 5: 0x17, 6: 0x18, 7: 0x19, 8: 0x1A, 9: 0x1C}
MUS_CELLAR = 0x2F

SIDES = "NESW"                    # the order of the game's own tile ids and flags
STEP = dict(N=-16, E=1, S=16, W=-1)
DOOR_AT = dict(N=(7, 0), E=(14, 5), S=(7, 10), W=(0, 5))
WALL, OUTER = 0xB0, (0xB8, 0xB9, 0xBA, 0xBB)
FLOOR, BLOCK, STATUE = 0xA0, 0x1D, 0x26
# What only the stepladder crosses: red squares on the NES in Levels 5, 6 and 9.
WATER, LAVA = (0xFD,), (0x61, 0x62, 0x63, 0x64, 0x65)
OWN_TILES = 0x43, 0x5E00                  # Level 1's metatiles, after the outdoor three: see build._tileset
LAVA_LOOK = 0x41                          # the tileset whose lava is red
MOAT = {1: WATER, 2: WATER, 3: WATER, 4: WATER, 5: LAVA, 6: LAVA, 7: WATER, 8: WATER, 9: LAVA}
STAIRS, HIDDEN_STAIRS, PUSH_BLOCK, FIRE, TORCH = 0x45, 0x43, 0x1C, 0x09, 0x08
CRACKED, LOCKED, SHUTTER, WALL_TORCH = 0x30, 0x70, 0x78, 0xBC
SQUARES = {0x24: FLOOR, 0x68: FLOOR, 0x74: FLOOR, 0x70: STAIRS, 0x94: STATUE, 0xB4: STATUE,
           0xB0: BLOCK}
DITCH = 0xF4
SPITTING = {0x23, 0x24}           # floors whose statues shoot at Link
OPEN = {0x24, 0x68, 0x74}
LOCKS = {"key", "key 2"}
FALSE_WALL = "false wall"         # Link walks through it as if it were not there

CLEAR, BLOCK_DOOR, BLOCK_STAIRS = {1, 2, 3, 7}, 4, 5          # NES secret triggers
CARRIERS = 0x17, 0x2A, 0x30        # who carries the item of the room if he comes first: see the NES code
BOSSES = {*range(0x31, 0x3F), *range(0x41, 0x4A)} - {0x35, 0x36, 0x37}      # NES monster numbers
STAIRS_OUT = 0x40                          # room flag, for the hidden stairs that are not the game's
WALLMASTER, GANON, LIFE_OR_MONEY = 0x27, 0x3E, 0x51    # NES monster numbers

# Interaction ids. The keeper replaces the scripts of the original dungeons.
DUNGEON_STUFF, PUSH_TRIGGER, DOOR, KEEPER, TREASURE = 0x12, 0x13, 0x1E, 0x20, 0x60


def ptr(addr):
    return addr.to_bytes(2, "little")


def group_of(level):
    return 4 if level < 7 else 5


# --- geometry --------------------------------------------------------------------

def fit(grid):
    """(column, row) of the NES floor to show at each of our 13 columns and 9 rows."""
    first = [[t[0] for t in row] for row in grid]
    mirror = {0x94: 0xB4, 0xB4: 0x94}

    def columns(k):
        return list(range(k + 1)) + list(range(k, 12))

    def lopsided(k):
        c = columns(k)
        uneven = sum(mirror.get(row[c[x]], row[c[x]]) != row[c[12 - x]]
                     for row in first for x in range(6))
        doubled = sum(row[k] in (0x70, 0x94, 0xB4) for row in first)
        crossed = sum(row[k] == DITCH and row[k - 1] in OPEN and row[k + 1] in OPEN
                      for row in first if 0 < k < 11)
        return uneven + 20 * (doubled + crossed), abs(2 * k - 11), k
    k = min(range(12), key=lopsided)

    def busy(y):                          # the ladder is only one square long
        crossed = sum(first[y][x] == DITCH and first[y - 1][x] in OPEN and first[y + 1][x] in OPEN
                      for x in range(12) if 0 < y < 6)
        return crossed, sum(t not in OPEN for t in first[y]), abs(y - 3) * -1, y
    a, b = min((0, 1, 2), key=busy), min((4, 5, 6), key=busy)
    rows = [y for y in range(7) for _ in range(1 + (y in (a, b)))]
    return columns(k), rows


def place(xs, ys, x, y):
    """Our square for something at column x, row y of the NES floor."""
    at = [i for i, c in enumerate(xs) if c == x]
    col = at[-1] if x > 5 else at[0]
    row = [i for i, c in enumerate(ys) if c == y][-1 if y < 3 else 0]
    return col + 1, row + 1


def person(room):
    """The number of the old man or the hungry Goriya in a room, if there is one."""
    return next((m for m in room["monsters"] if m == 0x36 or 0x4B <= m <= 0x52), None)


def room_layout(room, doors, moat, start=False):
    """The 15x11 squares of a room, and where its movable things go."""
    xs, ys = fit(room["grid"])
    out = [bytearray(16) for _ in range(ROWS)]
    out[0][:W] = bytes([OUTER[0]] + [WALL] * FLOOR_W + [OUTER[1]])
    out[10][:W] = bytes([OUTER[2]] + [WALL + 2] * FLOOR_W + [OUTER[3]])
    for j, y in enumerate(ys, 1):
        out[j][0], out[j][14] = WALL + 3, WALL + 1
        for i, x in enumerate(xs, 1):
            tile = room["grid"][y][x][0]
            # no pattern to the bubbles, as in the original's own pools
            out[j][i] = moat[(i * i * 3 + j * 7 + i * j) % 11 % len(moat)] if tile == DITCH else SQUARES[tile]
    for n, side in enumerate(SIDES):
        kind, (x, y) = doors[side], DOOR_AT[side]
        if kind in ("wall", FALSE_WALL):      # looks the same
            continue
        out[y][x] = (FLOOR if kind == "open" else CRACKED + n if kind == "bombable"
                     else LOCKED + n if kind in LOCKS else SHUTTER + n)
    at = dict(stairs=[(x, y) for y in range(ROWS) for x in range(W) if out[y][x] == STAIRS])
    if room["push_block"]:
        x = next((x for x in range(2, 12) if room["grid"][3][x][0] == 0xB0), None)
        if x is not None:
            bx, by = place(xs, ys, x, 3)
            out[by][bx] = PUSH_BLOCK
            at["block"] = bx, by
    if room["trigger"] == BLOCK_STAIRS:
        x, y = place(xs, ys, 11, 0)
        at["stairs"] = [(x, y)]
        # A boss's death sets the bit that brings out the game's own hidden stairs, and those
        # look like floor: with a boss, or where the NES has a block, they are ours.
        at["own stairs"] = out[y][x] != FLOOR or bool(BOSSES & {*room["monsters"]})
        if not at["own stairs"]:
            out[y][x] = HIDDEN_STAIRS
    if start:
        for y, row in ((8, (0xE0, 0xE1, 0xE2)), (9, (0xE3, 0xE4, 0xE5)), (10, (0xE6, 0, 0xE6))):
            out[y][6:9] = bytes(row)
    elif person(room):
        for x in (4, 10):
            if out[4][x] == FLOOR:
                out[4][x] = FIRE
    elif room["dark"] and GANON not in room["monsters"]:
        for x, y in ((1, 1), (13, 1), (1, 9), (13, 9)):
            if out[y][x] == FLOOR:
                out[y][x] = TORCH
    if start or room["item"] == TRIFORCE:       # torches on the wall beside the doors
        for n, side in enumerate(SIDES):
            if doors[side] not in ("wall", FALSE_WALL) and not (start and side == "S"):
                x, y = DOOR_AT[side]
                for i in (-2, 2):
                    out[y + i * (n & 1)][x + i * (not n & 1)] = WALL_TORCH + n
    at["xs"], at["ys"] = xs, ys
    return out, at


CELLAR = """
2d 3e 18 3e 3e 3e 3e 3e 3e 3e 3e 3e 3e 3e 2e
2d 01 18 01 01 01 01 01 01 01 01 01 01 01 2e
2d 01 18 01 01 01 01 01 01 01 01 01 01 01 2e
2d 01 18 01 01 01 01 01 01 01 01 01 01 01 2e
2d 01 18 01 01 01 01 01 01 01 01 01 01 01 2e
2d 01 18 01 01 01 01 27 27 27 19 27 27 27 27
2d 01 18 01 01 01 01 2a 2a 2a 18 2a 2a 2a 2a
2d 01 18 01 01 01 01 01 01 01 18 01 01 01 2e
2d 01 18 01 01 01 01 01 01 01 18 01 01 01 2e
27 27 27 27 27 27 27 27 27 27 27 27 27 27 27
2a 2a 2a 2a 2a 2a 2a 2a 2a 2a 2a 2a 2a 2a 2a
"""
PASSAGE = """
2d 3e 18 3e 3e 3e 3e 3e 3e 3e 3e 3e 18 3e 2e
2d 01 18 01 01 01 01 01 01 01 01 01 18 01 2e
2d 01 18 01 01 01 01 01 01 01 01 01 18 01 2e
2d 01 18 01 01 01 01 01 01 01 01 01 18 01 2e
2d 01 18 01 01 01 01 01 01 01 01 01 18 01 2e
2d 01 18 01 01 01 01 01 01 01 01 01 18 01 2e
2d 01 18 01 01 01 01 01 01 01 01 01 18 01 2e
2d 01 18 01 01 01 01 01 01 01 01 01 18 01 2e
2d 01 18 01 01 01 01 01 01 01 01 01 18 01 2e
27 27 27 27 27 27 27 27 27 27 27 27 27 27 27
2a 2a 2a 2a 2a 2a 2a 2a 2a 2a 2a 2a 2a 2a 2a
"""
CELLAR_ITEM_AT = (0x48, 0xC0)
LADDERS = 2, 12


def picture(text):
    return b"".join(bytes.fromhex(row) + b"\0" for row in text.strip().split("\n"))


# --- everything about the levels ----------------------------------------------------

class Levels:
    def __init__(self, world):
        self.world = world
        self.rooms, self.level_of, self.cellars = {}, {}, {}
        for level in range(1, 10):
            for r in world.dungeon_rooms(level):
                key = group_of(level), 0x80 | r
                room = world.dungeon_room(level, r)
                self.level_of[key] = level
                (self.cellars if "cellar" in room else self.rooms)[key] = room
        self.start = {n: (group_of(n), 0x80 | world.levels[n][0x2F]) for n in range(1, 10)}
        self.layouts, self.places = {}, {}
        for key, room in self.rooms.items():
            grid, self.places[key] = room_layout(room, self.doors_of(key), MOAT[self.level_of[key]],
                                                key in self.start.values())
            self.layouts[key] = b"".join(bytes(row) for row in grid)
        for key, room in self.cellars.items():
            self.layouts[key] = picture(CELLAR if room["cellar"] else PASSAGE)
        self.doors = self._entrances()

    def _entrances(self):
        """Level -> (overworld room, square of the door, square where Link comes out)."""
        return {e[0]: (r, e[2], e[3]) for r, e in entrances(self.world).items() if e[0] < 0x10}

    def doors_of(self, key):
        """The kind of door on each side. The way past someone who wants something is
        a shutter that he opens, since our rooms do not hold Link back below him; if that
        way was locked too, it is not any more, from either side."""
        doors = dict(self.rooms[key]["doors"])
        if 0x36 in self.rooms[key]["monsters"]:
            doors["N"] = "shutter"
        if doors["S"] in LOCKS and 0x36 in self.rooms.get((key[0], key[1] + 16), {}).get("monsters", ()):
            doors["S"] = "open"
        return doors

    def item_at(self, key):
        """(y, x) in pixels of a room's item."""
        room, at = self.rooms[key], self.places[key]
        spot = self.world.levels[self.level_of[key]][0x29:0x2D][
            self.world.attrs(self.level_of[key], room["room"])[5] >> 4 & 3]
        x, y = (spot >> 4) - 2, (spot & 15) - 6
        if room["item"] == TRIFORCE:          # it lies between two squares
            return 0x58, 0x78
        x, y = place(at["xs"], at["ys"], min(max(x, 0), 11), min(max(y, 0), 6))
        if x in (6, 8) and self.layouts[key][y * 16 + 7] == FLOOR:
            x = 7                             # what the NES puts beside the middle
        grid = self.layouts[key]
        if grid[y * 16 + x] != FLOOR:         # a monster would have carried it from there
            x, y = min(((i, j) for j in range(9, 0, -1) for i in range(1, 14) if grid[j * 16 + i] == FLOOR),
                       key=lambda p: abs(p[0] - x) + abs(p[1] - y))
        return y * 16 + 8, x * 16 + 8


def install(gb, world, ts):
    levels = Levels(world)
    _rooms(gb, levels)
    _dungeon_data(gb, levels)
    _shared_keys(gb)
    _names(gb, world)
    _stairs(gb, levels)
    # Seasons' minecarts and magnet balls stay in its own levels
    gb.write(0x15, 0x4EC6, ptr(NO_THINGS) * 12, expect=ptr(NO_THINGS))
    gb.write(1, 0x5DBF, ptr(0x5DC9))      # no endless corridors in group 5
    _warps(gb, levels)
    texts = Texts(gb, [world.level_number(n) for n in range(1, 10)])
    keeper = Keeper(gb, world, texts, levels.doors)
    _objects(gb, levels, keeper)
    keeper.write()
    ending.install(gb, world.rom, texts, KEEPER, BOX, MUSIC[9], world.quest == 2)
    texts.write()
    return levels


NO_THINGS = 0x4EDE                    # the list of Level 0's things, which is empty


def passages(world):
    """(group, room, square, whether it only lets Link in) of every false wall, and of every
    plain wall with a way through from its other side. The code for them is in secrets.py."""
    levels, out = Levels(world), []
    for (group, r), room in levels.rooms.items():
        for side, (step, back) in dict(N=(-16, "S"), S=(16, "N"), W=(-1, "E"), E=(1, "W")).items():
            x, y = DOOR_AT[side]
            other = levels.rooms.get((group, r + step))
            if room["doors"][side] == FALSE_WALL:
                out.append((group, r, y << 4 | x, False))
            elif room["doors"][side] == "wall" and other and other["doors"][back] != "wall":
                out.append((group, r, y << 4 | x, True))
    return out


def monsters(world):
    """(group, room, level, the NES numbers of its monsters) for every room of the levels."""
    levels = Levels(world)
    return [(*key, level, levels.rooms[key]["monsters"] if key in levels.rooms else [])
            for key, level in levels.level_of.items()]


def _rooms(gb, levels):
    looks = {n: gb.read(4, 0x4C84 + 8 * i, 8) for n, i in LOOKS.items()}
    cellar = gb.read(4, 0x4C84 + 8 * CELLAR_LOOKS[0], 8)
    _moats(gb, looks)
    # One lit torch brightens a dark room; Seasons wants them all.
    gb.write(0x10, 0x4720, b"\xBF", expect=b"\xBE\xCA\xFB\x31")
    # Link's walking test lets him step into water and lava, and drown. Now they stop
    # him; what flies, and his shots, use the old test and pass as ever.
    code, _ = assemble(WADING, WADING_AT)
    gb.write_free(0, WADING_AT, code)
    gb.write(5, 0x5D9D, b"\xCD" + ptr(WADING_AT), expect=b"\xCD" + ptr(0x14BF))
    for level, look in looks.items():
        layouts = bytes([LAYOUT_GROUPS[group_of(level)]])
        gb.write(4, 0x4C84 + 8 * (TILESETS + level),
                 bytes([0x40 | level]) + look[1:6] + layouts + look[7:])
        gb.write(4, 0x4C84 + 8 * (CELLAR_TILESETS + level),
                 bytes([0x50 | level]) + cellar[1:6] + layouts + cellar[7:])
    tilesets, music, properties = {4: 0x554C, 5: 0x564C}, {4: 0x4A4C, 5: 0x4B4C}, {4: 0x4D41, 5: 0x4E41}
    for group in (4, 5):
        rooms = {r: l for (g, r), l in levels.layouts.items() if g == group}
        blank = next(iter(rooms.values()))
        write_layouts(gb, LAYOUT_GROUPS[group], LAYOUT_BANKS[group],
                      *compress_layouts([rooms.get(r, blank) for r in range(0x80, 0x100)]), first=0x80)
        for r in rooms:
            key = group, r
            level = levels.level_of[key]
            under = key in levels.cellars
            gb.write(4, tilesets[group] + r, bytes([(CELLAR_TILESETS if under else TILESETS) + level]))
            gb.write(4, music[group] + r, bytes([MUS_CELLAR if under else MUSIC[level]]))
            gb.write(1, properties[group] + r, bytes([0 if under else _properties(
                levels.rooms[key], r & 0x7F == levels.world.levels[level][0x30])]))


WADING_AT = 0x3EC8
WADING = """                        ; bc = y,x; carry if Link cannot be there
    ld a,b
    and $F0
    ld l,a
    ld a,c
    swap a
    and $0F
    or l
    ld l,a
    ld h,$CE                    ; wRoomCollisions
    ld a,(hl)
    cp $10                      ; water, lava, pits
    scf
    ret z
    jp $14CD                    ; checkGivenCollision_allowHoles
"""


def _moats(gb, looks):
    """Give the ditches their colours. Those of lava are in the last palette of most
    tilesets, together with plants that our rooms do not have. The water of Level 1's
    tileset shares the purplish blue of its walls, so it gets that palette for itself."""
    def last_palette(look):
        header = int.from_bytes(gb.read(1, 0x6290 + 2 * look[4], 2), "little")
        return int.from_bytes(gb.read(1, header + 1, 2), "little") + 5 * 8      # of 2-7

    def colours(entry):
        return gb.read(0x16, last_palette(gb.read(4, 0x4C84 + 8 * entry, 8)), 8)
    red, blue = colours(LAVA_LOOK), colours(LOOKS[4])
    for level, look in looks.items():
        if MOAT[level] is LAVA:
            gb.write(0x16, last_palette(look), red)
    look = looks[1]
    gb.write(0x16, last_palette(look), blue)
    table = b"".join(t + (bytes(a & 0xF8 | 7 for a in c) if i in WATER else c)
                     for i, (t, c) in enumerate(tileset_layout(gb, look[5])))
    slot, at = OWN_TILES
    gb.write_new(0x42, at, table + 2 * tileset_collisions(gb, look[5]))        # the same in both looks
    looks[1] = look[:5] + bytes([slot]) + look[6:]


def _properties(room, goal):
    """What the map screen and the compass know, and whether it is dark."""
    bits = sum(1 << n for n, side in enumerate(SIDES) if room["doors"][side] not in ("wall", FALSE_WALL))
    if room["item"] == KEY:
        bits |= 0x10
    if goal:
        bits |= 0x40
    return bits | 0x80 * room["dark"]


FLOOR_SIGNS = 0x6881                      # where the map screen draws the list of floors


def _dungeon_data(gb, levels):
    """The 8x8 floor plans that say which rooms are next to each other."""
    table, plans = b"", b""
    for level in range(1, 10):
        group, start = levels.start[level]
        mine = [r for (g, r), l in levels.level_of.items() if l == level]
        rooms = [r for r in mine if (group, r) in levels.rooms]
        left = min(r & 15 for r in rooms)
        left -= (8 - (max(r & 15 for r in rooms) - left + 1)) // 2     # centred
        plan, under = bytearray(0x40), bytearray(0x40)
        for r in rooms:
            plan[(r >> 4 & 7) * 8 + (r & 15) - left] = r
        for i, r in enumerate(r for r in mine if (group, r) in levels.cellars):
            under[i] = r                      # so that the game can find itself there
        table += bytes([0xC5 + group, start, 2 * (level - 1), 1, 3, 0, 0, 0])
        plans += bytes(plan) + bytes(under)
        at = FLOOR_SIGNS + 2 * level
        gb.write(2, at + 1, gb.read(2, at, 1))        # one floor each, so the skull is beside it
    gb.write(1, 0x4CE5, table)
    gb.write(1, 0x4F41, plans)


def _shared_keys(gb):
    """One count of small keys for all levels, as on the NES: always the first of the
    game's counts, wDungeonSmallKeys[0], whether Link is in a level or in a shop."""
    index, first = bytes.fromhex("FA55CC"), bytes.fromhex("AF0000")       # ld a,(wDungeonIndex)
    # At the top of the screen there is room for "x9". From ten on it is just the number.
    shown = """
        inc l
        ld a,($C66E)
        ld bc,$1B10             ; the "x", and the first digit
        cp 10
        jr c,one
        ld b,c
    tens:
        inc b
        sub 10
        cp 10
        jr nc,tens
    one:
        ld (hl),b
        inc l
        add a,c
        ld (hl),a"""
    old = "2C 36 1B FA EA CB CB 67 28 0E 2C FA 55 CC 01 6E C6 CD 6D 00 0A C6 10 77"
    code, _ = assemble(shown, 0x5220)
    gb.write(2, 0x5220, code.ljust(24, b"\0"), expect=bytes.fromhex(old))
    for bank, addr, old, new in (
            (2, 0x6443, index, first),                  # shown on the map screen
            (6, 0x4351, b"\xC6\x6E", b"\x3E\x6E"),      # used on a door
            (0x3F, 0x45A0, b"\x83", b"\x7B")):          # found or bought
        if gb.read(bank, addr, len(old)) != old:
            raise ValueError("the small key code is not where it was expected")
        gb.write(bank, addr, new)


PLATES, PLATE_ROWS = 0x6C46, (0, 16, 32, 8, 24)      # the names on the dungeon map
FONT = 0x4720                                         # bank $1C; 16 bytes a letter, 8x16


def _stairs(gb, levels):
    """Our own hidden stairs are there again on later visits: the game's list of single squares
    that change with a flag of the room."""
    for group, at, end in ((4, 0x6075, 0x6083), (5, 0x6083, 0x60A9)):
        out = b""
        for (g, room), places in levels.places.items():
            if g == group and places.get("own stairs"):
                x, y = places["stairs"][0]
                out += bytes([room, STAIRS_OUT, y << 4 | x, STAIRS])
        if at + len(out) + 2 > end:
            raise ValueError("too many hidden stairs")
        gb.write(4, at, out + b"\0\0")


def _names(gb, world):
    """Write "Level n" on the name plate beside each map, in the game's own letters."""
    first, end = gb.read(1, PLATES, 6), 0x628F
    bank, at = first[0] & 0x3F, first[1] << 8 | first[2]
    plates = [gb.read(1, PLATES + 6 * n, 6) for n in range(9)]
    art = [decompress(gb, h[0], h[1] << 8 | h[2], 640) for h in plates]
    for n, tiles in enumerate(art):
        plate = [[0] * 64 for _ in range(40)]
        for i in range(40):
            row, col = PLATE_ROWS.index(i & ~7), i & 7
            for y in range(8):
                low, high = tiles[16 * i + 2 * y:16 * i + 2 * y + 2]
                for x in range(8):
                    plate[row * 8 + y][col * 8 + x] = (low >> 7 - x & 1) | (high >> 7 - x & 1) << 1
        inside = [c for line in plate[9:31] for c in line[8:56]]
        paper, ink = sorted(range(4), key=inside.count)[:1:-1]
        for y in range(2, 38):                # the corners keep their ornament
            for x in range(5, 59):
                if 14 <= x < 50 or 9 <= y < 31 or y > 30 and 8 <= x < 56:
                    plate[y][x] = paper
        for i, letter in enumerate(f"Level {world.level_number(n + 1)}".encode()):
            for y, bits in enumerate(gb.read(0x1C, FONT + 16 * letter, 16)):
                for x in range(8):
                    if not bits >> 7 - x & 1:
                        plate[12 + y][4 + 8 * i + x] = ink
        out = bytearray(640)
        for y, line in enumerate(plate):
            for x, c in enumerate(line):
                k = 16 * (PLATE_ROWS[y // 8] + x // 8) + 2 * (y & 7)
                out[k] |= (c & 1) << 7 - (x & 7)
                out[k + 1] |= (c >> 1) << 7 - (x & 7)
        data = _compress(bytes(out))
        if at + len(data) > end:
            raise ValueError("no room for the names of the levels")
        gb.write(bank, at, data)
        gb.write(1, PLATES + 6 * n, bytes([0x40 | bank]) + at.to_bytes(2, "big"))
        at += len(data)


def _compress(data):
    """The game's method 1: bytes, and copies from up to 32 bytes back."""
    parts, i = [], 0
    while i < len(data):
        best = (0, 0)
        for back in range(min(i, 32)):
            n = 0
            while i + n < len(data) and n < 255 and data[i + n] == data[i + n - 1 - back]:
                n += 1
            best = max(best, (n, -back))
        n, back = best[0], -best[1]
        if n < 2:
            parts.append((0, data[i:i + 1]))
            i += 1
        else:
            parts.append((1, bytes([(n - 1) << 5 | back] if n <= 8 else [back, n])))
            i += n
    out = b""
    for i in range(0, len(parts), 8):
        group = parts[i:i + 8]
        out += bytes([sum(f << 7 - j for j, (f, _) in enumerate(group))])
        out += b"".join(d for _, d in group)
    return out


# --- warps ------------------------------------------------------------------------

DESTS, SOURCES = 0x6D4E, 0x7457           # tables of pointers to a list per group
WARPS_END = 0x7E00


def _warps(gb, levels):
    """Level doors, cellar stairs and ladders, added to the lists of the caves."""
    tables, lists = ([int.from_bytes(gb.read(4, at + 2 * g, 2), "little") for g in range(8)]
                     for at in (DESTS, SOURCES))
    sources = {g: b"" for g in range(4, 8)}
    count = dict.fromkeys(sources, 0)
    for g in (4, 5):
        at = lists[g]
        while (entry := gb.read(4, at, 4))[0] < 0x80:
            sources[g] += entry
            at += 4
            if entry[0] < 0x40:
                count[entry[3] >> 4] = max(count[entry[3] >> 4], entry[2] + 1)
    dests = {g: bytearray(gb.read(4, tables[g], 3 * n)) for g, n in count.items()}

    def dest(group, *entry):
        entry = bytes(entry)
        at = next((i for i in range(0, len(dests[group]), 3) if dests[group][i:i + 3] == entry), None)
        if at is None:
            at = len(dests[group])
            dests[group] += entry
        return at // 3

    def warp(op, group, room, to_group, n, how):
        sources[group] += bytes([op, room, n, to_group << 4 | how])
    for level, (room, (x, y), (ox, oy)) in levels.doors.items():
        group, start = levels.start[level]
        warp(0, OVERWORLD_GROUP, room, group, dest(group, start, 0xFF, 0x93), 4)
        warp(0x0C, group, start, OVERWORLD_GROUP, dest(OVERWORLD_GROUP, room, oy << 4 | ox, 0x01), 3)
    for (group, r), cellar in levels.cellars.items():
        side = group + 2                      # the side-view twin of the group
        ends = [cellar["left"]] if cellar["cellar"] else [cellar["left"], cellar["right"]]
        for ladder, op, room in zip(LADDERS, (1, 2), ends):
            room |= 0x80
            at = levels.places[group, room]
            if at["stairs"]:
                x, y = at["stairs"][0]
                warp(0, group, room, side, dest(side, r, ladder, 0xF3), 2)
            else:                             # no way back down
                x, y = place(at["xs"], at["ys"], cellar["out"][0], max(cellar["out"][1], 0))
            warp(op, side, r, group, dest(group, room, y << 4 | x, 0x04), 3)
    # Lay the lists out again, one after another, over the originals.
    _lay_out(gb, DESTS, tables[4], SOURCES, {g: bytes(d) for g, d in dests.items()})
    _lay_out(gb, SOURCES, lists[4], WARPS_END, {g: s + b"\x80\0\0\0" for g, s in sources.items()})


def _lay_out(gb, pointers, at, end, parts):
    for group, data in parts.items():
        if at + len(data) > end:
            raise ValueError(f"too many warps: {at + len(data):04x} past {end:04x}")
        gb.write(4, at, data)
        gb.write(4, pointers + 2 * group, ptr(at))
        at += len(data)


# --- objects ----------------------------------------------------------------------

def _objects(gb, levels, keeper):
    where, at = {}, LISTS
    pointers = {4: 0x5F4B, 5: 0x614B}
    for key in levels.layouts:
        data = _room_objects(levels, key, keeper) + b"\xFF"
        if data not in where:
            if at + len(data) > LISTS_END:
                raise ValueError("no room for the dungeons' object lists")
            gb.write(OBJECT_BANK, at, data)
            where[data] = at
            at += len(data)
        gb.write(OBJECT_BANK, pointers[key[0]] + 2 * key[1], ptr(where[data]))


def interaction(id, subid, y, x):
    return bytes([0xF2, id, subid, y, x])


def _room_objects(levels, key, keeper):
    level = levels.level_of[key]
    if key in levels.cellars:
        cellar = levels.cellars[key]
        return interaction(KEEPER, cellar["item"], *CELLAR_ITEM_AT) if cellar["cellar"] else b""
    room, at, out = levels.rooms[key], levels.places[key], b""
    trigger = room["trigger"]
    if key in levels.start.values():
        out += interaction(DUNGEON_STUFF, 0, 0x88, 0x78)
    if room["layout"] == RING_LAYOUT and at.get("block") == RING_BLOCK:
        out += interaction(KEEPER, RING, 0, 0)
    elif "block" in at:                       # held fast until the room is clear
        x, y = at["block"]
        out += interaction(PUSH_TRIGGER, 1, y * 16 + 8, x * 16 + 8)
    out += _monsters(room)
    if room["layout"] in SPITTING:
        out += foes.statues(STATUE)
    if GANON in room["monsters"]:             # his room lights up for the fight
        out += interaction(KEEPER, ending.POSE, 0, 0)
    elif room["dark"]:
        out += bytes([0xF8, 0x08, 0, 0]) + interaction(KEEPER, DARK, 0, 0)
    if trigger in CLEAR | {BLOCK_DOOR} and room["item"] != ending.TRIFORCE_OF_POWER:
        for n, side in enumerate(SIDES):
            if room["doors"][side] == "shutter":
                x, y = DOOR_AT[side]
                out += interaction(DOOR, 8 + n, y << 4 | x, 0)
    if keeper.guards(level, room) or room["item"] == ending.TRIFORCE_OF_POWER:
        for n, side in enumerate(SIDES):
            if levels.doors_of(key)[side] == "shutter":
                x, y = DOOR_AT[side]
                out += interaction(DOOR, 4 + n, y << 4 | x, 0)
    if trigger == BLOCK_STAIRS:
        if at["own stairs"]:
            x, y = at["stairs"][0]
            out += interaction(KEEPER, UNCOVER, y * 16 + 8, x * 16 + 8)
        else:
            out += interaction(DUNGEON_STUFF, 4, 0, 0)
    if foes.ZELDA in room["monsters"]:
        out += interaction(KEEPER, ending.SCENE, 0, 0)
    if room["item"] == ending.TRIFORCE_OF_POWER:
        out += interaction(KEEPER, ending.POWER, *levels.item_at(key))
    elif room["item"] != NOTHING:
        out += interaction(KEEPER, keeper.item(room, trigger in {3, 7}), *levels.item_at(key))
        if room["item"] == TRIFORCE:
            out += interaction(KEEPER, EXIT, 0, 0)
    return out + keeper.person(level, room)


def _monsters(room):
    """The room's monsters. An entry holds at most seven of a kind, so eight take two."""
    out = b""
    for m in dict.fromkeys(room["monsters"]):
        n = room["monsters"].count(m)
        for part in ([n] if n < 8 or m == WALLMASTER else [n - 4, 4]):
            out += foes.objects([m] * part)
    return out


# --- texts -----------------------------------------------------------------------

BOX = b"\x0C\x22"                  # at the bottom of the screen, clear of the speaker
OPTION = b"\x0C\x10"


class Texts:
    """Our lines, over a group of texts that only people of the original game used."""
    GROUP, SIZE = 0x3A, 0xA79
    TITLES, TITLES_SIZE = 0x02, 0xAB    # shown at the entrance of a level

    def __init__(self, gb, numbers):
        self.gb, self.lines = gb, []
        self._put(self.TITLES, [b"\0"] + [b"Level %d\0" % n for n in numbers], self.TITLES_SIZE)

    def add(self, line):
        if line not in self.lines:
            self.lines.append(line)
        return self.lines.index(line)

    def _put(self, group, lines, size):
        def word(o):
            return int.from_bytes(self.gb.data[o:o + 2], "little")
        table = 0x71C00
        entries = table + word(table + (group + 4) * 2)
        at, base = word(entries), 0x73382 if group < 0x2C else 0x7C7BC
        if sum(map(len, lines)) > size:
            raise ValueError("the dungeon texts do not fit")
        for i, line in enumerate(lines):
            self.gb.data[entries + 2 * i:entries + 2 * i + 2] = ptr(at)
            self.gb.data[base + at:base + at + len(line)] = line
            at += len(line)

    def write(self):
        self._put(self.GROUP, self.lines, self.SIZE)


# --- the keeper --------------------------------------------------------------------

HINT, BOMBS, HUNGRY, GATE, LIFE = range(5)
OLD_MAN, MOBLIN = (0x99, 0), (0x96, 0)
PERSON_AT = 0x48, 0x78
CARRIED = 0x20                                   # with an item's number: the first monster has it
WHEN_CLEAR, PERSON, EXIT, DARK, UNCOVER = 0x40, 0x80, 0x7F, 0x7E, 0x7C      # subids; the rest are items
RING = 0x7D
RING_LAYOUT, RING_BLOCK = 0x1A, (5, 5)           # blocks all around the stairs, one of them loose
FIFTY, HUNDRED = 0x0B, 0x0C                      # the game's numbers for that many Rupees

CODE = f"""
main:                       ; d = this object
    call $268F              ; return while the room scrolls
    ld e,$42
    ld a,(de)
    ld b,a
    bit 7,b
    jp nz,person
    cp ${EXIT:x}
    jp z,exit
    cp ${DARK:x}
    jp z,dark
    cp {UNCOVER}
    jp z,uncover
    cp {RING}
    jp z,ring
    cp {ending.POWER}
    jr c,item
    ld hl,$4000             ; one of those in ending.py
    ld e,{ending.BANK}
    jp $008A                ; interBankCall

item:
    call $1956              ; getThisRoomFlags
    and ${ITEM_FLAG:x}
    jp nz,$3AD9             ; interactionDelete
    ld e,$44
    ld a,(de)
    or a
    jr nz,carry
    bit 6,b
    jr z,make
    ld a,($CC30)            ; wNumEnemies
    or a
    ret nz
    push bc
    ld a,$4D                ; the puzzle is solved
    call $0C74              ; playSound
    call $24AD              ; objectCreatePuff
    pop bc
make:
    ld a,b
    and $1F
    ld b,a
    add a,a
    ld c,a
    push bc
    call $3AC6              ; getFreeInteractionSlot
    pop bc
    ret nz
    ld (hl),${TREASURE:x}
    inc l
    push hl
    ld a,b
    ld b,0
    ld hl,treasures
    add hl,bc
    ld b,(hl)
    inc hl
    ld c,(hl)
    pop hl
    ld (hl),b
    inc l
    ld (hl),c
    cp ${TRIFORCE:x}
    jr nz,here
    ld a,($CC55)            ; which piece: wDungeonIndex - 1
    dec a
    ld l,$78
    ld (hl),a
here:
    call $21FD              ; objectCopyPosition
    ld e,$42
    ld a,(de)
    and {CARRIED}
    jp z,$3AD9
    ld e,$70                ; the first of those that carry things
    ld a,h
    ld (de),a
    ld h,$D0
search:
    ld l,$80
    ld a,(hl+)
    or a
    jr z,not_him
    ld bc,carriers
known:
    ld a,(bc)
    or a
    jr z,not_him
    cp (hl)
    jr z,him
    inc bc
    jr known
him:
    inc e
    ld a,h
    ld (de),a
    inc e
    ld a,(hl)
    ld (de),a
    ld e,$44
    ld a,1
    ld (de),a
    jr carry
not_him:
    inc h
    ld a,h
    cp $E0
    jr nz,search
    jp $3AD9

carry:                      ; the item goes where he goes, in front of him
    ld e,$70
    ld a,(de)
    ld b,a
    inc e
    ld a,(de)
    ld h,a
    inc e
    ld l,$80
    ld a,(hl+)
    or a
    jr z,drop
    ld a,(de)
    cp (hl)
    jr nz,drop
    ld d,b
    ld e,$4B
    ld l,$8B
    ld a,(hl)
    ld (de),a
    ld e,$4D
    ld l,$8D
    ld a,(hl)
    ld (de),a
    ld e,$4F
    ld l,$8F
    ld a,(hl)
    ld (de),a
    ld e,$5A
    ld a,(de)
    or a
    ret z                   ; not ready yet
    ld a,$C1
    ld (de),a
    ret
drop:
    ld h,b
    ld l,$4B
    ld b,(hl)
    ld l,$4D
    ld c,(hl)
    push hl
    call $14A5              ; what is there?
    pop hl
    call nz,$21FD           ; no good: where it would lie without him
    ld l,$4F
    ld (hl),0
    ld l,$5A
    ld (hl),$C2
    jp $3AD9
carriers:
    db {",".join(str(foes.DUNGEON_KINDS[n].id) for n in CARRIERS)},0

uncover:                    ; stairs under a pushed block, see room_layout
    call $268F              ; returnIfScrollMode01Unset
    call $1956
    and {STAIRS_OUT}
    jp nz,$3AD9
    ld a,($CC30)            ; wNumEnemies: the block counts as one until it is pushed
    or a
    ret nz
    call $1956
    set 6,(hl)
    ld h,d
    ld l,$4B
    ld a,(hl)
    and $F0
    ld c,a
    ld l,$4D
    ld a,(hl)
    swap a
    and $0F
    or c
    ld c,a
    ld a,{STAIRS}
    call $3A52              ; setTile
    ld a,$4D
    call $0C74
    call $24AD              ; objectCreatePuff
    jp $3AD9

ring:                       ; the loose block of a ring is held fast until the room is clear,
    ld e,$44                ; but not for Link when he comes up the stairs inside it
    ld a,(de)
    or a
    jr nz,held
    inc a
    ld (de),a
    ld a,($D00B)
    sub $58
    jr nc,below
    cpl
    inc a
below:
    ld b,a
    ld a,($D00D)
    sub $78
    jr nc,beside
    cpl
    inc a
beside:
    add a,b
    cp 32
    jp c,$3AD9
    ld a,{BLOCK}
    ld (ring_block),a
    ret
held:
    ld a,($CC30)            ; wNumEnemies
    or a
    ret nz
    ld a,{PUSH_BLOCK}
    ld (ring_block),a
    jp $3AD9

dark:                       ; any flame of the candle lights the room
    ld a,({items.CANDLE_USED})
    or a
    ret z
    ld a,($C4AB)
    or a
    ret nz
    call $31FB
    jp $3AD9

exit:                       ; the piece takes Link outside
    ld e,$44
    ld a,(de)
    or a
    jr nz,wait
    call $1956
    and ${ITEM_FLAG:x}
    jp nz,$3AD9
    ld a,1
    ld (de),a
wait:
    ld e,$44
    ld a,(de)
    dec a
    jr nz,leave
    call $1956
    and ${ITEM_FLAG:x}
    ret z
    ld a,2
    ld e,$44
    ld (de),a
    ld e,$46
    ld a,180
    ld (de),a
    ld a,$81                ; nothing else moves
    ld ($CCA4),a
    ld ($CBCA),a
    ld a,$10                ; the music for an essence
    jp $0C74
leave:
    ld a,($CBA0)            ; wTextIsActive
    or a
    ret nz
    call $2387              ; interactionDecCounter1
    ret nz
    ld a,$29                ; all hearts
    ld c,$40
    call $16EB              ; giveTreasure
    xor a
    ld ({SWORD_LOST}),a     ; as whatever fills them all
    ld a,($CC55)
    add a,a
    ld c,a
    ld b,0
    ld hl,outside
    add hl,bc
    ld b,(hl)
    inc hl
    ld c,(hl)
    ld hl,$CC63             ; wWarpDestGroup
    ld (hl),$84
    inc l
    ld (hl),b
    inc l
    ld (hl),1
    inc l
    ld (hl),c
    inc l
    ld (hl),3
    xor a
    ld ($CCA4),a
    ld ($CBCA),a
    jp $3AD9

person:
    ld a,b
    and $3F
    add a,a
    add a,a
    ld c,a
    ld b,0
    ld hl,people
    add hl,bc
    ld e,$70                ; keep kind and text
    ld a,(hl+)
    ld (de),a
    ld b,a
    inc e
    inc e
    ld a,(hl+)
    ld (de),a
    ld e,$44
    ld a,(de)
    or a
    jr nz,here_already
    ld a,b
    or a
    jr z,stays
    push hl
    push bc
    call $1956
    pop bc
    pop hl
    and ${ITEM_FLAG:x}
    jr nz,gone
    ld a,b
    cp {GATE}
    jr nz,stays
    ld a,($C6BB)            ; every piece of the Triforce
    inc a
    jr nz,stays
gone:
    ld hl,$CCBA             ; wActiveTriggers: opens the door
    set 0,(hl)
    jp $3AD9
stays:
    ld a,1
    ld (de),a
    ld b,(hl)               ; borrow the looks of someone else
    inc hl
    ld c,(hl)
    ld e,$73
    ld a,b
    ld (de),a
    ld h,d
    ld l,$41
    ld (hl),b
    inc l
    ld a,(hl)
    ld (hl),c
    push af
    call $15E9              ; interactionInitGraphics
    pop af
    ld h,d
    ld l,$42
    ld (hl),a
    dec l
    ld (hl),${KEEPER:x}
    ld a,6
    call $248D              ; objectSetCollideRadius
    ld e,$71
    call $1AF2              ; objectAddToAButtonSensitiveObjectList
    ld e,$46
    ld a,40
    ld (de),a
    call $1E03              ; objectSetVisiblec2
here_already:
    ld e,$44
    ld a,(de)
    cp 3
    jr z,answer
    cp 2
    jr z,listen
    ld a,($C4AB)            ; still fading in
    or a
    jr nz,look
    call $2387
    jr nz,look
    jr say
listen:
    ld e,$71                ; Link pressed A
    ld a,(de)
    or a
    jr z,look
    xor a
    ld (de),a
    ld e,$70
    ld a,(de)
    cp {HUNGRY}
    jr z,feed
say:
    ld e,$70
    ld a,(de)
    cp {BOMBS}
    jr z,ask
    cp {LIFE}
    ld a,2
    jr nz,speak
ask:
    ld a,3
speak:
    ld e,$44
    ld (de),a
    ld e,$72
    ld a,(de)
    ld c,a
    ld b,${Texts.GROUP:x}
    call $184B              ; showText
look:                       ; his animations go by his id too
    ld h,d
    ld l,$41
    ld e,$73
    ld a,(de)
    ld (hl),a
    push hl
    call $2646              ; npcFaceLinkAndAnimate
    pop hl
    ld (hl),${KEEPER:x}
    ret
feed:
    ld a,${BAIT:x}
    call $1717              ; checkTreasureObtained
    ld a,2
    jr nc,speak
    ld a,${BAIT:x}
    call $1702              ; loseTreasure
    jr vanish
answer:
    ld a,($CBA0)
    or a
    jr nz,look
    ld a,2
    ld (de),a
    ld a,($CBA5)            ; wSelectedTextOption
    ld b,a
    ld e,$70
    ld a,(de)
    cp {LIFE}
    ld a,b
    jr z,leave_it
    or a
    jr nz,look
    ld a,{HUNDRED}
    call $1739              ; cpRupeeValue
    or a
    jr nz,look
    ld a,{HUNDRED}
    call $1751              ; removeRupeeValue
    ld hl,$C6AB             ; wMaxBombs
    ld a,(hl)
    add a,4
    daa
    ld (hl-),a
    ld (hl),a
redraw:
    ld a,$FF
    ld ($CBEA),a            ; draw the top of the screen again
paid:
    ld a,$4C                ; SND_GETITEM
    call $0C74
vanish:
    call $1956
    set 5,(hl)
    ld hl,$CCBA
    set 0,(hl)
    call $24AD
    jp $3AD9

leave_it:                   ; 0 neither, 1 life, 2 money
    or a
    jp z,look
    dec a
    jr z,life
    dec a
    jp nz,look
    ld a,{FIFTY}
    call $1739
    or a
    jp nz,look
    ld a,{FIFTY}
    call $1751
    jr paid
life:
    ld hl,$C6A2             ; wLinkHealth, then the most he can have
    ld a,(hl+)
    ld b,a
    ld a,(hl)
    cp 16
    jr nc,one_less
    dec l                   ; too few hearts: he keeps them, but only just his life
    ld (hl),1
    jr redraw
one_less:
    sub 4
    ld (hl-),a
    ld a,b
    cp 5
    jr c,redraw
    sub 4
    ld (hl),a
    jr redraw
"""


class Keeper:
    """One object that looks after whatever a room has beyond the engine's own parts."""

    def __init__(self, gb, world, texts, doors):
        self.gb, self.world, self.texts, self.doors = gb, world, texts, doors
        self.people = []

    def item(self, room, when_clear):
        carried = room["monsters"] and room["monsters"][0] in CARRIERS and not when_clear
        return room["item"] | WHEN_CLEAR * when_clear | CARRIED * bool(carried)

    def guards(self, level, room):
        return {0x36, LIFE_OR_MONEY} & {*room["monsters"]} or level == 9 and 0x4B in room["monsters"]

    def person(self, level, room):
        """The object for a room's old man, or nothing."""
        n = person(room)
        if n is None:
            return b""
        kind, look = HINT, OLD_MAN
        if n == 0x36:
            kind, look, line = HUNGRY, MOBLIN, self.world.hungry_text()
        else:
            line = self.world.person_text(level, n)
        line = BOX + game_text(line)
        if n == 0x4F and level in (1, 2, 5, 7):
            kind = BOMBS
            line += b"\x01100 Rupees?\x01 " + OPTION + b"Yes " + OPTION + b"No"
        if n == LIFE_OR_MONEY:
            kind = LIFE
            line += b"\x01A heart or\x0150 Rupees?\x01" + OPTION + b"No " + OPTION + b"Life " + OPTION + b"Money"
        if level == 9 and n == 0x4B:
            kind = GATE
        entry = bytes([kind, self.texts.add(line + b"\0"), *look])
        if entry not in self.people:
            self.people.append(entry)
        return interaction(KEEPER, PERSON | self.people.index(entry), *PERSON_AT)

    def write(self):
        table = {n: (i.treasure, i.subid) for n, i in items.ITEMS.items()}
        treasures = b"".join(bytes(table.get(n, (0, 0))) for n in range(0x20))
        out = b"\0\0" + b"".join(bytes([self.doors[n][0], self.doors[n][2][1] << 4 | self.doors[n][2][0]])
                                 for n in range(1, 10))
        size = len(assemble(CODE, 0x4000, dict(treasures=0, outside=0, people=0, ring_block=0))[0])
        names = dict(treasures=0x4000 + size, ring_block=0xCF00 | RING_BLOCK[1] << 4 | RING_BLOCK[0])
        names["outside"] = names["treasures"] + len(treasures)
        names["people"] = names["outside"] + len(out)
        code, _ = assemble(CODE, 0x4000, names)
        self.gb.write(CODE_BANK, 0x4000, code + treasures + out + b"".join(self.people))
        stub, _ = assemble(f"ld hl,$4000\n ld e,${CODE_BANK:x}\n jp $008A", 0x52D4)
        self.gb.write(8, 0x52D4, stub)
