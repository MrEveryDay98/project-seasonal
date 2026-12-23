"""What the monsters of the second quest do besides, in the built ROM.

    python tools/check_second.py nes.nes build/seasonal.gbc [pictures.png]

Bubbles of all three colours, everything that gives the sword back, Ropes that stand four
times as much, Stalfos that throw. The rest of both quests is for the other tools, with
QUEST=2 in the environment. Exits non-zero if a check fails.
"""
import os
import sys

os.environ["QUEST"] = "2"
sys.path[:0] = [os.path.dirname(__file__), os.path.join(os.path.dirname(__file__), "..")]
from check_foes import ITEM_A, OWNED, Arena, alone  # noqa: E402
from playtest import HEALTH, SWORD_LEVEL  # noqa: E402
from seasonal.dungeons import Levels  # noqa: E402
from seasonal.items import POTION, SECOND_DOSE, SWORD  # noqa: E402
from seasonal.nesrom import NesRom  # noqa: E402
from seasonal.second import BLUE, BUBBLE, FOR_GOOD, RED, ROPE, SWORD_LOST  # noqa: E402
from seasonal.world import World  # noqa: E402

STALFOS, BONE, SWORD_ITEM = 0x31, 0x1C, 0x05


def main():
    nes, rom = sys.argv[1:3]
    levels = Levels(World(NesRom.load(nes), 2))
    g = Arena(rom, levels)
    m = g.m
    m[HEALTH + 1] = m[HEALTH] = 56
    g.own(SWORD)
    m[ITEM_A], m[SWORD_LEVEL] = SWORD, 1

    def room(*wanted):
        key = next(k for k, r in levels.rooms.items() if {*wanted} <= {*r["monsters"]} and not r["dark"])
        g.enter(*key)
        g.close_text()
        return key

    def find(kind, subid=None):
        return next((a for a in g.foes({kind}) if subid is None or m[a + 2] == subid), None)

    def swings():
        """Does the sword come out?"""
        g.gb.button_press("a")
        out = False
        for _ in range(12):
            g.gb.tick(1, True)
            out |= any(m[a] and m[a + 1] == SWORD_ITEM for a in range(0xD600, 0xE000, 0x100))
        g.gb.button_release("a")
        g.gb.tick(30, True)
        return out

    def colours(a):
        """The palettes that a monster has for a while."""
        out = set()
        for _ in range(24):
            g.gb.tick(1, True)
            if m[0xFF70] & 7 <= 1:                 # else other memory is where objects are
                out.add(m[a + 0x1C] & 7)
        return out

    def touch(subid):
        a = find(BUBBLE, subid)
        if not g.check(f"a Bubble of kind {subid} is there", a):
            return
        for _ in range(90):
            m[0xD02B] = 0                          # not still blinking from the last time
            g.place(*g.at(a))
            g.gb.tick(1, True)
            if subid == BLUE and not m[SWORD_LOST] or subid != BLUE and m[SWORD_LOST]:
                break
        return colours(a)

    room(0x2C, 0x2D)
    g.shot()
    g.check("the sword works", swings())
    g.check("a red Bubble is red", touch(RED) == {RED})
    g.shot()
    g.check("and takes the sword away", m[SWORD_LOST] == FOR_GOOD and not swings())
    for a in range(0xD080, 0xE080, 0x100):
        m[a + 0x24] = 0                            # nothing touches Link meanwhile
    g.gb.tick(600, True)
    g.check("for good", m[SWORD_LOST] == FOR_GOOD and not swings())
    room(0x2B)
    g.check("in the next room, too", m[SWORD_LOST] == FOR_GOOD and not swings())
    touch(0)
    g.check("a flashing one does not shorten it", m[SWORD_LOST] == FOR_GOOD)
    room(0x2C, 0x2D)
    g.check("a blue Bubble is blue", touch(BLUE) == {BLUE})
    g.check("and gives it back", not m[SWORD_LOST] and swings())
    room(0x2B)
    g.check("the flashing one has all colours", touch(0) == {0, 1, 2, 3})
    g.check("it takes the sword away", m[SWORD_LOST] > 100 and not swings())
    g.clear(60)
    g.close_text()                                 # what the monsters guarded may lie under Link
    g.gb.tick(200, True)
    g.check("for three seconds", not m[SWORD_LOST] and swings())

    for potion in ((POTION,), (POTION, SECOND_DOSE)):
        room(0x2C, 0x2D)
        g.clear(5)
        for a in range(0xD0C0, 0xE0C0, 0x100):    # and what they shot before
            m[a:a + 0x40] = [0] * 0x40
        for p in potion:
            g.own(p)
        m[SWORD_LOST], m[HEALTH] = FOR_GOOD, 0
        g.gb.tick(60, True)
        g.check(f"potion {len(potion)}: fills the hearts", m[HEALTH] == m[HEALTH + 1])
        g.check(f"potion {len(potion)}: and gives the sword back", not m[SWORD_LOST])
        for p in (POTION, SECOND_DOSE):
            m[OWNED + p // 8] &= ~(1 << p % 8)

    for health in (20, 56):                        # the pond, hurt and well
        m[SWORD_LOST], m[HEALTH] = FOR_GOOD, health
        g.warp(0x39, 0x70, 0x78)               # she sees him at once
        g.place(0x70, 0x78)
        for _ in range(12):
            g.gb.tick(60, True)
            g.close_text()
        g.shot()
        g.check(f"the fairy, with {health}: all hearts", m[HEALTH] == m[HEALTH + 1])
        g.check(f"the fairy, with {health}: the sword is back", not m[SWORD_LOST])

    room(0x28)
    alone(g, {ROPE})
    a = find(ROPE)
    g.check("a Rope stands four times as much", m[a + 0x29] == 8)
    g.check("and flashes", colours(a) == {0, 1, 2, 3})
    g.shot()

    room(0x2A)
    alone(g, {STALFOS})
    thrown = False
    for i in range(1200):
        m[HEALTH] = m[HEALTH + 1]
        g.gb.tick(1, True)
        if not thrown and any(m[a + 0xC0] and m[a + 0xC1] == BONE for a in range(0xD000, 0xE000, 0x100)):
            thrown = True
            g.shot()
    g.check("Stalfos throw", thrown)
    if len(sys.argv) > 3:
        g.save_shots(sys.argv[3])
    g.close()
    print("\n".join("FAIL  " + f for f in g.failures))
    print(f"{g.seen - len(g.failures)} checks passed, {len(g.failures)} failed")
    sys.exit(bool(g.failures))


if __name__ == "__main__":
    main()
