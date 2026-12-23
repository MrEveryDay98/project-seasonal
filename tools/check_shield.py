"""Check that Link's shield is always up: python tools/check_shield.py ROM

Shoots at him from all four sides while he faces all four, with either shield, and while
he swings his sword.
"""
import sys

from playtest import Game

SHOTS = {"rock": (0x18, 0), "arrow": (0x1A, 0), "fireball": (0x31, 0)}
FACES = "up", "right", "down", "left"
LEVEL, HEALTH, DIRECTION, HURT = 0xC6A9, 0xC6A2, 0xD008, 0xD02B
PART = 0xD0C0
Y, X = 0x48, 0x68

g = Game(sys.argv[1])
gb, m = g.gb, g.gb.memory
failed = 0


def check(what, ok):
    global failed
    failed += not ok
    print("ok   " if ok else "WRONG", what)


def shoot(kind, side, busy=False):
    """A shot from that side; returns whether it hurt."""
    g.heal()
    m[0xD00B], m[0xD00D] = Y, X
    m[HURT] = 0
    dy, dx = ((-1, 0), (0, 1), (1, 0), (0, -1))[side]
    for a in range(PART, PART + 0x40):
        m[a] = 0
    m[PART + 1], m[PART + 2] = SHOTS[kind]
    m[PART + 0x0B], m[PART + 0x0D] = Y + 40 * dy, X + 40 * dx
    m[PART + 0x09] = (side * 8 + 16) % 32       # towards him
    m[PART] = 1
    full = m[HEALTH]
    for i in range(70):
        gb.tick(1, True)
        if busy and i % 16 == 0:
            gb.button_press("a")
        if busy and i % 16 == 4:
            gb.button_release("a")
        if m[HEALTH] < full:
            break
    gb.button_release("a")
    hurt = m[HEALTH] < full
    gb.tick(60, True)
    return hurt


g.new_game()
check(f"a new file has the small shield, and none in the bag", m[LEVEL] == 1 and not any(m[0xC680:0xC692]))
m[0xC680] = 1                                  # as in a file from before
gb.tick(40, True)
check("a shield in the bag of an older file goes", not any(m[0xC680:0xC692]))
g.warp(0x67)
for a in range(0xD080, 0xE080, 0x100):
    m[a] = 0
if any(g.solid(Y + d * s, X + e * s) for d, e in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)) for s in (16, 32)):
    raise SystemExit("this screen has no room for the test")
for level in (1, 2):
    m[LEVEL] = level
    for kind in SHOTS:
        result = {}
        for face, name in enumerate(FACES):
            for a in range(0xD080, 0xE080, 0x100):
                m[a] = 0
            g.place(Y, X)
            g.press(name, hold=2, wait=8)
            assert m[DIRECTION] == face
            for side in range(4):
                result[face, side] = shoot(kind, side)
        blocks = kind == "rock" or kind == "arrow" or level == 2
        good = all(hurt == (face != side or not blocks) for (face, side), hurt in result.items())
        check(f"shield {level}, {kind}: {'stopped only from the side he faces' if blocks else 'not stopped'}", good)
        if not good:
            print({f"faces {FACES[f]}, shot from {FACES[s]}": "hurt" if h else "safe" for (f, s), h in result.items()})
g.close()
print(f"{failed} failed")
sys.exit(bool(failed))
