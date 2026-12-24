"""Use every item, open every secret and cross every barrier in the running game.

    python tools/check_secrets.py NES_ROM SEASONS_ROM build/seasonal.gbc [shots.png]

Everything is done with the buttons and the items that Link would use. The parts run
side by side; together they take about a minute.
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path[:0] = [os.path.dirname(__file__), os.path.join(os.path.dirname(__file__), "..")]
from check_caves import INVINCIBLE, SMALL_KEYS, TREASURES, Caves  # noqa: E402
from playtest import COLLISION, HEALTH, ITEM_B, LAYOUT, QUEST  # noqa: E402
from seasonal import caves, items, secrets  # noqa: E402
from seasonal.enemies import STATUE  # noqa: E402
from seasonal.gbrom import GbRom  # noqa: E402
from seasonal.items import ITEMS, OURS  # noqa: E402
from seasonal.nesrom import NesRom  # noqa: E402
from seasonal.tileset import DROP, FIRST_CAVE, WATER_IDS, Tileset  # noqa: E402
from seasonal.world import World  # noqa: E402

FLAGS, REFRESH, BOMB_COUNT = 0xC900, 0xCBEA, 0xC6AA
CANDLE_LEVEL, SWORD_LEVEL, ESSENCES, HURT, KNOCKED = 0xC6AE, 0xC6AC, 0xC6BB, 0xD025, 0xD02D
STEPS = {"up": (16, 0), "down": (-16, 0), "left": (0, 16), "right": (0, -16)}   # where from
STATUES = (0x1C, 0x34, 0x3D, 0x4E, 0x24)
LADDER = 0x0D
FIELD = 0x77                       # a wide open screen


def middle(square):
    return (square >> 4) * 16 + 8, (square & 15) * 16 + 8


class Player(Caves):
    def __init__(self, roms):
        nes, seasons, built = roms
        super().__init__(built)
        self.world = World(NesRom.load(nes), QUEST)
        self.ts = Tileset(self.world, GbRom.load(seasons))
        self.entrances = caves.entrances(self.world)
        self.results, self.quiet = [], True
        self.new_game()

    def check(self, what, ok):
        self.results.append((what, bool(ok)))

    def go(self, room, *where):
        for to, *at in ((FIELD,), (room, *where)):
            self.quiet = True
            self.peace()
            self.warp(to, *at)
        self.quiet = room not in STATUES
        self.peace()

    def peace(self):
        """Nobody gets in the way, except where statues have to wake."""
        m = self.gb.memory
        while m[0xFF70] & 7 > 1:               # busy: other memory is where objects are
            self.gb.tick(1, True)
        for a in range(0xD080, 0xE080, 0x100):
            if self.quiet or m[a + 1] != STATUE:
                m[a:a + 0x40] = [0] * 0x40
        self.heal()
        if self.quiet:
            m[INVINCIBLE] = 60

    def run(self, frames, peace=True):
        for _ in range(frames // 8):
            self.gb.tick(8, True)
            if peace:
                self.peace()

    def hold(self, button, frames, peace=True):
        self.gb.button_press(button)
        self.run(frames, peace)
        self.gb.button_release(button)
        self.gb.tick(4, True)

    def give(self, *numbers):
        """Put NES items in the bag."""
        m = self.gb.memory
        for n in numbers:
            i = ITEMS[n]
            m[TREASURES + i.treasure // 8] |= 1 << i.treasure % 8
            if i.treasure == items.CANDLE:
                m[CANDLE_LEVEL] = i.param
            if i.treasure == items.BOMBS:
                m[BOMB_COUNT] = m[BOMB_COUNT + 1] = 0x16
        m[REFRESH] = 0xFF

    def use(self, n):
        self.peace()
        self.gb.memory[ITEM_B] = ITEMS[n].treasure
        self.gb.memory[REFRESH] = 0xFF
        self.gb.tick(3, True)
        self.press("b", wait=4)

    def tile(self, square):
        return self.gb.memory[LAYOUT + square]

    def beside(self, square, but=()):
        """Stand beside a square; returns the button that faces it."""
        self.peace()
        self.gb.memory[KNOCKED] = 0            # hit by someone on the way in
        y, x = middle(square)
        for button, (dy, dx) in STEPS.items():
            b, a = y + dy, x + dx
            if button not in but and 16 < b < 0xA0 and 8 < a < 0xE8 and not self.solid(b, a):
                for _ in range(5):             # someone may still push Link
                    self.place(b, a)
                    self.peace()
                    if self.state[2:] == (b, a):
                        break
                return button
        for button, (dy, dx) in STEPS.items():     # over a river, as in the second quest
            b, a = y + 2 * dy, x + 2 * dx
            if button not in but and 16 < b < 0xA0 and 8 < a < 0xE8 and not self.solid(b, a) \
                    and self.has(ITEMS[LADDER].treasure) and self.tile(square + (dy + dx // 16)) in WATER_IDS:
                self.place(b, a)
                self.hold(button, 28)
                return button
        raise ValueError(f"no way to square {square:02x}")

    def items_flying(self, kind):
        m = self.gb.memory
        return [a for a in range(0xD600, 0xDC00, 0x100) if m[a] and m[a + 1] == kind]


def act(g, kind, square):
    """Do to a square what opens it."""
    if kind == secrets.BOMB:
        g.press(g.beside(square), hold=2, wait=4)
        g.use(0x00)
        g.gb.tick(16, True)
        g.press("b", wait=4)               # put it down
        g.run(180)
    elif kind == secrets.FIRE:
        g.press(g.beside(square), hold=6, wait=4)
        g.use(0x07)
        g.run(120)
    elif kind in (secrets.ROCK, secrets.GRAVE):
        g.press(g.beside(square, ("left", "right")), hold=96, wait=20)
        g.run(48)
    elif kind == secrets.WOKEN:
        g.hold(g.beside(square), 40)
        g.run(120)
    elif kind == secrets.TUNE:
        g.use(0x05)
        g.run(420)


KIND_NAMES = {v: k for k, v in secrets.KINDS.items()}


def opening(roms, part, parts):
    """Every secret of the quest."""
    g = Player(roms)
    g.give(0x00, 0x05, 0x07, LADDER, 0x14)
    every = [s for s in secrets.secrets(g.world, g.ts) if s[1] != secrets.LYING]
    if part == 0:
        g.check(f"{len(every)} secrets", len(every) == {1: 48, 2: 57}[QUEST])
    for room, kind, square, spot, tile, *_ in every[part::parts]:
        what = f"room {room:02x}: {KIND_NAMES[kind]}"
        y, x = (0x88, 0x38) if kind == secrets.TUNE else (0x58, 0x78)
        g.go(room, y, x)
        shut = g.tile(spot) != tile and not g.gb.memory[FLAGS + room] & secrets.OPENED
        act(g, kind, square)
        g.read()
        opened = bool(g.gb.memory[FLAGS + room] & secrets.OPENED)
        g.shot()
        g.go(room, y, x)
        stays = g.tile(spot) == tile
        wet = any(t in WATER_IDS for t in g.layout()) if kind == secrets.TUNE else False
        cave = g.entrances[room][0]
        g.quiet = True
        g.hold(g.beside(spot), 24)
        g.gb.tick(120, True)
        inside = (g.state[:2] == (caves.GROUP, room) if cave >= FIRST_CAVE
                  else g.state[1] >= 0x80)             # a level
        g.read()
        ok = shut and opened and stays and inside and not wet
        g.check(what + ("" if ok else f" (shut {shut}, opened {opened}, stays {stays}, "
                        f"inside {inside}, state {g.state})"), ok)
    return g


def idle(roms):
    """What must not open: squares of the other quest, and secrets without the item."""
    g = Player(roms)
    g.give(0x00, 0x07)
    for room in range(0x80):
        if g.world.entrance(room) is None:
            for x, y, kind in g.world.overworld_room(room)["special"]:
                if kind in ("bombable wall", "burnable tree"):
                    square = y << 4 | x - DROP - 1
                    g.go(room)
                    before = g.tile(square)
                    try:
                        act(g, secrets.KINDS[kind], square)
                    except ValueError:
                        continue                    # out of reach
                    g.check(f"room {room:02x}: {kind} of the other quest stays shut",
                            g.tile(square) == before)
    g.go(0x23)
    act(g, secrets.ROCK, next(s[2] for s in secrets.secrets(g.world, g.ts) if s[0] == 0x23))
    g.check("without the bracelet the rock stays", not g.gb.memory[FLAGS + 0x23] & secrets.OPENED)
    return g


def lying(roms):
    """The bracelet under a statue, and the heart that only the ladder reaches."""
    g = Player(roms)
    m = g.gb.memory
    room, _, square, *_ = next(s for s in secrets.secrets(g.world, g.ts) if s[0] == 0x24)
    g.go(room)
    act(g, secrets.WOKEN, square)
    g.shot()
    g.press(g.beside(square), hold=24, wait=30)
    g.read()
    g.check("the bracelet lies under a statue", g.has(items.BRACELET))
    g.go(room)
    g.press("up", wait=60)
    g.check("and only once", 0x60 not in [m[a + 1] for a in range(0xD240, 0xE040, 0x100) if m[a]])

    g.go(secrets.COAST, 0x58, 0x68)
    g.hold("right", 64)
    g.check("the sea stops Link", g.state[3] < 0x80)
    g.give(0x0D)
    before = m[HEALTH + 1]
    g.go(secrets.COAST, 0x58, 0x68)
    g.hold("right", 48)
    g.shot()
    g.hold("right", 40)
    g.gb.tick(60, True)
    g.read()
    g.check("the ladder leads to a heart container", m[HEALTH + 1] == before + 4)
    g.hold("left", 120)
    g.check("and back", g.state[3] < 0x78 and WATER_IDS[0] == g.tile(0x58)
            and m[COLLISION + 0x58] == 0x0F)
    g.go(0x3F, 0x78, 0x68)
    g.hold("right", 80)
    g.check("it stays folded where the NES has no use for it", g.state[3] < 0x80)
    return g


def sailing(roms):
    g = Player(roms)
    for room, to, x in (0x3F, 0x2F, 0x58), (0x55, 0x45, 0x78):
        g.gb.memory[TREASURES + items.RAFT // 8] &= ~(1 << items.RAFT % 8) & 0xFF
        g.go(room, 0x58, x)
        g.hold("up", 80)
        g.check(f"room {room:02x}: no raft, no crossing", g.state[1] == room and g.state[2] >= 0x40)
        g.give(0x0C)
        g.go(room, 0x58, x)
        g.hold("up", 72)
        g.shot()
        g.run(120)
        g.check(f"room {room:02x}: the raft sails to {to:02x}", g.state[1] == to)
        g.hold("down", 40)
        g.run(160)
        g.check("and back to the dock", g.state[1] == room and g.state[2] >= 0x44
                and not g.gb.memory[secrets.VARS["wRide"]])
        g.hold("down", 32)
        g.check("where he gets off", g.state[2] > 0x50)
    return g


def mazes(roms):
    g = Player(roms)
    spots = {0x61: {"up": (4, 0x98), "down": (0xAC, 0x98), "left": (0x58, 3), "right": (0x58, 0xEC)},
             0x1B: {"up": (4, 0x68), "down": (0xAC, 0x68), "left": (0x58, 3), "right": (0x58, 0xEC)}}
    for start, way, end in ((0x61, "up left down left", 0x60), (0x61, "up up left down left", 0x61),
                            (0x61, "left up left down left", 0x60), (0x61, "right", 0x62),
                            (0x1B, "up up up up", 0x0B), (0x1B, "up down right", 0x1B),
                            (0x1B, "left", 0x1A)):
        g.go(start)
        for button in way.split():
            if g.state[1] == start:
                g.place(*spots[start][button])
                g.peace()
                g.press(button, hold=24, wait=110)
                g.peace()
        g.check(f"maze {start:02x}: {way} ends in {end:02x} (got {g.state[1]:02x})",
                g.state[1] == end)
    return g


def wind(roms):
    g = Player(roms)
    m = g.gb.memory
    g.give(0x05)
    where = {n: secrets.landing(g.world, g.ts, n)[0] for n in range(1, 9)}
    if QUEST == 1:
        g.check("the wind goes where the levels are", all(g.entrances[r][0] == n for n, r in where.items()))
    ponds = [s[0] for s in secrets.secrets(g.world, g.ts) if s[1] == secrets.TUNE]
    g.go(FIELD)
    g.use(0x05)
    g.run(400)
    g.check("no level finished: only a tune", g.state[1] == FIELD)
    m[ESSENCES] = 0xFF
    trips = [("right", 2 + n) for n in range(7)] + [("right", 1), ("left", 8)]
    for button, level in trips:
        g.press(button, hold=2, wait=4)
        if level == 2:
            g.go(FIELD)
            g.press(button, hold=2, wait=4)
        if g.state[1] in ponds and not m[FLAGS + g.state[1]] & secrets.OPENED:     # first it empties
            g.use(0x05)
            g.run(420)
        g.use(0x05)
        g.run(216)
        g.shot()
        g.run(320)
        y, x = g.state[2:]
        g.check(f"the wind drops Link at level {level}: room {g.state[1]:02x}",
                g.state[1] == where[level] and not g.solid(y, x) and not m[secrets.VARS["wRide"]])
        before = g.state
        g.hold("down", 8)
        g.hold("up", 4)
        if level != 7:
            g.check("on his feet", g.state != before or g.solid(y + 10, x))
    return g


def fill(g):
    """Pick up every item as a treasure on the ground. Only a key says nothing."""
    m = g.gb.memory
    key = 0x19
    for n, i in ITEMS.items():
        g.go(FIELD, 0x68, 0x78)
        a = next(a for a in range(0xD240, 0xE040, 0x100) if not m[a])
        for at, v in (0, 1), (1, 0x60), (2, i.treasure), (3, OURS + n), (0x0B, 0x50), (0x0D, 0x78):
            m[a + at] = v
        g.gb.tick(10, True)
        g.place(0x54, 0x78)
        g.gb.tick(40, True)
        said = g.read()
        g.gb.tick(30, True)
        g.check(f"picking up item {n:02x}, {i.name}", bool(said) == (n != key) and g.has(i.treasure))


def using(roms):
    g = Player(roms)
    m = g.gb.memory
    ember, beam = items.EMBERS, 0x27

    def ready():
        g.go(FIELD, 0x68, 0x58)
        g.press("right", hold=2, wait=4)
    g.give(0x06)
    ready()
    g.use(0x06)
    g.run(16)
    first = g.items_flying(ember)
    g.shot()
    g.run(120)
    g.use(0x06)
    g.run(16)
    g.check("the blue candle lights once", first and not g.items_flying(ember))
    ready()
    g.use(0x06)
    g.run(16)
    g.check("and again on another visit", g.items_flying(ember))
    g.give(0x07)
    ready()
    lit = 0
    for _ in range(3):
        g.use(0x07)
        g.run(16)
        lit += bool(g.items_flying(ember))
        g.run(120)
    g.check("the red candle lights again and again", lit == 3)

    g.rupees = 3
    g.give(0x0A)
    ready()
    g.use(0x0A)
    g.run(8)
    g.check("no arrows, no shot", not g.items_flying(items.ARROW) and g.rupees == 3)
    g.give(0x08)
    harm = []
    for n in range(4):
        if n == 1:
            g.give(0x09)
        ready()
        g.use(0x0A)
        g.run(8)
        harm += [m[a + 0x28] for a in g.items_flying(items.ARROW)]
        g.shot()
        g.run(80)
    g.check(f"three rupees, three arrows, silver ones stronger {harm}",
            len(harm) == 3 and harm[0] == 0xFC and harm[1] == 0xF8 and g.rupees == 0)

    g.give(0x10)
    for book in 0, 1:
        if book:
            g.give(0x11)
        ready()
        g.place(0x68, 0x98)
        g.use(0x10)
        g.run(16)                              # it is still on its way to the trees
        shot = g.items_flying(beam)
        fire = 0
        for _ in range(17):
            g.run(8)
            fire = fire or len(g.items_flying(ember))
        g.check(f"the rod's beam {'burns' if book else 'only hits'}", shot and bool(fire) == bool(book))

    def hurt():
        g.go(FIELD)
        g.gb.tick(80, True)
        m[HEALTH] = m[HEALTH + 1]
        m[INVINCIBLE], m[HURT] = 0, 0xF8
        g.gb.tick(2, True)
        lost = m[HEALTH + 1] - m[HEALTH]
        g.gb.tick(60, True)
        return lost
    plain = hurt()
    g.give(0x12)
    blue = hurt()
    tunic = m[0xD01C] & 7
    g.give(0x13)
    red = hurt()
    g.check(f"rings: {plain} quarters of a heart, {blue}, {red}", (plain, blue, red) == (8, 4, 2)
            or (plain, blue, red) == (4, 2, 1))
    g.check("and the tunic follows", (tunic, m[0xD01C] & 7) == (1, 2))

    g.give(0x1F, 0x20)
    left = []
    for _ in range(2):
        g.go(FIELD)
        g.gb.tick(80, True)
        m[HEALTH] = 1
        m[INVINCIBLE], m[HURT] = 0, 0xE0
        g.gb.tick(20, True)
        g.gb.tick(300, True)
        left.append((g.has(items.POTION), g.has(items.SECOND_DOSE), m[HEALTH] == m[HEALTH + 1]))
    g.check(f"a red potion saves Link twice {left}", left == [(True, False, True), (False, False, True)])
    return g


def bait(roms):
    """Who comes for it, and for how long it lies there."""
    g = Player(roms)
    m = g.gb.memory
    g.give(0x04)
    lying = lambda: g.items_flying(items.BAIT_OBJECT)
    comes = {"Octorok": (0x09, 0), "blue Octorok": (0x09, 2), "Moblin": (0x0C, 0),
             "Goriya": (0x0A, 0), "Vire": (0x75, 0), "Keese": (0x32, 0)}
    stays = {"Lynel": (0x0D, 0), "Rope": (0x10, 0), "Darknut": (0x48, 0), "Tektite": (0x30, 0)}
    after_it = ("Octorok", "blue Octorok", "Moblin", "Goriya")       # they have a state for it
    for name, (kind, sub) in (comes | stays).items():
        g.go(FIELD, 0x68, 0x78)
        g.press("up", hold=2, wait=4)
        start = g.gb.frame_count
        g.use(0x04)
        g.place(0x48, 0x18)                     # Link steps aside; only the bait is there
        if not lying():
            g.check("the bait lies there", False)
            continue
        by, bx = m[lying()[0] + 0x0B], m[lying()[0] + 0x0D]
        them = [a for a in range(0xD080, 0xE080, 0x100) if not m[a]][:3]
        for a, (y, x) in zip(them, ((0x88, 0x30), (0x28, 0x38), (0x78, 0xB8))):
            for at, v in (0, 1), (1, kind), (2, sub), (0x0B, y), (0x0D, x):
                m[a + at] = v
        near = seen = follows = 0
        while lying() and (frames := g.gb.frame_count - start) < 1000:
            m[INVINCIBLE] = 100
            g.gb.tick(1, True)
            if frames == 300 and name == "Moblin":
                g.shot()
            if frames > 250 and frames % 8 == 0:
                for a in them:
                    if m[a] and m[a + 1] == kind:
                        seen += 1
                        near += abs(m[a + 0x0B] - by) + abs(m[a + 0x0D] - bx) < 48
                        follows += m[a + 4] == 4
        if name == "Octorok":
            g.check(f"it lies there as long as on the NES ({frames} frames)", 760 < frames < 785)
        share = near / max(seen, 1)
        if name in comes:
            g.check(f"{name} comes: {share:.0%} of the time close by", share > 0.35)
            if name in after_it:
                g.check(f"{name} is after it", follows)
        else:
            # chance alone can keep it near: what counts is what it is up to
            g.check(f"{name} does not follow it ({share:.0%} close by)", seen and not follows)
    g.go(FIELD, 0x68, 0x78)
    g.use(0x04)
    g.run(40)
    first = lying()
    g.use(0x04)
    g.run(40)
    g.check("one at a time, and it is not used up", len(first) == 1 and lying() == first
            and g.has(items.BAIT))
    g.go(FIELD, 0x68, 0x78)
    g.check("it stays behind when Link leaves", not lying())
    return g


def saving(roms):
    """What a saved game keeps."""
    g = Player(roms)
    places = {"what Link owns": (TREASURES, 0x10), "buttons and bag": (ITEM_B, 0x12),
              "rupees, hearts, bombs and levels of things": (0xC6A2, 0x20),
              "keys": (SMALL_KEYS, 1), "the Triforce": (ESSENCES, 1),
              "the overworld's secrets": (FLAGS, 0x80), "the caves": (0xCA00, 0x80)}
    secret = {r: (k, s) for r, k, s, *_ in secrets.secrets(g.world, g.ts)
              if k in (secrets.BOMB, secrets.FIRE)}
    chosen = [next((r, *v) for r, v in secret.items() if v[0] == k)
              for k in (secrets.BOMB, secrets.FIRE)]

    def kept(what):
        m = g.gb.memory
        before = {n: bytes(m[a:a + size]) for n, (a, size) in places.items()}
        g.save_and_reload()
        m = g.gb.memory
        for n, (a, size) in places.items():
            now = bytes(m[a:a + size])
            wrong = [f"{a + i:04x}: {x:02x} {y:02x}"
                     for i, (x, y) in enumerate(zip(before[n], now)) if x != y]
            g.check(f"{what}, saved: {n} {wrong or ''}", not wrong)

    kept("a new game")
    fill(g)
    g.check("the best sword, candle, shield and boomerang are kept",
            [g.gb.memory[a] for a in (SWORD_LEVEL, CANDLE_LEVEL, 0xC6A9, 0xC6B1)] == [3, 2, 2, 2])
    opened = {}
    m = g.gb.memory
    g.go(FIELD)
    bag = [t for t in m[ITEM_B:ITEM_B + 0x12] if t]
    before = m[ITEM_B]
    blank = []
    for t in bag:
        m[ITEM_B], m[REFRESH] = t, 0xFF
        g.gb.tick(10, True)
        if len(g.gb.screen.image.convert("RGB").crop((9, 0, 24, 16)).getcolors()) < 3:
            blank.append(t)
    m[ITEM_B], m[REFRESH] = before, 0xFF
    g.check(f"each of the {len(bag)} things for a button shows in the status bar {blank or ''}",
            len(bag) == 9 and 1 not in bag and not blank)     # the shield is never one
    m[ESSENCES] = 0b10100101
    for room, kind, square in chosen:
        g.go(room)
        act(g, kind, square)
        g.check(f"secret {room:02x} opens", g.gb.memory[FLAGS + room] & 0x40)
        opened[room] = g.tile(square)
    g.go(FIELD)
    kept("everything")
    g.press("start", wait=90)
    for _ in range(2):
        g.shot()
        g.press("select", wait=60)
    g.press("start", wait=90)
    for room, kind, square in chosen:
        g.go(room)
        g.check(f"secret {room:02x} is still open", g.tile(square) == opened[room])

    def struck():
        m = g.gb.memory
        g.go(FIELD)
        g.gb.tick(80, True)
        m[HEALTH] = 1
        m[INVINCIBLE], m[HURT] = 0, 0xE0
        g.gb.tick(320, True)
        return g.has(items.POTION), g.has(items.SECOND_DOSE)
    g.check("the red potion's first dose", struck() == (True, False))
    kept("one dose")
    g.check("the second, after another start", struck() == (False, False))
    return g


def locks(roms):
    """The magical key, at the first door of Level 1."""
    g = Player(roms)
    m = g.gb.memory

    g.first_door()
    g.check("without a key the door stays shut", not g.push_door())
    m[SMALL_KEYS] = 1
    g.give(0x0B)
    g.check("the magical key opens it", g.push_door())
    g.check("and uses up no small key", m[SMALL_KEYS] == 1)
    return g


def drops(roms):
    """What monsters leave behind: hearts, Rupees, bombs and fairies, but never a seed."""
    g = Player(roms)
    m = g.gb.memory
    g.give(0x00, 0x06, 0x0A)
    m[TREASURES + items.EMBERS // 8] |= 1 << items.EMBERS % 8      # comes with the candle
    m[HEALTH + 1] = 14 * 4
    kinds, before, fallen = set(), set(), 0
    for i in range(128):
        g.warp(0x40 + i % 64)
        for _ in range(12):
            m[INVINCIBLE] = 127
            for a in range(0xD080, 0xE080, 0x100):
                if m[a] and m[a + 0x24] & 0x80 and m[a + 0x29]:
                    m[a + 0x29] = 0
                    fallen += 1
            g.gb.tick(6, False)
            now = {(a, m[a + 2]) for a in range(0xD0C0, 0xE0C0, 0x100) if m[a] and m[a + 1] == 1}
            kinds |= {kind for _, kind in now - before}
            before = now
    g.check(f"{fallen} monsters leave no seeds, only {sorted(kinds)}",
            fallen > 400 and len(kinds) > 2 and not kinds & set(range(5, 10)))
    return g


PARTS = 8
JOBS = [(saving,), (wind,), (bait,)] + [(opening, i, PARTS) for i in range(PARTS)] + [
    (idle,), (lying,), (sailing,), (mazes,), (using,), (locks,), (drops,)]


def work(job):
    """Runs in a process of its own."""
    function, *args = job
    g = function(sys.argv[1:4], *args)
    shots = [s.tobytes() for s in g.shots]
    g.close()
    return g.results, shots


def main():
    from PIL import Image
    failures, shots = 0, []
    with ProcessPoolExecutor() as pool:
        for results, pictures in pool.map(work, JOBS):
            for what, ok in results:
                failures += not ok
                print(("ok    " if ok else "FAIL  ") + what, flush=True)
            shots += pictures
    if len(sys.argv) > 4:
        columns = 10
        sheet = Image.new("RGB", (160 * columns, 144 * -(-len(shots) // columns)))
        for i, s in enumerate(shots):
            sheet.paste(Image.frombytes("RGB", (160, 144), s), (i % columns * 160, i // columns * 144))
        sheet.save(sys.argv[4])
    print(f"{failures} failed")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
