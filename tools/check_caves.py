"""Enter and leave every overworld cave in the running game, and try one cave of
each kind: buy, take, pay, gamble.

    python tools/check_caves.py NES_ROM build/seasonal.gbc doors|wares|keys [shots.png]

`doors` walks into every cave. Those behind secrets are opened by hand, by putting
a door where the secret is. `wares` tries what is inside them; `keys` opens a level with a
key from a shop.
"""
import os
import sys

from emulator import PyBoy

sys.path[:0] = [os.path.dirname(__file__), os.path.join(os.path.dirname(__file__), "..")]
from playtest import COLLISION, Game, HEALTH, LAYOUT, QUEST, SWORD_LEVEL, TEXT_ACTIVE  # noqa: E402
from seasonal import caves, pause  # noqa: E402
from seasonal.items import ITEMS  # noqa: E402
from seasonal.nesrom import NesRom  # noqa: E402
from seasonal.tileset import DOORS, FIRST_CAVE  # noqa: E402
from seasonal.world import World  # noqa: E402

INVINCIBLE = 0xD02B
MENU_PAGE, MENU_CURSOR = 0xCBCF, 0xCBD1
SHIELD_LEVEL = 0xC6A9
RUPEES, TREASURES, FLAGS = 0xC6A5, 0xC692, 0xCA00
SMALL_KEYS = 0xC66E                     # one count for all levels
KEYS_SHOWN, KEYS_ON_MAP = 0x9FCB, 0x9A25     # its two places on the screen


class Caves(Game):
    def warp_in(self, room):
        """Fade to a cave, as if from outside, and hear its owner out."""
        for i, v in enumerate((0x80 | 5, room, 0, 0x97, 3)):
            self.gb.memory[0xCC63 + i] = v
        self.gb.tick(230, True)
        return self.read()

    def read(self):
        """Page through text boxes until none follows; False if there was none."""
        there = False
        for _ in range(15):
            if not self.gb.memory[TEXT_ACTIVE]:
                self.gb.tick(50, True)
                if not self.gb.memory[TEXT_ACTIVE]:
                    break
            there = True
            self.gb.tick(40, True)
            self.press("a", wait=20)
        return there

    @property
    def rupees(self):
        m = self.gb.memory
        return int(f"{m[RUPEES + 1]:02x}{m[RUPEES]:02x}")

    @rupees.setter
    def rupees(self, n):
        self.gb.memory[RUPEES], self.gb.memory[RUPEES + 1] = int(str(n % 100), 16), n // 100
        self.gb.tick(90, True)

    def has(self, treasure):
        return bool(self.gb.memory[TREASURES + treasure // 8] >> treasure % 8 & 1)

    def save_and_reload(self):
        """Save from the menu, switch the machine off, and take the file up again."""
        self.press("start", wait=90)
        while self.gb.memory[MENU_PAGE] != 1:
            self.press("select", wait=60)
        while self.gb.memory[MENU_CURSOR] > 4:
            self.press("up", wait=30)
        self.press("up", wait=30)               # over the top to the Triforce or SAVE
        if self.gb.memory[MENU_CURSOR] != pause.SAVING:
            self.press("right", wait=30)
        self.press("a", wait=60)
        self.press("down", wait=20)
        self.press("a", wait=200)
        self.gb.stop(save=True)
        self.gb = PyBoy(os.path.join(self.dir, "rom.gbc"), window="null", cgb=True,
                        sound_emulated=True)
        self.gb.set_emulation_speed(0)
        self.gb.tick(300, True)
        for button in "start", "start", "start", "a", "a":      # file 1, text speed
            self.press(button, wait=80)
        self.gb.tick(300, True)
        self.read()

    def first_door(self):
        """Go to a locked door of one of the first levels."""
        self.lock = {1: 0xF3, 2: 0xEF}[QUEST]
        for i, v in enumerate((0x84, self.lock, 0, 0x57, 3)):
            self.gb.memory[0xCC63 + i] = v
        self.gb.tick(150, True)
        self.read()

    def push_door(self):
        """Lean on that door; True if it lets Link through."""
        self.peace()
        self.place(0x18, 0x78)
        self.press("up", hold=80, wait=80)
        self.read()
        return self.state[1] == self.lock - 0x10

    def taken(self):
        return bool(self.gb.memory[FLAGS + self.state[1]] & caves.ITEM_FLAG)

    def people(self):
        """Ids of the cave's people and wares."""
        m = self.gb.memory
        ids = {caves.WARE, *caves.PEOPLE.values(), caves.OLD_MAN}
        return [m[a + 1] for a in range(0xD040, 0xE040, 0x100) if m[a] and m[a + 1] in ids]

    def ask(self, x, yes=True):
        """Press A at a ware and answer. The price is what Link's purse lost."""
        before = self.rupees
        self.place(0x86, x)
        self.press("up", hold=10, wait=4)
        self.press("a", wait=110)
        self.press("a", wait=130)           # on to the choices
        self.shot()
        if not yes:
            self.press("right", wait=10)
        self.press("a", wait=60)
        self.read()
        self.gb.tick(60, True)
        return before - self.rupees

    def can_walk(self):
        """Nothing holds Link any more."""
        for button in "left", "right":
            before = self.state
            self.press(button, hold=20, wait=4)
            if self.state == before:
                return False
        return True

    def touch(self, x):
        self.place(0x90, x)
        self.press("up", hold=20, wait=50)
        self.shot()
        self.read()
        self.gb.tick(60, True)

    def peace(self):
        """Take every monster off the screen."""
        for a in range(0xD080, 0xE080, 0x100):
            self.gb.memory[a:a + 0x40] = [0] * 0x40
        self.heal()

    def walk_out(self):
        self.place(0x90, 0x78)
        self.press("down", hold=60, wait=10)
        for _ in range(17):
            self.gb.memory[INVINCIBLE] = 60         # whoever is about must not shove him
            self.peace()
            self.gb.tick(10, True)


def check_way_back(g, mouth, out, name, check):
    """Whoever comes out can get to every side of a hole in the ground: it is never between
    him and where he came from."""
    m = g.gb.memory
    if mouth == out:
        return

    def free(x, y):
        return 0 <= x < 15 and 0 <= y < 11 and m[COLLISION + y * 16 + x] == 0
    seen, todo = set(), [out]
    while todo:
        x, y = at = todo.pop()
        if at not in seen and at != mouth:
            seen.add(at)
            todo += [n for n in ((x, y - 1), (x, y + 1), (x - 1, y), (x + 1, y)) if free(*n)]
    x, y = mouth
    beside = {n for n in ((x, y - 1), (x, y + 1), (x - 1, y), (x + 1, y)) if free(*n)}
    if beside - seen:
        check(f"{name}: the way out leads back to all sides", False)


def doors(g, world, check):
    m = g.gb.memory
    letter = ITEMS[0x15].treasure           # or the witch keeps quiet
    m[TREASURES + letter // 8] |= 1 << letter % 8
    for r, (cave, kind, (x, y), (ex, ey)) in caves.entrances(world).items():
        if cave < FIRST_CAVE:
            continue
        g.warp(r, (ey + (kind == "bombable wall")) << 4, ex << 4)
        g.peace()
        at = y * 16 + x
        shut = m[LAYOUT + at] not in DOORS
        if shut != (kind != "open"):
            check(f"room {r:02x}: {kind} is {'shut' if shut else 'open'}", False)
        if kind == "open":
            g.place((y + 1) * 16 + 8, x * 16 + 8)
            g.press("up", hold=30, wait=190)
        else:
            g.place(0x98, 0x78)                # he may have come out right there
            g.gb.tick(4, True)
            m[LAYOUT + at], m[COLLISION + at] = DOORS[0], 0
            g.place(y * 16 + 8, x * 16 + 8)
            g.gb.tick(190, True)
        inside = g.state[:2] == (5, r)
        spoke = g.read()
        g.walk_out()
        back = g.state == (4, r, ey * 16 + 8, ex * 16 + 8)
        check_way_back(g, (x, y), (ex, ey), f"room {r:02x}", check)
        check(f"room {r:02x}, cave {cave:02x}, {kind}: in {inside}, spoke {spoke}, back {back} "
              f"{g.state[1:]}",
              inside and spoke and back)
    roads = world.roads()
    spots = {r: e[3] for r, e in caves.entrances(world).items()}
    for i, r in enumerate(roads):
        for k, (x, y) in enumerate(caves.ROAD_STAIRS):
            g.warp_in(r)
            g.place(y * 16 + 24, x * 16 + 8)
            g.press("up", hold=30, wait=0)
            for _ in range(16):
                m[INVINCIBLE] = 60             # nor a shot that outlives who fired it
                g.gb.tick(10, True)
            to = roads[(i + k + 1) % 4]
            ex, ey = spots[to]
            check(f"road {k + 1} from {r:02x} comes out in {to:02x} (got {g.state[1]:02x})",
                  g.state == (4, to, ey * 16 + 8, ex * 16 + 8))


def wares(g, world, check):
    m = g.gb.memory
    where = {}
    for r, e in caves.entrances(world).items():
        where.setdefault(e[0], []).append(r)
    left, middle, right = 0x58, 0x78, 0x98
    shield, bombs, arrows, letter, potion = (ITEMS[i].treasure for i in (0x1C, 0, 8, 0x15, 0x1F))

    g.warp_in(where[0x1D][0])
    check("poor: no sale", g.ask(left - 4) == 0 and m[SHIELD_LEVEL] == 1)
    g.rupees = 400
    check("no thanks: no sale", g.ask(middle, yes=False) == 0 and not g.has(bombs))
    check("a shield for 130", g.ask(left - 4) == 130 and m[SHIELD_LEVEL] == 2
          and shield not in m[0xC680:0xC692])
    check("only one shield", g.ask(left - 4) == 0)
    check("bombs for 20, twice", g.ask(middle) + g.ask(middle) == 40 and g.has(bombs))
    check("arrows for 80, once", g.ask(right) + g.ask(right) == 80 and g.has(arrows))
    digits = [m[0x99A0 + i] for i in range(20)]
    g.press("start", wait=90)
    g.press("start", wait=90)
    g.shot()
    check("prices survive the menu", digits == [m[0x99A0 + i] for i in range(20)]
          and any(0x30 <= d < 0x3A for d in digits))
    keys = 0
    for cave in (0x1E, 0x1F, 0x20):
        for slot, (item, price) in enumerate(world.cave_wares(cave)):
            if item is None or item == 0x1C:
                continue
            g.warp_in(where[cave][0])
            g.rupees = 300
            m[HEALTH] = 4
            want = 0 if item == 0x04 and cave == 0x20 else price     # bait: one is enough
            x = (left, middle, right)[slot] + (4 if price > 99 else 0)
            paid = g.ask(x)
            check(f"cave {cave:02x} sells item {item:02x} for {want} (got {paid})", paid == want)
            if item == caves.KEY:
                keys += 1
                check(f"that makes {keys} keys", m[SMALL_KEYS] == keys)
            if item == caves.HEART:
                check("it fills one heart", m[HEALTH] == 8)

    g.warp_in(where[0x1A][0])
    check("without the letter the witch has nothing to sell", len(g.people()) == 1)
    g.warp_in(where[0x18][0])
    g.touch(middle)
    check("the letter", g.has(letter) and g.taken() and not g.people())
    g.warp_in(where[0x1A][0])
    g.rupees = 200
    check("a potion for 40", g.ask(left) == 40 and g.has(potion))

    for cave, amount in (0x21, 30), (0x22, 100), (0x23, 10):
        g.warp_in(where[cave][0])
        g.rupees = 0
        g.touch(middle)
        g.gb.tick(120, True)
        check(f"a gift of {amount}", g.rupees == amount and g.taken())
    g.warp_in(where[0x17][0])
    check("the door costs 20 (100 to 200 less 20)", g.taken() and g.rupees == 0)
    g.rupees = 100
    g.warp_in(where[0x17][1])
    check("another door: 20 rupees", g.rupees == 80 and g.taken())
    g.warp_in(where[0x17][1])
    check("he only asks once", g.rupees == 80 and not g.people())

    g.warp_in(where[0x11][0])
    most = m[HEALTH + 1]
    g.touch(right)
    check("take a heart container, lose the potion", m[HEALTH + 1] == most + 4 and not g.people())
    for cave, need, level in (0x12, 5, 2), (0x13, 12, 3):
        m[HEALTH + 1] = need * 4 - 4
        g.warp_in(where[cave][0])
        g.touch(middle)
        check(f"a sword is refused below {need} hearts", m[SWORD_LEVEL] < level and not g.taken())
        m[HEALTH + 1] = need * 4
        g.warp_in(where[cave][0])
        g.touch(middle)
        check(f"and given at {need}", m[SWORD_LEVEL] == level and g.taken())

    for cave in (0x1B, 0x1C):
        for slot, (_, price) in enumerate(world.cave_wares(cave)):
            g.warp_in(where[cave][0])
            g.rupees = 100
            check(f"advice for {price}", g.ask((left, middle, right)[slot]) == price
                  and len(g.people()) == 1)
            check("and Link can go on", g.can_walk())
    seen = set()
    for n in range(8):
        g.warp_in(where[0x16][n % len(where[0x16])])
        g.rupees = 100
        g.gb.tick(n * 7 + 1, True)
        seen.add(-g.ask((left, middle, right)[n % 3]))
        if len(g.people()) != 1:
            check("one pick a visit", False)
        if not g.can_walk():
            check("Link can go on after the game", False)
    check(f"money game results {sorted(seen)}", len(seen) > 1 and seen <= {-10, -40, 20, 50})


def keys(g, world, check):
    """A key from a shop, kept in a saved game, opens a level's door."""
    shop = next(r for r, e in caves.entrances(world).items() if e[0] == 0x20)
    g.first_door()
    check("without a key the door stays shut", not g.push_door())
    g.warp_in(shop)
    g.rupees = 200
    paid = g.ask(0x58), g.ask(0x58)
    check(f"two keys for 80 each {paid}", paid == (80, 80) and g.gb.memory[SMALL_KEYS] == 2)
    g.shot()
    g.save_and_reload()
    check("both are in the saved game", g.gb.memory[SMALL_KEYS] == 2 and g.rupees == 40)
    g.first_door()
    check("one opens the door", g.push_door() and g.gb.memory[SMALL_KEYS] == 1)
    g.shot()
    g.save_and_reload()
    check("and is gone from the next saved game", g.gb.memory[SMALL_KEYS] == 1)
    g.first_door()
    check("where the door is still open", g.push_door() and g.gb.memory[SMALL_KEYS] == 1)
    for has, shown in (8, (0x1B, 0x19)), (9, (0x11, 0x10)), (26, (0x12, 0x17)):     # x9, 10, 27
        g.warp_in(shop)
        g.gb.memory[SMALL_KEYS], g.rupees = has, 200
        g.ask(0x58)
        g.first_door()
        there = tuple(g.gb.memory[0, KEYS_SHOWN + i] for i in range(2))
        g.press("select", wait=90)
        chart = tuple(g.gb.memory[0, KEYS_ON_MAP + i] - 0x80 for i in range(2))
        g.press("select", wait=60)
        check(f"{has + 1} keys are shown as such", g.gb.memory[SMALL_KEYS] == has + 1 and there == shown
              and chart in (shown, (0x1A, shown[1])))


def main():
    world = World(NesRom.load(sys.argv[1]), QUEST)
    g = Caves(sys.argv[2])
    failures = 0

    def check(what, ok):
        nonlocal failures
        failures += not ok
        print(("ok    " if ok else "FAIL  ") + what, flush=True)

    g.new_game()
    {"doors": doors, "wares": wares, "keys": keys}[sys.argv[3]](g, world, check)
    if len(sys.argv) > 4:
        g.save_shots(sys.argv[4])
    g.close()
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
