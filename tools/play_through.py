"""Play the whole adventure in the built ROM: the sword, Levels 1 to 9, the ending.

    python tools/play_through.py nes.nes seasons.gbc build/seasonal.gbc [--level N] [-v]

Every level is entered from the overworld, and what opens it, and every door, lock,
cracked wall, block and staircase in it, is opened with the buttons and the items that
the player would have by then. Bosses are fought, other monsters are removed. Things are
bought with money that the monsters would have left. Link steps from door to door inside
a room without walking there; that the ways exist is checked by check_dungeons.py. Some
levels are left in the middle by saving, going back to the title and continuing.

The nine parts run side by side. Each starts with what the parts before it have to end
with, and fails if it does not end with what the next one starts with. The levels are
also searched for ways to run out of keys. Exits non-zero if something is wrong.
"""
import multiprocessing
import os
import sys

sys.path[:0] = [os.path.dirname(__file__), os.path.join(os.path.dirname(__file__), "..")]
from check_dungeons import (BUTTON, CANDLE_LEVEL, ENEMIES, KEYS, MAX_BOMBS, NEAR,  # noqa: E402
                            OWNED, PIECES, push, push_way)
from check_foes import BLOW, BOSSES, FEED, FLUTE, ITEM_A, SHOTS, WAY, Arena, fight, targets  # noqa: E402
from check_foes import GANON as BY_SILVER  # noqa: E402
from check_caves import FLAGS  # noqa: E402
from check_map import restart  # noqa: E402
from check_secrets import Player, act  # noqa: E402
from playtest import HEALTH, ITEM_B, QUEST, SWORD_LEVEL, TEXT_ACTIVE, play_cave  # noqa: E402
from seasonal import caves, ending, items, quests, secrets  # noqa: E402
from seasonal.build import START_ROOM  # noqa: E402
from seasonal.dungeons import (BLOCK_DOOR, CELLAR_ITEM_AT, CLEAR, GANON, KEY, HEART,  # noqa: E402
                               FALSE_WALL, LADDERS, NOTHING, SIDES, STEP, TRIFORCE, Levels, person)
from seasonal.foes import DUNGEON_KINDS, ZELDA  # noqa: E402
from seasonal.gbrom import GbRom  # noqa: E402
from seasonal.items import ITEMS  # noqa: E402
from seasonal.nesrom import NesRom  # noqa: E402
from seasonal.tileset import Tileset  # noqa: E402
from seasonal.world import World  # noqa: E402

BOMBS, CANDLE, FLUTE_ITEM, ARROWS, BOW_ITEM, SILVER, RAFT, LADDER, BAIT, MAGIC_KEY = (
    0x00, 0x06, 0x05, 0x08, 0x0A, 0x09, 0x0C, 0x0D, 0x04, 0x0B)
WOODEN, WHITE, MAGICAL = 1, 2, 3
BRACELET = 0x14
BOMB_COUNT = MAX_BOMBS - 1
FACING = 0xD008
OPPOSITE = dict(N="S", S="N", E="W", W="E")
# Levels go by their place in the NES's data; in the second quest that is not their number.
ORDER = {1: [1, 2, 3, 4, 5, 6, 7, 8, 9], 2: [1, 3, 2, 5, 4, 6, 8, 7, 9]}[QUEST]
# What Link gets outside before each level: NES items, bought or taken.
ERRANDS = {1: {1: [WOODEN, BOMBS, CANDLE], 3: [WHITE], 6: [ARROWS], 7: [BAIT],
               9: [HEART, HEART, HEART, MAGICAL]},
           2: {1: [WOODEN, BOMBS, CANDLE], 2: [WHITE, BAIT], 4: [ARROWS], 5: [BRACELET], 7: [BAIT],
               9: [HEART, HEART, HEART, MAGICAL]}}[QUEST]
PRICED = {BOMBS, CANDLE, ARROWS, BAIT}
SAVES = {2: 6, 5: 9, 8: 12, 9: 20}          # level: after how many rooms to save and go on
HUNGRY, GATE, LIFE_OR_MONEY = 0x36, 0x4B, 0x51


def before(level):
    """The levels that come first."""
    return ORDER[:ORDER.index(level)]


def pieces(levels):
    """The parts of the Triforce that these hold, as the game notes them."""
    return sum(1 << n - 1 for n in levels if n < 9)


def goods(levels, level):
    """NES items that a level holds, in no order."""
    out = [r["item"] for k, r in levels.rooms.items() if levels.level_of[k] == level]
    out += [c["item"] for k, c in levels.cellars.items() if levels.level_of[k] == level and c["cellar"]]
    return [n for n in out if n in ITEMS and n != NOTHING]


def expected(levels, level):
    """What Link has when he sets out for a level: (treasures, sword, hearts)."""
    got, eaten = [], False
    for n in before(level):
        got += ERRANDS.get(n, []) + goods(levels, n)
        if any(person(r) == HUNGRY for k, r in levels.rooms.items() if levels.level_of[k] == n):
            eaten = True
        elif BAIT in ERRANDS.get(n, []):
            eaten = False
    treasures = {ITEMS[n].treasure for n in got
                 if n not in (KEY, HEART, TRIFORCE, WOODEN, WHITE, MAGICAL, 0x0F, 0x18, 0x16, 0x17)}
    if eaten:
        treasures.discard(items.BAIT)
    sword = max([n for n in got if n in (WOODEN, WHITE, MAGICAL)], default=0)
    return treasures, sword, 3 + got.count(HEART)


# --- can a player run out of keys? -------------------------------------------------

class Locks:
    """Which rooms of a level can be reached with some of its locks opened."""

    def __init__(self, levels, level):
        self.levels, self.start = levels, levels.start[level]
        self.rooms = rooms = {k: r for k, r in levels.rooms.items() if levels.level_of[k] == level}
        self.goal = {k for k, r in rooms.items() if r["item"] in (TRIFORCE, ending.TRIFORCE_OF_POWER)}
        self.stairs = stairs = {}
        for k, c in levels.cellars.items():
            if levels.level_of[k] == level and not c["cellar"]:
                a, b = (k[0], c["left"] | 0x80), (k[0], c["right"] | 0x80)
                for one, other in (a, b), (b, a):
                    if levels.places[one]["stairs"]:         # some one can only come up from
                        stairs.setdefault(one, []).append(other)

    def reach(self, opened):
        """(rooms, closed locks among them, keys lying there)"""
        there, todo, locked = set(), [self.start], set()
        while todo:
            k = todo.pop()
            if k in there:
                continue
            there.add(k)
            todo += self.stairs.get(k, [])
            for side in SIDES:
                kind, to = self.levels.doors_of(k)[side], (k[0], k[1] + STEP[side])
                if kind == "wall" or to not in self.rooms:
                    continue
                lock = frozenset((k, to))
                if kind.startswith("key") and lock not in opened:
                    locked.add(lock)
                elif kind != "shutter" or may_open(self.levels, k):
                    todo.append(to)
        return there, locked, sum(self.rooms[k]["item"] == KEY for k in there)

    def traps(self):
        """Orders in which to use up all keys without a way to the Triforce."""
        seen, stuck = set(), []

        def go(opened):
            if opened in seen:
                return
            seen.add(opened)
            there, locked, keys = self.reach(opened)
            if self.goal & there:
                return
            if keys <= len(opened):
                stuck.append(sorted(f"{min(a)[1] & 127:02x}-{max(a)[1] & 127:02x}" for a in opened))
                return
            for lock in locked:
                go(opened | {lock})
        go(frozenset())
        return stuck

    def one_way(self):
        """Doors that let Link through but not back, with no way round to the entrance
        except through a lock or a cracked wall (which he may have opened by then)."""
        def leaves(k, side):
            kind = self.levels.doors_of(k)[side]
            return kind != "wall" and (kind != "shutter" or may_open(self.levels, k))
        shut = []
        for k in self.rooms:
            for side in SIDES:
                to = k[0], k[1] + STEP[side]
                if to not in self.rooms or not leaves(k, side) or leaves(to, OPPOSITE[side]):
                    continue
                there, todo = set(), [to]
                while todo:
                    q = todo.pop()
                    if q not in there:
                        there.add(q)
                        todo += self.stairs.get(q, []) + [
                            (q[0], q[1] + STEP[s]) for s in SIDES if leaves(q, s)
                            and self.levels.doors_of(q)[s] in ("open", "shutter", FALSE_WALL)
                            and (q[0], q[1] + STEP[s]) in self.rooms]
                if self.start not in there:
                    shut.append(f"{k[1] & 127:02x}>{to[1] & 127:02x}")
        return shut

    def wise(self, opened, extra):
        """The locks to open next that still let every room be reached; `extra` keys
        were brought along."""
        poor = set()

        def go(opened):
            if opened in poor:
                return False
            there, locked, keys = self.reach(opened)
            if there == set(self.rooms):
                return True
            if keys + extra > len(opened) and any(go(opened | {lock}) for lock in locked):
                return True
            poor.add(opened)
            return False
        return [lock for lock in self.reach(opened)[1] if go(opened | {lock})]


def may_open(levels, key):
    """Can the shutters of a room be opened from inside?"""
    room = levels.rooms[key]
    return room["trigger"] in CLEAR | {BLOCK_DOOR} or person(room) in (HUNGRY, GATE, LIFE_OR_MONEY)


# --- playing -----------------------------------------------------------------------
# Keys that he has to bring: this level has one more lock than keys, on the NES too. There are
# some to spare in the levels before it, and the shops have them.
SPARE = {1: {}, 2: {2: 1}}[QUEST]
SWORD_AWAY = 0xCC74
NAME, DEATHS = range(quests.NAME, quests.NAME + 6), quests.DEATHS
NOBODY = dict(monsters=[])
NEEDED = {SHOTS: (BOW_ITEM, ARROWS), FEED: (BOMBS,), BLOW: (FLUTE_ITEM,), BY_SILVER: (BOW_ITEM, SILVER)}


class Stuck(Exception):
    pass


class Hero(Arena):
    def __init__(self, nes, seasons, rom, talk=False):
        world = World(NesRom.load(nes), QUEST)
        super().__init__(rom, Levels(world))
        self.talk, self.notes, self.bombs_used = talk, [], 0
        self.outside = w = object.__new__(Player)       # the same game, played on the map
        w.gb, w.shots, w.world, w.results, w.quiet = self.gb, [], world, [], True
        w.ts = Tileset(world, GbRom.load(seasons))
        w.entrances = caves.entrances(world)
        self.secrets = {s[0]: s for s in secrets.secrets(world, w.ts)}

    def say(self, what):
        if self.talk:
            print(f"  {self.gb.frame_count:7} {what}", flush=True)

    def need(self, what, ok):
        self.say(("" if ok else "NOT ") + what)
        if not self.check(what, ok):
            self.shot()
            raise Stuck(what)

    def has(self, n):
        t = ITEMS[n].treasure
        return bool(self.m[OWNED + t // 8] >> t % 8 & 1)

    def inventory(self):
        m = self.m
        return bytes(m[OWNED:OWNED + 16]), m[SWORD_LEVEL], m[HEALTH + 1] // 4, m[PIECES], m[KEYS]

    # -- outside --

    def begin(self, level):
        """Put what the parts before this one earned in the bag."""
        m, (treasures, sword, hearts) = self.m, expected(self.levels, level)
        for t in treasures:
            self.own(t)
        self.own(items.SWORD)
        m[SWORD_LEVEL], m[HEALTH + 1] = sword, hearts * 4
        m[CANDLE_LEVEL] = 2 if any(0x07 in goods(self.levels, n) for n in before(level)) else 1
        m[BOMB_COUNT] = m[MAX_BOMBS] = 8
        m[PIECES] = pieces(before(level))
        m[KEYS] = SPARE.get(level, 0)
        self.heal()

    def cave(self, room):
        """Into the cave of a screen, whatever hides it."""
        w, (_, how, (x, y), (ex, ey)) = self.outside, self.outside.entrances[room]
        w.go(room, (ey + (how == "bombable wall")) << 4, ex << 4)
        if how == "open":
            w.place(y * 16 + 0x18, x * 16 + 8)
            w.peace()
            w.press("up", hold=40, wait=150)
        else:
            _, kind, square, spot, *_ = self.secrets[room]
            if kind == secrets.TUNE:
                w.go(room, 0x88, 0x38)
            for _ in range(3):                      # a boulder may hit him in the act
                act(w, kind, square)
                w.go(room, *(0x88, 0x38) if kind == secrets.TUNE else (0x58, 0x78))
                if self.m[FLAGS + room] & secrets.OPENED:
                    break
            w.hold(w.beside(spot), 48)
            w.gb.tick(150, True)

    def errand(self, n):
        w, m = self.outside, self.m
        if n == WOODEN:
            play_cave(self, self.need)
            return
        if n in PRICED:
            for room, (cave, how, *_) in w.entrances.items():
                if cave in caves.SHOPS and (price := dict(w.world.cave_wares(cave)).get(n)):
                    break
            self.cave(room)
            w.read()
            slot = [i for i, _ in w.world.cave_wares(cave)].index(n)
            w.rupees = 200                          # from many a monster
            paid = w.ask((0x58, 0x78, 0x98)[slot] + (4 if price > 99 else 0))
            self.need(f"{ITEMS[n].name} bought for {price} in {room:02x} (paid {paid})",
                      paid == price and self.has(n))
        elif n == BRACELET:
            room, _, square, *_ = self.secrets[0x24]
            w.go(room)
            w.quiet = False
            act(w, secrets.WOKEN, square)
            w.press(w.beside(square), hold=24, wait=30)
            w.read()
            self.need("the bracelet under the statue", self.has(BRACELET))
        elif n == HEART:
            before = m[HEALTH + 1]
            room = next(r for r, e in w.entrances.items() if e[0] == caves.TAKE_ONE and r not in self.done)
            self.done.add(room)
            self.cave(room)
            w.read()
            w.touch(0x98)
            self.need(f"a heart container in {room:02x}", m[HEALTH + 1] == before + 4)
        else:
            cave = {WHITE: 0x12, MAGICAL: 0x13}[n]
            room = next(r for r, e in w.entrances.items() if e[0] == cave)
            self.cave(room)
            w.read()
            w.touch(0x78)
            self.need(f"{ITEMS[n].name} given in {room:02x} for {m[HEALTH + 1] // 4} hearts", m[SWORD_LEVEL] == n)

    done = frozenset()

    def enter_level(self, level):
        w, (screen, (x, y), _) = self.outside, self.levels.doors[level]
        if level == 4:                               # over the water
            w.go(0x55, 0x58, 0x78)
            w.hold("up", 72)
            w.run(160)
            self.need("the raft reaches the island", self.state[:2] == (4, screen))
            w.peace()
            w.place(y * 16 + 0x18, x * 16 + 8)
            w.press("up", hold=40, wait=150)
        else:
            self.cave(screen)
        self.close_text()
        self.need(f"into Level {level} from {screen:02x}", self.state[:2] == self.levels.start[level])

    # -- inside --

    @property
    def here(self):
        return self.state[:2]

    def explore(self, level):
        """All of the level: every room, item and door. The way out comes last."""
        self.level, self.opened, self.tried, self.visited = level, set(), set(), {}
        self.locks, self.brought = Locks(self.levels, level), self.m[KEYS]
        self.rooms = {k: r for k, r in self.levels.rooms.items() if self.levels.level_of[k] == level}
        self.stairs, self.crossed = {}, ()
        for k, c in self.levels.cellars.items():
            if self.levels.level_of[k] == level:
                for n, end in enumerate([c["left"]] if c["cellar"] else [c["left"], c["right"]]):
                    to = (k[0], (c["left"] if n or c["cellar"] else c["right"]) | 0x80)
                    if self.levels.places[k[0], end | 0x80]["stairs"]:
                        self.stairs[k[0], end | 0x80] = k, n, to
        last = {k for k in self.rooms if self.levels.rooms[k]["item"] in (TRIFORCE, ending.TRIFORCE_OF_POWER)}
        goal = last - {k for k in last if self.levels.rooms[k]["item"] != TRIFORCE}
        last |= {k for k in self.rooms if ZELDA in self.levels.rooms[k]["monsters"]}
        self.visit()
        while True:
            if len(self.visited) == SAVES.get(level) and level not in self.done:
                self.reload(level)
            missing = set(self.rooms) - set(self.visited) - last

            def new(k):
                return k not in self.visited and k not in goal and not self.lacks(self.rooms.get(k, NOBODY))
            route = (self.route(new, last)
                     or self.route_to_door("bombable", last)
                     or self.m[KEYS] and self.route_to_door("key", last)
                     or self.has(MAGIC_KEY) and self.route_to_door("key", last))
            if not route and missing and goal:      # some lie beyond the Triforce
                self.crossed = goal
                route = self.route(new, last - goal)
            if not route:
                if missing and self.shut_in():
                    self.reload(level)
                    continue
                break
            for step in route:
                self.follow(*step)
        self.need(f"Level {level}: every room seen; missing {self.names(missing)}, "
                  f"{self.m[KEYS]} keys left", not missing)
        shut = [d for k in self.rooms for s in SIDES if (d := (k, s)) not in self.opened
                and self.levels.doors_of(k)[s].startswith(("key", "bomb"))
                and self.beyond(k, s) not in last]
        if shut:
            self.notes.append(f"Level {level}: {len(shut) // 2} locks left, for want of keys")
        self.check(f"Level {level}: every cracked wall and, while there are keys, every lock opened",
                   not shut or not self.m[KEYS] and all(self.levels.doors_of(k)[s] != "bombable" for k, s in shut))
        self.crossed = ()
        if self.here in goal:
            self.visit()
            return
        route = self.route(lambda k: k in last, ())
        while route:
            for step in route:
                self.follow(*step)
                if self.here not in self.rooms:
                    return
            route = self.route(lambda k: k in last and k not in self.visited, ())

    def names(self, rooms):
        return " ".join(sorted(f"{k[1] & 127:02x}" for k in rooms)) or "none"

    def beyond(self, k, side):
        return k[0], k[1] + STEP[side]

    def ways(self, k, last):
        """(how, where to) for each way on that needs nothing to be used up."""
        for side in SIDES:
            kind, to = self.levels.doors_of(k)[side], self.beyond(k, side)
            if to in self.rooms and to not in last and (
                    kind in ("open", FALSE_WALL) or (k, side) in self.opened
                    or kind == "shutter" and may_open(self.levels, k) and (k, side) not in self.tried):
                yield side, to
        if k in self.stairs and self.stairs[k][2] not in last:
            yield "stairs", self.stairs[k][2]

    def route(self, wanted, last):
        """Steps to the nearest room that is wanted, which may be a cellar."""
        came, todo = {self.here: None}, [self.here]
        for k in todo:
            if k in self.stairs and self.stairs[k][0] not in self.visited and not last == ():
                came[self.stairs[k][0]] = k, "stairs"
                k = self.stairs[k][0]
            elif not wanted(k) or k == self.here and k in self.visited:
                for how, to in self.ways(k, last):
                    if to not in came:
                        came[to] = k, how
                        todo.append(to)
                continue
            steps = []
            while came[k]:
                k, how = came[k]
                steps.append((k, how))
            return steps[::-1]

    def route_to_door(self, kind, last):
        """Steps to the nearest closed door of a kind, and through it. Rather one
        that leads somewhere new."""
        def shut(k, new, wise):
            return [s for s in SIDES if self.levels.doors_of(k)[s].startswith(kind)
                    and (k, s) not in self.opened and (to := self.beyond(k, s)) in self.rooms
                    and to not in last and (to not in self.visited or not new)
                    and (wise is None or frozenset((k, to)) in wise)]
        for new in True, False:
            wise = None
            if kind == "key" and new and not self.has(MAGIC_KEY):
                wise = self.locks.wise(frozenset(frozenset((k, self.beyond(k, s))) for k, s in self.opened
                                                 if self.levels.doors_of(k)[s].startswith("key")), self.brought)
            for k in self.near(last):
                if sides := shut(k, new, wise):
                    return (self.route(lambda q: q == k, last) or []) * (k != self.here) + [(k, sides[0])]

    def near(self, last):
        seen = [self.here]
        for k in seen:
            seen += [to for _, to in self.ways(k, last) if to not in seen]
        return seen

    def shut_in(self):
        """Is the start out of reach from here?"""
        cut = self.levels.start[self.level] not in self.near(())
        if cut:
            self.notes.append(f"Level {self.level}: from {self.here[1] & 127:02x} there is no way back "
                              "but to save and continue")
        return cut

    def follow(self, k, how):
        if self.here != k:                           # an earlier step went wrong
            raise Stuck(f"in {self.here} instead of {k}")
        if how == "stairs":
            self.descend(k)
            self.visit()
            return
        kind, to = self.levels.doors_of(k)[how], self.beyond(k, how)
        self.settle(k, kind == "shutter")
        if (k, how) not in self.opened and kind == "bombable":
            self.bomb(how)
        keys = self.m[KEYS]
        for _ in range(3):
            self.go(how, 80)
            self.close_text()
            if self.here != k:
                break
            self.settle(k, kind == "shutter")
            if kind == "bombable" and (k, how) not in self.opened:
                self.bomb(how)                       # the first one missed the wall
        name = f"Level {self.level}: {k[1] & 127:02x} {how} through {kind} to {to[1] & 127:02x}"
        self.need(name, self.here == to)
        if kind.startswith("key") and (k, how) not in self.opened:
            self.check(f"{name} costs a key", self.m[KEYS] == keys - (not self.has(MAGIC_KEY)))
        if kind.startswith(("key", "bomb")):
            self.opened |= {(k, how), (to, OPPOSITE[how])}
        self.visit()

    def settle(self, k, shutter):
        """Nobody left, and what holds the doors done."""
        room = self.levels.rooms[k]
        if not shutter and self.lacks(room):
            return
        self.clear(40 if shutter else 5)
        if not shutter:
            return
        if room["trigger"] == BLOCK_DOOR:
            for _ in range(3):
                if push(self, k, push_way(self.levels, k)):
                    break
                self.clear(30)
        if person(room) == HUNGRY and self.has(BAIT):
            self.place(0x58, 0x78)
            self.press("up", hold=6, wait=6)
            self.press("a", wait=120)
            self.close_text()
        if person(room) == LIFE_OR_MONEY and not self.flags() & 0x20:
            self.outside.rupees = 60
            self.place(0x58, 0x78)
            self.press("up", hold=6, wait=6)
            for _ in range(3):
                self.press("a", wait=120)
            for button in "right", "right", "a":             # money
                self.press(button, wait=12)
            self.gb.tick(150, True)
            self.close_text()
            self.need(f"the old man in {k[1] & 127:02x} takes the money", self.outside.rupees == 10)

    def bomb(self, side):
        m, (y, x) = self.m, NEAR[side]
        if not m[BOMB_COUNT]:
            m[BOMB_COUNT] = m[MAX_BOMBS]             # monsters would have dropped some
        self.bombs_used += 1
        m[ITEM_B] = items.BOMBS
        self.place(y + dict(N=-8, S=8).get(side, 0), x)
        self.press(BUTTON[side], hold=2, wait=4)
        m[FACING] = SIDES.index(side)
        self.press("b", wait=16)
        self.press("b", wait=20)
        grid = self.levels.layouts[self.here]
        away = max((p for p in range(0x11, 0x9E) if p & 15 in range(1, 14) and grid[p] == 0xA0),
                   key=lambda p: min(abs((p >> 4) * 16 + 8 - y) + abs((p & 15) * 16 + 8 - x), 0x50))
        self.place((away >> 4) * 16 + 8, (away & 15) * 16 + 8)
        self.gb.tick(130, True)

    def descend(self, k):
        cellar, n, _ = self.stairs[k]
        c, m = self.levels.cellars[cellar], self.m
        for _ in range(3):
            self.settle(k, False)
            if "block" in self.levels.places[k]:
                self.clear(30)
                push(self, k, push_way(self.levels, k))
            x, y = self.levels.places[k]["stairs"][0]
            away = self.clear_spot(*k)               # he may have come up right there
            self.place((away >> 4) * 16 + 8, (away & 15) * 16 + 8)
            self.gb.tick(8, True)
            self.place(y * 16 + 8, x * 16 + 8)
            self.gb.tick(170, True)
            if self.here != k:
                break
        name = f"Level {self.level}: cellar {cellar[1] & 127:02x}"
        self.need(f"{name} from {k[1] & 127:02x}", self.here == (cellar[0] + 2, cellar[1]))
        self.visited[cellar] = True
        if c["cellar"] and not self.flags() & 0x20:
            self.place(*CELLAR_ITEM_AT)
            self.gb.tick(60, True)
            self.close_text()
            self.need(f"{name}: {ITEMS[c['item']].name}", self.flags() & 0x20 and self.has(c["item"]))
        ends = [c["left"]] if c["cellar"] else [c["left"], c["right"]]
        out = len(ends) - 1 - n
        self.place(0x28, LADDERS[out] * 16 + 8)
        self.press("up", hold=70, wait=170)
        self.need(f"{name}: up to {ends[out]:02x}", self.here == (k[0], ends[out] | 0x80))

    def visit(self):
        """What a player would do in a room that he sees for the first time."""
        k, m = self.here, self.m
        if k in self.visited or k not in self.rooms:
            return
        if self.lacks(self.rooms[k]) or k in self.crossed:   # only passing through
            return
        self.visited[k] = True
        room, name = self.levels.rooms[k], f"Level {self.level}: {k[1] & 127:02x}"
        self.gb.tick(30 + 60 * bool(person(room)), True)
        self.close_text()
        self.heal()
        for n in dict.fromkeys(room["monsters"]):
            if n in BOSSES:
                self.beat(n, name)
        if ZELDA in room["monsters"]:
            self.finish()
            return
        self.clear(30)
        if room["item"] == TRIFORCE:
            self.place(0x70, 0x78)
            self.press("up", hold=30, wait=100)
            self.close_text()
            for _ in range(45):
                self.gb.tick(10, True)
                if self.here != k and self.m[0xD000]:   # before a monster pushes him back in
                    self.gb.tick(30, True)
                    break
            self.need(f"{name}: the Triforce leads out",
                      self.state[:2] == (4, self.levels.doors[self.level][0]))
        elif room["item"] == ending.TRIFORCE_OF_POWER:
            self.gb.tick(260, True)
            self.power(k, name)
        elif room["item"] in ITEMS and room["item"] != NOTHING:
            self.need(f"{name}: {' '.join(ITEMS[room['item']].name.split())}", self.take_item(k) or self.take_item(k))

    def lacks(self, room):
        """What the foes of a room take that Link does not have yet."""
        return [i for n in room["monsters"] for i in NEEDED.get(WAY.get(n), ()) if not self.has(i)]

    def beat(self, n, name):
        kind, k = DUNGEON_KINDS[n], self.here
        for need in NEEDED.get(WAY.get(n), ()):
            self.need(f"{name}: {ITEMS[need].name} for {kind.name}", self.has(need))
        ids = {kind.id} | {0x76: {0x77}}.get(kind.id, set())
        self.shots = []
        self.m[SWORD_AWAY] = 0              # a red Bubble may have it: he finds a blue one first
        left = int("block" in self.levels.places[self.here])
        there = self.m[ENEMIES]
        for _ in range(4):
            won = fight(self, n, ids, left)
            if self.here == k:
                break
            self.gb.tick(120, True)         # he stepped on the stairs, or was knocked down them
            self.enter(*k)                  # nobody is left down there, but that is no victory
        self.need(f"{name}: {kind.name} beaten ({there} there)", won and self.here == k)
        self.gb.tick(30, True)
        self.close_text()

    def power(self, k, name):
        y, x = self.item_place(k)
        self.place(min(y + 14, 0x98), x)
        self.press("up", hold=16, wait=60)
        self.close_text()
        self.gb.tick(330, True)
        self.need(f"{name}: the Triforce of Power", self.flags() & 0x20)

    def finish(self):
        """Zelda, the credits, the title screen, and on with the finished file."""
        m = self.m
        m[DEATHS] = 7
        name = [m[a] for a in NAME]
        fire = {DUNGEON_KINDS[0x3F].id}
        for _ in range(60):                          # from below, for beside them is Zelda
            if not (fires := targets(self, fire)):
                break
            y, x = self.at(max(fires, key=lambda a: self.at(a)[0]))
            m[ITEM_A] = items.SWORD
            self.stand(min(y + 18, 0x98), x, 0)
            self.press("a", wait=24)
        self.need(f"the fires are put out ({len(fires)} left)", not fires and not m[TEXT_ACTIVE])
        self.place(0x90, 0x78)
        self.press("up", hold=70, wait=30)
        for _ in range(60):
            self.gb.tick(30, True)
            if m[TEXT_ACTIVE]:
                self.press("a", wait=10)
            if m[0xC2EF] == 0x0A:
                break
        self.need("the credits start", m[0xC2EF] == 0x0A)
        for _ in range(100):
            self.gb.tick(60, True)
            if m[0xCBC1] == 3 and m[0xCBC2] == 3:
                break
        self.need("The End", m[0xCBC1] == 3 and m[0xCBC2] == 3)
        self.press("start", wait=700)
        for wait in 100, 100:
            self.press("start", wait=wait)
        for _ in range(3):
            self.press("a", wait=130)
        self.gb.tick(200, True)
        self.need("the finished file starts the second quest",
                  self.state[:2] == (4, START_ROOM) and m[0xC613] == 1)
        self.check("with its name and deaths", [m[a] for a in NAME] == name and m[DEATHS] == 7)
        self.check("with three hearts and an empty bag",
                   m[HEALTH + 1] == 12 and not m[SWORD_LEVEL] and not m[PIECES] and not self.has(BOW_ITEM))

    def reload(self, level):
        """Save, go back to the title and continue."""
        self.done = {*self.done, level}
        before = self.inventory()
        restart(self)
        self.close_text()
        self.need(f"Level {level}: a saved game goes on at the entrance", self.here == self.levels.start[level])
        self.need(f"Level {level}: and nothing is lost", self.inventory() == before)


def play(args):
    roms, level, talk = args
    g = Hero(*roms, talk)
    g.done = set()
    try:
        if before(level):
            g.begin(level)
        for n in ERRANDS.get(level, ()):
            g.errand(n)
        g.enter_level(level)
        g.explore(level)
        if level < 9:
            treasures, sword, hearts = expected(g.levels, ORDER[ORDER.index(level) + 1])
            g.check(f"after Level {level}: all that the next part starts with",
                    all(g.m[OWNED + t // 8] >> t % 8 & 1 for t in treasures) and g.m[SWORD_LEVEL] == sword
                    and g.m[HEALTH + 1] // 4 == hearts and g.m[PIECES] == pieces([*before(level), level]))
    except Stuck as e:
        g.check(f"Level {level} played to its end: {e}", False)
        g.shot()
        g.save_shots(os.path.join(os.environ.get("SHOTS", "/tmp"), f"stuck_{level}.png"))
    summary = (f"Level {level}: {g.gb.frame_count // 3600} minutes of play, {g.bombs_used} walls bombed, "
               f"{g.m[KEYS]} keys over")
    if (later := next((n for n in SPARE if ORDER.index(n) == ORDER.index(level) + 1), 0)):
        g.check(f"Level {level}: a key left for Level {later}", g.m[KEYS] >= SPARE[later])
    g.close()
    return g.failures, g.seen, g.notes + [summary]


def main():
    args, only = sys.argv[1:], range(1, 10)
    talk = "-v" in args
    args = [a for a in args if a != "-v"]
    if "--level" in args:
        i = args.index("--level")
        only = [int(args[i + 1])]
        del args[i:i + 2]
    levels = Levels(World(NesRom.load(args[0]), QUEST))
    only = [n for n in ORDER if n in only]
    jobs = [(args[:3], n, talk) for n in reversed(only)]
    with multiprocessing.Pool() as pool:
        results = pool.map(play, jobs, 1)[::-1]
    for n in only:
        # a level that holds the key to all locks has no traps
        if MAGIC_KEY not in goods(levels, n) and n < 9 and (traps := Locks(levels, n).traps()):
            print(f"note  Level {n}: keys can run out in {len(traps)} ways, such as "
                  f"{' '.join(min(traps, key=len))}")
        if (shut := Locks(levels, n).one_way()):
            print(f"note  Level {n}: one-way doors with no way round but by a key, a bomb or saving: {' '.join(shut)}")
    for failures, _, notes in results:
        print("\n".join(["note  " + n for n in notes] + ["FAIL  " + f for f in failures]))
    failed = sum(len(r[0]) for r in results)
    print(f"{sum(r[1] for r in results) - failed} checks passed, {failed} failed")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
