"""What each monster and each shot takes from Link, against the numbers in the NES ROM.

    python tools/check_damage.py nes.nes build/seasonal.gbc

Goes to a room of every kind, lets the monster itself touch him and counts what he loses,
and waits for its shots and does the same with those. Then lets the two that take hold of him
do it with his last quarter of a heart. Exits non-zero if a check fails.
"""
import multiprocessing
import os
import sys

sys.path[:0] = [os.path.dirname(__file__), os.path.join(os.path.dirname(__file__), "..")]
from check_foes import Arena, alone  # noqa: E402
from playtest import HEALTH, LAYOUT, QUEST  # noqa: E402
from seasonal import damage, enemies  # noqa: E402
from seasonal.dungeons import LAVA, SPITTING, WATER, Levels  # noqa: E402
from seasonal.foes import DUNGEON_KINDS, STATUE, WALLMASTER, ZELDA  # noqa: E402
from seasonal.nesrom import NesRom  # noqa: E402
from seasonal.world import World  # noqa: E402

REST, INVINCIBLE = 0xD029, 0xD02B
STATE = 0xD004                                      # what Link does; 1: as he likes
OTHERS = {0x75: {0x32}, 0x34: {0x43}}               # what a Vire and a Zol leave
HARMLESS = {0x15, 0x43}                             # Bubbles, and Gels, which cling to him
SHOOTERS = {0x05: 0x21, 0x06: 0x21, 0x0B: 0x1D, 0x0C: 0x1D, 0x23: 0x1F, 0x24: 0x1F, 0x33: 0x31, 0x34: 0x31,
            0x3C: 0x31, 0x3D: 0x40, 0x3E: 0x31, 0x42: 0x31, 0x43: 0x31, 0x44: 0x31, 0x45: 0x31, STATUE: 0x31,
            0x01: 0x1B, 0x02: 0x1B, 0x03: 0x1A, 0x04: 0x1A, 0x07: 0x18, 0x08: 0x18, 0x09: 0x18, 0x0A: 0x18,
            damage.ZORA: 0x19}
if QUEST == 2:
    SHOOTERS[0x2A] = 0x1C                           # its Stalfos throw
OUTSIDE = {**enemies.KINDS, damage.ZORA: (enemies.ZORA, 0), damage.ARMOS: (enemies.STATUE, 0),
           damage.BOULDER: (None, 0)}


class Field(Arena):
    def life(self):
        """In eighths of a heart."""
        rest = self.m[REST]
        return 2 * self.m[HEALTH] + (rest if rest < 0x80 else rest - 0x100)

    def ready(self):
        m = self.m
        m[HEALTH + 1] = 64
        m[HEALTH], m[REST], m[INVINCIBLE], m[0xD02D] = 64, 0, 0, 0

    def parts(self):
        return [a for a in range(0xD0C0, 0xE0C0, 0x100) if self.m[a] and self.m[a + 0x24] & 0x80 and self.m[a + 0x28]]

    def dry(self, y, x):
        """Not where he would fall in: that costs him something as well."""
        return not any(self.m[LAYOUT + (y + b & 0xF0 | x + a >> 4)] in WATER + LAVA for b in (-6, 0, 8) for a in (-6, 6))

    def touch(self, what, spare, frames=1500):
        """Put Link on one of `what()` until it takes something from him. The others are
        kept from it: `spare()`. Returns what he lost."""
        m = self.m
        for _ in range(frames):
            for a in spare():
                m[a + 0x24] &= 0x7F
                m[a + 0x28] = 0
            self.ready()
            found = what()
            if found:
                a = found[0]
                y, x = m[a + 0x0B], m[a + 0x0D]
                if 0x08 < y < 0xA8 and 0x08 < x < 0xE8 and self.dry(y, x):
                    self.stand(y, x, ((m[a + 9] + 4) >> 3 & 3) if a & 0xFF == 0xC0 else 0)
            self.gb.tick(1, True)
            if self.life() < 128:
                return 128 - self.life()
        return 0

    def bodies(self, ids):
        return [a for a in range(0xD080, 0xE080, 0x100) if self.m[a] and self.m[a + 1] in ids and self.m[a + 0x24] & 0x80]


def places(world, levels):
    """[(NES number, room)], a room for each kind: (group, room), or a number outside."""
    where = {}
    for key in sorted(levels.rooms, key=lambda k: levels.level_of[k]):
        for n in levels.rooms[key]["monsters"]:
            if n in DUNGEON_KINDS and n != ZELDA:
                where.setdefault(n, key)
        if levels.rooms[key]["layout"] in SPITTING:
            where.setdefault(STATUE, key)
    for room in range(0x80):
        for n in world.overworld_room(room)["monsters"]:
            if n in OUTSIDE:
                where.setdefault(n, room)
    return list(where.items())


def run(args):
    nes, rom, jobs = args
    world = World(NesRom.load(nes), QUEST)
    g, harm = Field(rom, Levels(world)), damage.table(world.rom)
    m, lines = g.m, []

    def check(name, got, want):
        g.check(f"{name}: {got / 8:g} hearts, {want / 8:g} on the NES", got == want)
        lines.append(f"{name}: {got / 8:g}")

    def go(key):
        g.heal()
        g.enter(*key) if isinstance(key, tuple) else g.warp(key)
        g.close_text()

    def only(kind):
        """Not the other colour, which may be in the same room."""
        for a in range(0xD080, 0xE080, 0x100):
            if m[a + 1] == kind[0] and m[a + 2] != kind[1] and (kind[0], m[a + 2]) in damage.monsters():
                m[a:a + 0x40] = [0] * 0x40
        for a in range(0xD0C0, 0xE0C0, 0x100):       # nor what it has fired already
            if m[a + 1] != 0x1D:                     # a sword is held all the time
                m[a:a + 0x40] = [0] * 0x40

    for n, key in jobs:
        kind = OUTSIDE.get(n) if isinstance(key, int) else (STATUE, 0) if n == STATUE else DUNGEON_KINDS[n][1:3]
        ids = {kind[0]} | OTHERS.get(kind[0], set())
        name = f"{n:02X} in {key if isinstance(key, int) else key[1]:02x}"
        if n not in (STATUE, damage.BOULDER) and kind[0] not in HARMLESS:
            go(key)
            alone(g, ids)
            only(kind)
            if kind[0] == WALLMASTER:                # comes when Link is by the wall
                g.stand(0x20, 0x68, 0)
            lost = g.touch(lambda: g.bodies({kind[0]}), g.parts)
            check(f"{name} itself", lost, harm[n])
        shot = 0x48 if n == damage.BOULDER else SHOOTERS.get(n)
        if shot:
            go(key)
            alone(g, ids)
            only(kind)
            if n == damage.BOULDER:
                g.stand(0x58, 0x58, 0)
            born = {}
            for _ in range(1500):                   # what appears at all
                g.ready()
                m[INVINCIBLE] = 100
                g.gb.tick(4, True)
                born.update({m[a + 1]: 1 for a in g.parts()})
                if shot in born:
                    break
            g.check(f"{name}: no other shots {[hex(p) for p in born if p != shot]}", set(born) == {shot})
            all_ = lambda: [a for a in range(0xD080, 0xE080, 0x100) if m[a]]                    # noqa: E731
            lost = g.touch(lambda: [a for a in g.parts() if m[a + 1] == shot], all_)
            want = next(k for p, e, s, k in damage.SHOTS
                        if p == shot and e in (damage.ANY, kind[0]) and s in (damage.ANY, kind[1]))
            check(f"{name}, its shot {shot:02X}", lost, harm[want])
    g.close()
    return g.failures, lines


def grabbed(args):
    """His last quarter of a heart, in the grip of something: that has to end the game."""
    nes, rom, n = args
    levels = Levels(World(NesRom.load(nes), QUEST))
    g = Field(rom, levels)
    m, kind = g.m, DUNGEON_KINDS[n]
    g.enter(*next(k for k in sorted(levels.rooms) if n in levels.rooms[k]["monsters"]))
    alone(g, {kind.id})
    g.stand(0x20, 0x68, 0)
    g.gb.tick(200, True)
    for _ in range(600):
        m[HEALTH], m[REST], m[INVINCIBLE] = 1, 0, 0
        if found := g.bodies({kind.id}):
            g.stand(*g.at(found[0]), 0)
        g.gb.tick(1, True)
        if m[HEALTH] == 0 or m[HEALTH] > 0x80:
            break
    g.check(f"{n:02X}: takes his last hearts", m[HEALTH] == 0)
    g.gb.tick(900, True)                            # he falls, and there is the menu
    g.press("a", wait=300)                          # CONTINUE
    g.check(f"{n:02X}: he can go on after that (life {m[HEALTH]}, state {m[STATE]})", m[HEALTH] and m[STATE] == 1)
    g.close()
    return g.failures, []


def main():
    nes, rom = sys.argv[1:3]
    world = World(NesRom.load(nes), QUEST)
    jobs = places(world, Levels(world))
    with multiprocessing.Pool() as pool:
        results = pool.map(run, [(nes, rom, jobs[i:i + 3]) for i in range(0, len(jobs), 3)], 1)
        results += pool.map(grabbed, [(nes, rom, n) for n in (damage.LIKE_LIKE, damage.WALLMASTER)], 1)
    failures = [f for r in results for f in r[0]]
    if "-v" in sys.argv:
        print("\n".join(line for r in results for line in r[1]))
    print("\n".join("FAIL  " + f for f in failures))
    print(f"{len(failures)} failed")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
