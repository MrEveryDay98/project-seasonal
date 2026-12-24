"""Check the nine levels in the built ROM against the NES maps.

    python tools/check_dungeons.py nes.nes build/seasonal.gbc [pictures.png] [--level N]

Enters every room, compares its walls, doors and floor with the NES room, walks
through every open door, takes every item, pushes every loose block, uses every
staircase, crosses water and lava with the ladder, and goes in and out of every level; then plays
Level 1 from its door on the overworld to its piece of the Triforce. Monsters are
removed instead of fought. Runs on all processors. Exits non-zero if a check fails.
"""
import multiprocessing
import os
import sys

sys.path[:0] = [os.path.dirname(__file__), os.path.join(os.path.dirname(__file__), "..")]
from check_caves import check_way_back  # noqa: E402
from playtest import COLLISION, Game, HEALTH, ITEM_B, QUEST, TEXT_ACTIVE  # noqa: E402
from seasonal.caves import entrances  # noqa: E402
from seasonal.dungeons import (BLOCK_DOOR, BLOCK_STAIRS, BOSSES, CELLAR_ITEM_AT, DOOR_AT, FALSE_WALL, GANON,  # noqa: E402
                               KEY, LADDERS, LIFE_OR_MONEY, MOAT, NOTHING, SIDES, STEP, TRIFORCE, Levels, fit,
                               RING_BLOCK, RING_LAYOUT, person)
from seasonal.foes import DUNGEON_KINDS  # noqa: E402
from seasonal.items import BAIT, ITEMS, LADDER, MAGIC_KEY  # noqa: E402
from seasonal.nesrom import NesRom  # noqa: E402
from seasonal.tileset import DOORS  # noqa: E402
from seasonal.world import World  # noqa: E402

BUTTON = dict(N="up", E="right", S="down", W="left")
NEAR = dict(N=(0x1C, 0x78), E=(0x58, 0xD8), S=(0x90, 0x78), W=(0x58, 0x18))
ENEMIES, BOOMERANG, BOMBS = 0xCC30, 0x21, 0x03
HELD = 0x0D                                 # what Link does in the grip of a Like Like
INVINCIBLE, KNOCKED = 0xD02B, 0xD02D     # how long yet
SOLID = {0xB0, 0x94, 0xB4, 0xF4}           # first tile of blocks, statues and water
FRAME = 0xCC00                            # counts the frames of the game
OWNED, KEYS, RUPEES, MAX_BOMBS, CANDLE_LEVEL, PIECES = 0xC692, 0xC66E, 0xC6A5, 0xC6AB, 0xC6AE, 0xC6BB
DARKNESS = 0xC4AE                         # how far the picture is faded
PARTS = 8                                  # processes for the rooms


class Dungeon(Game):
    def __init__(self, rom, levels):
        super().__init__(rom)
        self.levels, self.failures, self.seen = levels, [], 0
        self.new_game()

    def check(self, what, ok):
        self.seen += 1
        if not ok:
            self.failures.append(f"{what} (at {self.state[0]}:{self.state[1]:02x}, "
                                 f"{self.state[2]:02x},{self.state[3]:02x})")
        return ok

    def enter(self, group, room):
        """Appear in a room, away from its stairs and from anyone who talks."""
        self.heal()
        for i, v in enumerate((0x80 | group, room, 0, self.clear_spot(group, room), 3)):
            self.gb.memory[0xCC63 + i] = v
        self.unharmed(110)

    def clear_spot(self, group, room):
        if (key := (group, room)) not in self.levels.layouts or key not in self.levels.rooms:
            return 0x57
        grid = self.levels.layouts[key]
        return min((p for p in range(0x11, 0x9E) if p & 15 in range(1, 14) and grid[p] == 0xA0),
                   key=lambda p: abs((p >> 4) - 8) + abs((p & 15) - 7))

    def climb(self, ladder):
        """Up out of a cellar, and off the stairs at once: who stays there may be pushed back
        down by a monster, such as the Patra above one cellar of Level 9."""
        below = self.state[:2]
        self.place(0x28, LADDERS[ladder] * 16 + 8)
        self.press("up", hold=70, wait=0)
        for _ in range(170):
            self.gb.tick(1, True)
            m = self.gb.memory
            if self.state[:2] != below and m[0xD000] and m[0xD004] == 1:
                up, y, x = self.state[:2], self.state[2] >> 4, self.state[3] >> 4
                grid = self.levels.layouts[up]
                y, x = min(((v, h) for v in range(1, 10) for h in range(1, 14)
                            if grid[v * 16 + h] == 0xA0 and abs(v - y) + abs(h - x) > 1),
                           key=lambda at: abs(at[0] - y) + abs(at[1] - x))
                self.place(y * 16 + 8, x * 16 + 8)
                still = 0                      # until the room has opened: $CD00 is 1 for good
                while still < 15:
                    self.gb.tick(1, True)
                    still = (still + 1) * (m[0xCD00] == 1)
                return up
        return self.state[:2]

    def clear(self, wait=80):
        """Take the monsters away and let the room notice."""
        m = self.gb.memory
        for a in range(0xD080, 0xE080, 0x100):
            for i in range(0x40):
                m[a + i] = 0
            if m[a + 0x40] and m[a + 0x41] == BOOMERANG:       # it outlives who threw it
                m[a + 0x40:a + 0x80] = [0] * 0x40
        if m[0xD004] == HELD:                       # by a Like Like that is no more: it lets go
            m[0xD005], m[0xD024] = 4, m[0xD024] | 0x80
        m[ENEMIES] = 0
        self.gb.tick(wait, True)

    def close_text(self):
        for _ in range(15):
            if not self.gb.memory[TEXT_ACTIVE]:
                return
            self.gb.tick(30, True)
            self.press("a", wait=15)

    def go(self, side, hold=50):
        self.heal()
        self.gb.memory[INVINCIBLE], self.gb.memory[KNOCKED] = 127, 0      # shots must not shove him
        self.place(*NEAR[side])
        self.press(BUTTON[side], hold=hold, wait=50)

    def flags(self):
        return self.gb.memory[0xC500 + (self.state[0] & ~2) * 0x100 + self.state[1]]

    def item_place(self, key):
        """Where the item of a room lies now: a monster may have carried it off."""
        m = self.gb.memory
        for a in range(0xD240, 0xE040, 0x100):
            if m[a] and m[a + 1] == 0x60:
                return m[a + 0x0B], m[a + 0x0D]
        return self.levels.item_at(key)

    def fluent(self):
        """Does the game keep up? With many monsters it runs at half its speed."""
        before = self.gb.memory[FRAME]
        self.gb.tick(10, True)
        return self.gb.memory[FRAME] - before & 0xFF > 7

    def take_item(self, key):
        self.clear()
        self.heal()
        self.place(*self.item_place(key))
        self.gb.tick(40, True)
        self.told = bool(self.gb.memory[TEXT_ACTIVE])
        self.close_text()
        return bool(self.flags() & 0x20)


def ways(grid, starts, solid, ditch):
    """What can be reached from each start, with the ladder over single squares of ditch."""
    def reach(at):
        seen, todo = set(), [at]
        while todo:
            x, y = p = todo.pop()
            if p in seen:
                continue
            seen.add(p)
            for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
                for n in (1, 2):
                    q = x + dx * n, y + dy * n
                    if not (0 <= q[1] < len(grid) and 0 <= q[0] < len(grid[0])):
                        break
                    if grid[q[1]][q[0]] in ditch and n == 1:
                        continue
                    if grid[q[1]][q[0]] not in solid and grid[q[1]][q[0]] not in ditch:
                        todo.append(q)
                    break
        return seen
    return [[b in reach(a) for b in starts] for a in starts]


def check_ways(g, key):
    """The same doors must lead to the same doors as on the NES, blocks in place."""
    levels = g.levels
    room, grid = levels.rooms[key], levels.layouts[key]
    ours = [grid[y * 16 + 1:y * 16 + 14] for y in range(1, 10)]
    theirs = [[t[0] for t in row] for row in room["grid"]]
    sides = [s for s in SIDES if room["doors"][s] != "wall"]
    at = dict(N=(6, 0), E=(12, 4), S=(6, 8), W=(0, 4))
    nes = dict(N=(5, 0), E=(11, 3), S=(5, 6), W=(0, 3))
    ditch = {0xFD, 0x61, 0x62, 0x63, 0x64, 0x65}
    g.check(f"Level {levels.level_of[key]} room {room['room']:02x}: the ways between the doors",
            ways(ours, [at[s] for s in sides], {0x1D, 0x1C, 0x26, 8, 9}, ditch)
            == ways(theirs, [nes[s] for s in sides], {0xB0, 0x94, 0xB4}, {0xF4}))


def check_room(g, key):
    levels, m = g.levels, g.gb.memory
    room, start = levels.rooms[key], key in levels.start.values()
    name = f"Level {levels.level_of[key]} room {room['room']:02x}"
    g.enter(*key)
    if not g.check(f"{name}: can be entered", g.state[:2] == key):
        return
    # Walls and doors. Shutters may have opened already.
    for n, side in enumerate(SIDES):
        x, y = DOOR_AT[side]
        kind, tile = levels.doors_of(key)[side], m[0xCF00 + y * 16 + x]
        want = dict(open={0xA0}, wall={0xB0 + n}, bombable={0x30 + n}, key={0x70 + n},
                    shutter={0x78 + n, 0xA0})
        want["key 2"], want[FALSE_WALL] = want["key"], want["wall"]
        if not (start and side == "S"):
            g.check(f"{name}: {kind} {side} is tile {tile:02x}", tile in want[kind])
    check_ways(g, key)
    # The floor: every NES square, wherever it went.
    xs, ys = fit(room["grid"])
    skip = {(6, 8), (7, 8), (8, 8), (6, 9), (7, 9), (8, 9)} if start else set()
    skip.add(levels.places[key].get("block"))
    for j, y in enumerate(ys, 1):
        for i, x in enumerate(xs, 1):
            if (i, j) not in skip and m[0xCF00 + j * 16 + i] not in (8, 9):      # torches
                solid = m[COLLISION + j * 16 + i] in (0x0F, 0x10)
                g.check(f"{name}: square {i},{j}", solid == (room["grid"][y][x][0] in SOLID))
    if set(room["monsters"]) & BOSSES:     # their death sets the flag that brings out stairs
        g.check(f"{name}: nothing for a dying boss to open",
                not set(levels.layouts[key]) & {0x1E, 0x40, 0x41, 0x42, 0x43, 0x8D})
    if GANON in room["monsters"]:
        g.check(f"{name}: dark", m[DARKNESS])
        g.gb.tick(150, True)
        g.check(f"{name}: then lit for the fight", not m[DARKNESS])
    g.close_text()
    if room["item"] in ITEMS and room["item"] not in (NOTHING, TRIFORCE):
        g.check(f"{name}: item {room['item']:02x}", g.take_item(key) or g.take_item(key))
        g.check(f"{name}: a message about it, unless it is a key", g.told == (room["item"] != KEY))
        g.enter(*key)
        g.check(f"{name}: no chest of the other game when Link is back",
                0xF0 not in m[0xCF00:0xCFA0])
    if "block" in levels.places[key]:
        check_block(g, key, name)
    check_ditch(g, key, name)
    for side in SIDES:
        if levels.doors_of(key)[side] not in ("open", FALSE_WALL) or start and side == "S":
            continue
        for _ in range(3):             # a monster may push Link off his way
            g.enter(*key)
            g.gb.tick(60 * bool(person(room)), True)
            g.close_text()
            g.clear(5)
            g.go(side)
            if there := g.state[:2] == (key[0], key[1] + STEP[side]):
                break
        g.check(f"{name}: walk {side}", there)
        g.close_text()


def check_ditch(g, key, name):
    """Nobody walks into the water or lava; the ladder spans one square of it."""
    grid, m = g.levels.layouts[key], g.gb.memory
    ditch = set(MOAT[g.levels.level_of[key]])
    spans = [(x, y, dx, dy) for dx, dy in ((0, -1), (-1, 0)) for y in range(2, 9) for x in range(2, 13)
             if grid[y * 16 + x] in ditch and grid[(y + dy) * 16 + x + dx] == grid[(y - dy) * 16 + x - dx] == 0xA0]
    if not spans:
        return
    x, y, dx, dy = spans[0]
    at = OWNED + LADDER // 8
    for ladder in (False, True):
        for _ in range(3):                 # a shot still in the air may push Link off his way
            g.enter(*key)
            m[at] = m[at] & ~(1 << LADDER % 8) | ladder << LADDER % 8
            g.clear(60)
            g.heal()
            g.place((y - dy) * 16 + 8, (x - dx) * 16 + 8)
            g.press("up" if dy else "left", hold=45 if g.fluent() else 75, wait=30)
            moved = abs((y - dy) * 16 + 8 - g.state[2]) + abs((x - dx) * 16 + 8 - g.state[3])
            fine, unhurt = moved >= 28 if ladder else moved < 12, m[HEALTH] == m[HEALTH + 1]
            if fine and unhurt:
                break
        g.check(f"{name}: the ditch at {x},{y} {'with' if ladder else 'without'} the ladder", fine)
        g.check(f"{name}: no harm from the ditch", unhurt)
    m[at] &= ~(1 << LADDER % 8)


def check_door(g, level):
    """In from the overworld and out again. A hidden way in is opened by hand."""
    m = g.gb.memory
    screen, (x, y), out = g.levels.doors[level]
    kind = entrances(g.levels.world)[screen][1]
    group, start = g.levels.start[level]
    g.warp(screen)
    g.clear(5)
    if m[0xCF00 + y * 16 + x] not in DOORS:
        m[0xCF00 + y * 16 + x], m[COLLISION + y * 16 + x] = DOORS[0], 0
        g.place(y * 16 + 8, x * 16 + 8)
        g.gb.tick(190, True)
    else:
        g.place(y * 16 + 0x18, x * 16 + 8)
        g.press("up", hold=40, wait=150)
    if not g.check(f"Level {level}: its door leads in", g.state[:2] == (group, start)):
        return
    g.check(f"Level {level}: its name is shown", m[TEXT_ACTIVE])
    g.close_text()
    g.check(f"Level {level}: death returns here", tuple(m[0xC62B:0xC62D]) == (group, start))
    g.place(0x90, 0x78)
    g.press("down", hold=60, wait=0)
    for _ in range(2):                     # or a monster may bump into him
        m[INVINCIBLE] = 127
        g.gb.tick(75, True)
    g.check(f"Level {level}: the way out", g.state[:2] == (4, screen))
    g.clear(5)
    landed = g.state[3] >> 4, g.state[2] >> 4
    g.check(f"Level {level}: and to the right spot", landed == out)
    check_way_back(g, (x, y), landed, f"Level {level}", g.check)
    if kind == "burnable tree" and (x, y) == out:      # on the hole itself: he can step off either way
        for button in "left", "right":
            g.enter(group, start)
            g.close_text()
            g.clear(5)
            g.place(0x90, 0x78)
            g.press("down", hold=60, wait=150)
            m[0xCF00 + y * 16 + x], m[COLLISION + y * 16 + x] = DOORS[0], 0
            g.press(button, hold=24, wait=60)
            g.check(f"Level {level}: out and to the {button}", g.state[0] == 4 and g.state[3] >> 4 != x)


def push_way(levels, key):
    """A way that the loose block of a room can go: (button, dx, dy)."""
    x, y = levels.places[key]["block"]
    grid = levels.layouts[key]
    def free(x, y):
        return 0 < x < 14 and 0 < y < 10 and grid[y * 16 + x] == 0xA0
    for button, dx, dy in (("left", -1, 0), ("right", 1, 0), ("up", 0, -1), ("down", 0, 1)):
        if free(x + dx, y + dy) and free(x - dx, y - dy):
            return button, dx, dy


def push(g, key, way):
    (x, y), (button, dx, dy) = g.levels.places[key]["block"], way
    g.place((y - dy) * 16 + 8, (x - dx) * 16 + 8)
    g.press(button, hold=60, wait=90)
    return g.gb.memory[0xCF00 + y * 16 + x] != 0x1C


def check_block(g, key, name):
    """Push the block once the monsters are gone, and see what it opens."""
    levels, m = g.levels, g.gb.memory
    room = levels.rooms[key]
    if not (way := push_way(levels, key)):
        g.check(f"{name}: the block has nowhere to go", False)
        return
    counted = [n for n in room["monsters"] if n in DUNGEON_KINDS and DUNGEON_KINDS[n].counts]
    if room["layout"] == RING_LAYOUT and counted:
        g.enter(*key)
        g.close_text()
        m[INVINCIBLE] = 127
        push(g, key, way)
        x, y = levels.places[key]["block"]
        g.check(f"{name}: the block is fast while there are monsters", m[0xCF00 + y * 16 + x] != 0xA0)
    for _ in range(3):                 # a shot still in the air may push Link off his way
        g.enter(*key)
        g.close_text()
        g.clear(30)
        if moved := push(g, key, way):
            break
    g.check(f"{name}: the block moves", moved)
    if room["trigger"] == BLOCK_DOOR:
        for n, side in enumerate(SIDES):
            if room["doors"][side] == "shutter":
                dx, dy = DOOR_AT[side]
                g.check(f"{name}: the block opens {side}", m[0xCF00 + dy * 16 + dx] == 0xA0)
    if room["trigger"] == BLOCK_STAIRS:
        x, y = levels.places[key]["stairs"][0]
        g.check(f"{name}: the block uncovers the stairs", m[0xCF00 + y * 16 + x] in (0x44, 0x45, 0x46, 0x47))


def check_cellar(g, key):
    """Down the stairs, along, and up the other ladder."""
    levels, cellar = g.levels, g.levels.cellars[key]
    name = f"Level {levels.level_of[key]} cellar {cellar['room']:02x}"
    ends = [cellar["left"]] if cellar["cellar"] else [cellar["left"], cellar["right"]]
    for i, room in enumerate(ends):
        above = key[0], room | 0x80
        if not levels.places[above]["stairs"]:         # one can only come up there
            g.check(f"{name}: the way out in {room:02x} is one of the second quest's", "out" in cellar)
            continue
        x, y = levels.places[above]["stairs"][0]
        g.gb.memory[0xC500 + above[0] * 0x100 + above[1]] |= 0xC0      # the stairs are out
        g.enter(*above)
        g.close_text()
        g.clear(20)
        g.place(y * 16 + 8, x * 16 + 8)
        g.gb.tick(170, True)
        if not g.check(f"{name}: the stairs of {room:02x} lead down", g.state[:2] == (key[0] + 2, key[1])):
            continue
        if cellar["cellar"]:
            g.place(*CELLAR_ITEM_AT)
            g.gb.tick(60, True)
            g.close_text()
            g.check(f"{name}: item {cellar['item']:02x}", g.flags() & 0x20)
        out = len(ends) - 1 - i
        up = g.climb(out)
        there = key[0], ends[out] | 0x80
        g.check(f"{name}: up the ladder to {ends[out]:02x}", up == g.state[:2] == there)
        if levels.places[there].get("block") == RING_BLOCK and levels.rooms[there]["layout"] == RING_LAYOUT:
            for _ in range(3):             # a monster may push him back down
                g.enter(*there)
                g.close_text()
                g.clear(20)
                g.place(0x58, 0x78)
                g.gb.tick(170, True)
                g.place(0x28, LADDERS[out] * 16 + 8)
                g.press("up", hold=70, wait=100)
                g.gb.memory[INVINCIBLE] = 127
                x, y = RING_BLOCK
                g.place(y * 16 + 8, x * 16 + 24)
                g.press("left", hold=60, wait=60)
                if free := g.gb.memory[0xCF00 + y * 16 + x] == 0xA0:
                    break
            g.check(f"{name}: up there Link can push his way out", free)


def check_rooms(args):
    nes, rom, part, level = args
    levels = Levels(World(NesRom.load(nes), QUEST))
    keys = [k for k in (*levels.rooms, *levels.cellars) if level in (None, levels.level_of[k])]
    g = Dungeon(rom, levels)
    g.gb.memory[HEALTH + 1] = 14 * 4       # enough to live through any visit
    for n in range(1, 10)[part::PARTS]:
        if level in (None, n):
            check_door(g, n)
    for key in keys[part::PARTS]:
        g.heal()
        (check_cellar if key in levels.cellars else check_room)(g, key)
    g.close()
    return g.failures, g.seen


def check_specials(args):
    """What needs an item from elsewhere, and what only happens in one room."""
    nes, rom = args
    levels = Levels(World(NesRom.load(nes), QUEST))
    g = Dungeon(rom, levels)
    m = g.gb.memory
    m[HEALTH + 1] = 14 * 4

    def give(treasure):
        m[OWNED + treasure // 8] |= 1 << treasure % 8

    def visit(level, room):
        g.enter(5 if level > 6 else 4, 0x80 | room)
        g.gb.tick(90, True)
        g.close_text()

    def leaves(side):
        before = g.state[:2]
        g.go(side, 60)
        g.close_text()
        return g.state[:2] == (before[0], before[1] + STEP[side])

    for key, room in levels.rooms.items():
        if room["item"] == TRIFORCE and (level := levels.level_of[key]) < 9:
            m[PIECES] = 0
            g.enter(*key)
            g.take_item(key)
            g.gb.tick(60, True)
            g.check(f"Level {level}: its own piece of the Triforce", m[PIECES] == 1 << level - 1)
            g.close_text()
            g.gb.tick(480, True)
            g.check(f"Level {level}: the piece leads out", g.state[:2] == (4, levels.doors[level][0]))

    level, lock, side = next((levels.level_of[k], r["room"], s) for k, r in levels.rooms.items()
                             for s in SIDES if r["doors"][s] == "key" and not r["monsters"] and not r["dark"])
    m[KEYS] = 0
    visit(level, lock)
    g.check("no key, no way", not leaves(side))
    give(MAGIC_KEY)
    visit(level, lock)
    g.check("the magical key opens a lock", leaves(side))
    g.check("and is not used up", m[KEYS] == 0)

    for number, param in ((6, 1), (7, 2)):
        dark = next(k for k, r in levels.rooms.items() if r["dark"] and not r["monsters"].count(GANON))
        candle = ITEMS[number]
        give(candle.treasure)
        m[ITEM_B], m[CANDLE_LEVEL] = candle.treasure, param
        g.enter(*dark)
        g.clear(60)
        g.check(f"{candle.name}: the room is dark", m[DARKNESS])
        g.press("b", wait=70)
        g.check(f"{candle.name}: one flame lights it", not m[DARKNESS])

    def talk(level, room, then=""):
        visit(level, room)
        g.place(0x58, 0x78)
        g.press("up", hold=6, wait=6)
        g.press("a", wait=100)
        for button in then:
            g.press(button, wait=10)
        g.close_text()
        g.gb.tick(120, True)

    def people(kind):
        return [(levels.level_of[k], r["room"], r) for k, r in levels.rooms.items() if person(r) == kind]

    for level, room, _ in people(0x36):
        m[OWNED + BAIT // 8] &= ~(1 << BAIT % 8)
        visit(level, room)
        g.check(f"Level {level}: the hungry one stays", not leaves("N"))
        give(BAIT)
        talk(level, room)
        g.check(f"Level {level}: he takes the food and goes", leaves("N"))

    for level, room, _ in people(0x4F):
        if level not in (1, 2, 5, 7):
            continue
        m[RUPEES], m[RUPEES + 1], bombs = 0x50, 1, m[MAX_BOMBS]
        m[ITEM_B] = BOMBS
        give(BOMBS)
        talk(level, room)
        g.check(f"Level {level}: room for four more bombs", m[MAX_BOMBS] - bombs in (4, 10))        # decimal
        g.check(f"Level {level}: for 100 Rupees", (m[RUPEES + 1], m[RUPEES]) == (0, 0x50))
        def bar():
            return g.gb.screen.image.convert("RGB").crop((0, 0, 160, 16)).tobytes()
        shown = bar()
        for _ in range(2):
            g.press("start", wait=90)
        g.check(f"Level {level}: they are shown at once", shown == bar())

    for level, room, r in people(LIFE_OR_MONEY):
        shut = [s for s in SIDES if r["doors"][s] == "shutter"]
        def again(rupees, most, now):
            m[0xC500 + (5 if level > 6 else 4) * 0x100 + (0x80 | room)] = 0
            m[RUPEES], m[RUPEES + 1], m[HEALTH + 1], m[HEALTH] = rupees, 0, most, now
        name = f"Level {level} room {room:02x}: life or money"
        again(0x60, 56, 56)
        visit(level, room)
        g.check(f"{name}: he holds the doors", not leaves(shut[0]))
        for what, keys, before, after in (
                ("neither", ("a",), (0x60, 56, 56), (0x60, 56, 56)),
                ("no money", ("right", "right", "a"), (0x49, 56, 56), (0x49, 56, 56)),
                ("money", ("right", "right", "a"), (0x60, 56, 56), (0x10, 56, 56)),
                ("life", ("right", "a"), (0x60, 56, 56), (0x60, 52, 52)),
                ("life, hurt", ("right", "a"), (0x60, 56, 30), (0x60, 52, 26)),
                ("life with little left", ("right", "a"), (0x60, 12, 12), (0x60, 12, 1))):
            again(*before)
            visit(level, room)
            m[RUPEES], m[HEALTH + 1], m[HEALTH] = before
            m[INVINCIBLE] = 127
            g.place(0x58, 0x78)
            g.press("up", hold=6, wait=6)
            for _ in range(3):             # the demand, the prices, the answers
                g.press("a", wait=120)
            for button in keys:
                g.press(button, wait=12)
            g.gb.tick(150, True)
            g.close_text()
            got = m[RUPEES], m[HEALTH + 1], m[HEALTH]
            g.check(f"{name}: {what} {got}", got == after)
            if before != after:
                g.check(f"{name}: {what} opens the way", leaves(shut[-1]))
        m[HEALTH + 1] = 56

    gate = next(room for level, room, _ in people(0x4B) if level == 9)
    m[PIECES] = 0x7F
    visit(9, gate)
    g.check("Level 9: closed with seven pieces", not leaves("N"))
    m[PIECES] = 0xFF
    visit(9, gate)
    g.check("Level 9: open with eight", leaves("N"))
    g.close()
    return g.failures, g.seen


def play_level_1(args):
    """The whole of Level 1 in the order the NES asks for it."""
    nes, rom, picture = args
    levels = Levels(World(NesRom.load(nes), QUEST))
    g = Dungeon(rom, levels)
    m = g.gb.memory

    def at(room):
        return g.state[:2] == (4, 0x80 | room)

    def go(side, room, why=""):
        g.go(side, 80)
        g.close_text()
        g.check(f"Level 1: {side} into {room:02x} {why}", at(room))

    def item(room):
        g.check(f"Level 1: the item of {room:02x}", g.take_item((4, 0x80 | room)))

    screen, (x, y), _ = levels.doors[1]
    g.warp(screen)
    g.shot()
    g.place(y * 16 + 0x1C, x * 16 + 8)
    g.press("up", hold=40, wait=150)
    g.shot()
    g.check("Level 1: its door leads in", at(0x73))
    g.check("Level 1: its name is shown", m[TEXT_ACTIVE])
    g.close_text()
    g.check("Level 1: death returns here", tuple(m[0xC62B:0xC62D]) == (4, 0xF3))
    g.go("N", 60)
    g.close_text()
    g.check("Level 1: the first door is locked", at(0x73))
    go("W", 0x72)
    g.shot()
    item(0x72)
    go("E", 0x73)
    go("E", 0x74)
    item(0x74)
    go("W", 0x73)
    g.check("Level 1: two keys", m[0xC66E] == 2)
    go("N", 0x63, "with a key")
    g.check("Level 1: it cost one", m[0xC66E] == 1)
    go("N", 0x53)
    g.go("N", 60)
    g.close_text()
    g.check("Level 1: a cracked wall holds", at(0x53))
    g.shot()
    item(0x53)
    m[0xC692] |= 8                     # a bomb for the wall
    m[0xC6AA] = m[0xC6AB] = 8
    m[ITEM_B] = 3
    g.place(0x14, 0x78)
    m[0xD008] = 0
    g.press("b", wait=16)
    g.press("b", wait=20)
    g.place(0x68, 0x78)
    g.gb.tick(130, True)
    go("N", 0x43, "through the bombed wall")
    item(0x43)
    go("W", 0x42)
    g.go("W", 60)
    g.check("Level 1: the shutter holds", at(0x42))
    g.clear()
    x, y = levels.places[4, 0xC2]["block"]
    g.place(y * 16 + 8, x * 16 + 24)
    g.press("left", hold=70, wait=90)
    g.shot()
    g.go("W", 80)
    g.check("Level 1: pushing the block opens it", at(0x41))
    g.gb.tick(60, True)
    g.shot()
    g.check("Level 1: the old man speaks", m[TEXT_ACTIVE])
    g.close_text()
    go("E", 0x42)
    go("E", 0x43)
    go("E", 0x44, "with a key")
    item(0x44)
    go("E", 0x45)
    item(0x45)
    go("N", 0x35, "with a key")
    g.shot()
    g.clear()
    hearts = m[HEALTH + 1]
    item(0x35)
    g.check("Level 1: one more heart", m[HEALTH + 1] == hearts + 4)
    go("E", 0x36)
    g.shot()
    g.place(0x70, 0x78)
    g.press("up", hold=30, wait=100)
    g.close_text()
    g.shot()
    g.gb.tick(450, True)
    g.shot()
    g.check("Level 1: the Triforce leads out", g.state[:2] == (4, screen))
    if picture:
        g.save_shots(picture)
    g.close()
    return g.failures, g.seen


def main():
    args, level = sys.argv[1:], None
    if "--level" in args:
        i = args.index("--level")
        level = int(args[i + 1])
        del args[i:i + 2]
    nes, rom, picture = args[0], args[1], args[2] if len(args) > 2 else None
    with multiprocessing.Pool() as pool:
        runs = [pool.apply_async(play_level_1, ((nes, rom, picture),))] if QUEST == 1 else []
        specials = pool.apply_async(check_specials, ((nes, rom),))
        results = pool.map(check_rooms, [(nes, rom, p, level) for p in range(PARTS)], 1)
        results += [run.get() for run in (*runs, specials)]
    failures = [f for r in results for f in r[0]]
    print("\n".join("FAIL  " + f for f in failures))
    print(f"{sum(r[1] for r in results) - len(failures)} checks passed, {len(failures)} failed")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
