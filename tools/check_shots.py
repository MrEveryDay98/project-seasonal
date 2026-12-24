"""Check what stops shots in the built ROM.

    python tools/check_shots.py nes.nes build/seasonal.gbc

In a level beams, arrows and boomerangs fly over blocks, statues and torches and hurt who is
behind them, and stop at the walls. So do the shots of monsters, but for a rock. A thrown bomb does not fly over a block, and on the
overworld a tree still stops a shot. Exits non-zero if a check fails.
"""
import os
import sys

sys.path[:0] = [os.path.dirname(__file__), os.path.join(os.path.dirname(__file__), "..")]
from check_foes import Arena  # noqa: E402
from check_dungeons import INVINCIBLE  # noqa: E402
from playtest import COLLISION, HEALTH, ITEM_B, LAYOUT, QUEST, SWORD_LEVEL  # noqa: E402
from seasonal.dungeons import BLOCK, FLOOR, PUSH_BLOCK, STATUE, TORCH, Levels  # noqa: E402
from seasonal.foes import DUNGEON_KINDS  # noqa: E402
from seasonal.items import ARROW, ARROWS, BEAM_OBJECT, BOOMERANG_OBJECT, BOW, ROD  # noqa: E402
from seasonal.nesrom import NesRom  # noqa: E402
from seasonal.world import World  # noqa: E402

SWORD, BOOMERANG, BOMBS, BOMB_OBJECT = 0x05, 0x06, 0x03, 0x03
BUTTONS = ("up", "right", "down", "left")
STEPS = ((-1, 0), (0, 1), (1, 0), (0, -1))
MIDDLE = 7, 5                          # square of the thing in the way
STALFOS = 0x2A
WALLS = (0x10, 0xD0), (0x10, 0xA0)     # a shot has to end by here, x and y
SHOTS = {"sword": (SWORD, BEAM_OBJECT), "rod": (ROD, BEAM_OBJECT), "arrow": (BOW, ARROW),
         "boomerang": (BOOMERANG, BOOMERANG_OBJECT)}
# Of monsters: the part's number, and whether things stop it
THEIRS = {"a bone": (0x1C, False), "magic": (0x1F, False), "a Goriya's boomerang": (0x21, False),
          "a fireball": (0x31, False), "a rock": (0x18, True)}
PART, NOBODY = 0xD0C0, 0xD780          # a place for one, and one for who has thrown it

failed = 0


def check(what, ok):
    global failed
    failed += not ok
    print(("ok    " if ok else "FAIL  ") + what)


def put(g, square, tile, solid):
    x, y = square
    g.m[LAYOUT + y * 16 + x], g.m[COLLISION + y * 16 + x] = tile, solid


def bare(g):
    for y in range(2, 9):
        for x in range(2, 13):
            put(g, (x, y), FLOOR, 0)


def fly(g, name, side, frames=130):
    """Fire from two squares off the middle. The squares the shot was over, and where it ended."""
    m, (item, kind), (dy, dx) = g.m, SHOTS[name], STEPS[side]
    m[HEALTH] = m[HEALTH + 1]          # a sword needs that for a beam
    m[ITEM_B] = item
    m[0xC6A5] = 0x50                   # a Rupee for each arrow
    g.stand((MIDDLE[1] - 2 * dy) * 16 + 8, (MIDDLE[0] - 2 * dx) * 16 + 8, side)
    g.press(BUTTONS[side], hold=1, wait=2)
    g.gb.button_press("b")
    over, last = set(), None
    for i in range(frames):
        if i == 3:
            g.gb.button_release("b")
        g.gb.tick(1, False)
        for a in range(0xD600, 0xE000, 0x100):
            if m[a] and m[a + 1] == kind:
                last = m[a + 0x0D], m[a + 0x0B]
                over.add((last[0] >> 4, last[1] >> 4))
    return over, last


def theirs(g, name, side):
    """As fly(), but a monster's shot, with Link where it flies to. Also whether it hurt him."""
    m, (dy, dx) = g.m, STEPS[side]
    x, y = ((MIDDLE[i] + 2 * d) * 16 + 8 for i, d in enumerate((dx, dy)))
    g.gb.tick(40, False)               # he may still be reeling from the last one
    m[HEALTH], m[INVINCIBLE] = m[HEALTH + 1], 0
    g.stand(y, x, side)                # with his back to it, so the shield is no help
    g.gb.tick(2, False)
    m[PART:PART + 0x40] = [0] * 0x40
    m[NOBODY + 0x0B], m[NOBODY + 0x0D] = MIDDLE[1] * 16 + 8, MIDDLE[0] * 16 + 8
    m[PART + 1] = THEIRS[name][0]
    m[PART + 0x0B], m[PART + 0x0D] = (MIDDLE[1] - 2 * dy) * 16 + 8, (MIDDLE[0] - 2 * dx) * 16 + 8
    m[PART + 0x09], m[PART + 0x16], m[PART + 0x17] = side * 8, NOBODY & 0xFF, NOBODY >> 8
    m[PART] = 1
    over = set()
    for _ in range(80):
        g.gb.tick(1, False)
        if not m[PART] or m[HEALTH] < m[HEALTH + 1]:
            break
        over.add((m[PART + 0x0D] >> 4, m[PART + 0x0B] >> 4))
    hurt = m[HEALTH] < m[HEALTH + 1]
    m[PART:PART + 0x40] = [0] * 0x40
    return over, hurt


def behind(g, levels):
    """A Stalfos with a block between Link and it."""
    m = g.m
    room = next(k for k, r in levels.rooms.items() if STALFOS in r["monsters"] and not r["dark"])
    for name in ("sword", "rod", "arrow"):
        g.enter(*room)
        g.close_text()
        bare(g)
        put(g, MIDDLE, BLOCK, 0x0F)
        foe = g.foes((DUNGEON_KINDS[STALFOS].id,))[0]
        for a in range(0xD080, 0xE080, 0x100):
            if a != foe:
                m[a] = 0
        m[foe + 0x29] = before = 20
        there = True
        for _ in range(3):
            m[HEALTH], m[ITEM_B], m[0xC6A5] = m[HEALTH + 1], SHOTS[name][0], 0x50
            g.stand(MIDDLE[1] * 16 + 8, (MIDDLE[0] - 2) * 16 + 8, 1)
            g.gb.button_press("b")
            for i in range(60):
                if i == 3:
                    g.gb.button_release("b")
                there &= m[foe + 1] == DUNGEON_KINDS[STALFOS].id
                if m[foe]:
                    m[foe + 0x0B], m[foe + 0x0D] = MIDDLE[1] * 16 + 8, (MIDDLE[0] + 2) * 16 + 8
                g.gb.tick(1, False)
        check(f"{name}: a Stalfos behind a block is hurt", there and m[foe + 0x29] < before)


def main():
    nes, rom = sys.argv[1:3]
    levels = Levels(World(NesRom.load(nes), QUEST))
    g = Arena(rom, levels)
    m = g.m
    m[HEALTH + 1] = 14 * 4
    for treasure in (SWORD, ROD, BOW, BOOMERANG, BOMBS, ARROWS):
        g.own(treasure)
    m[SWORD_LEVEL] = 2                 # the first one only has a beam when Link stabs
    def sweep():
        """The first room of Level 1, with nothing on its floor."""
        g.enter(*levels.start[1])
        g.close_text()
        g.clear(30)
        bare(g)

    sweep()
    for what, tile in (("a block", BLOCK), ("a loose block", PUSH_BLOCK), ("a statue", STATUE), ("a torch", TORCH)):
        put(g, MIDDLE, tile, 0x0F)
        for name in SHOTS:
            for side, (dy, dx) in enumerate(STEPS):
                over, last = fly(g, name, side)
                check(f"{name} {BUTTONS[side]} over {what}",
                      {MIDDLE, (MIDDLE[0] + dx, MIDDLE[1] + dy)} <= over)
                if name != "boomerang":
                    check("and on to the wall, but not through it", last and all(
                        lo <= v <= hi for v, (lo, hi) in zip(last, WALLS)))
        for name, (_, stopped) in THEIRS.items():
            for side, (dy, dx) in enumerate(STEPS):
                over, hurt = theirs(g, name, side)
                beyond = (MIDDLE[0] + dx, MIDDLE[1] + dy) in over
                check(f"{name} {BUTTONS[side]} {'stops at' if stopped else 'over'} {what}"
                      f"{'' if stopped else ' and hurts Link'}", (beyond, hurt) == (not stopped,) * 2)
    behind(g, levels)

    sweep()
    put(g, MIDDLE, BLOCK, 0x0F)
    m[ITEM_B], m[0xC6AA], m[0xC6AB] = BOMBS, 8, 8
    g.stand(MIDDLE[1] * 16 + 8, (MIDDLE[0] - 2) * 16 + 8, 1)
    g.press("right", hold=1, wait=2)
    g.press("b", hold=2, wait=20)
    g.gb.button_press("right")
    g.press("b", hold=2, wait=0)
    g.gb.button_release("right")
    over = set()
    for _ in range(80):
        g.gb.tick(1, False)
        over |= {m[a + 0x0D] >> 4 for a in range(0xD600, 0xE000, 0x100) if m[a] and m[a + 1] == BOMB_OBJECT}
    check(f"a bomb does not land on a block {sorted(over)}", over and max(over) < MIDDLE[0])

    g.warp(0x77)                       # not in a level, even if the square has a block's number
    g.clear(30)
    for x in range(4, 11):
        put(g, (x, MIDDLE[1]), g.m[LAYOUT + 0x47], 0)
    put(g, MIDDLE, BLOCK, 0x0F)
    for name in SHOTS:
        over, _ = fly(g, name, 1)
        check(f"{name}: solid things stop it on the overworld", over and max(x for x, _ in over) <= MIDDLE[0])
    g.close()
    print(f"{failed} failed")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
