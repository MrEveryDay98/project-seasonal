"""Check that Link's shield is always up: python tools/check_shield.py ROM

Shoots at him from all four sides while he faces all four, with either shield, and into his
face while he swings or thrusts his sword, which nothing may stop.
"""
import io
import sys

sys.path.insert(0, __file__.rsplit("/", 2)[0])
from playtest import Game  # noqa: E402
from seasonal import options  # noqa: E402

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

# --- not with his hands full ------------------------------------------------------
UP_NOW = 0xCC89
m[0xC692] |= 1 << 5 | 1 << 6                   # sword and boomerang
m[0xC680], m[0xC681], m[0xC6AC], m[0xC6B1] = 6, 5, 1, 1
gb.tick(30, True)
for what, button in (("swings the sword", "a"), ("throws the boomerang", "b")):
    g.place(Y, X)
    g.press("up", hold=2, wait=8)
    before = m[UP_NOW]
    gb.button_press(button)
    seen = []
    for i in range(120):
        gb.tick(1, True)
        seen.append(m[UP_NOW])
        if i == 3:
            gb.button_release(button)
    down = [i for i, v in enumerate(seen) if not v]
    check(f"the shield is down for a moment when he {what}: {len(down)} frames",
          before and 4 < len(down) < 30 and seen[-1])
    check("and up again right after", down == list(range(down[0], down[-1] + 1)))

# --- and nothing is stopped while he swings, by the shield or by the blade ----------------
SWORD_STYLE = options.AT["sword"]
m[0xC680] = m[0xC6B1] = 0                      # the sword on A only


def reach(kind, away, swing=None):
    """A shot at his face from `away`: the frame in which it hurts, if it does. He swings in
    frame `swing`."""
    g.heal()
    m[0xD0C0:0xD100] = [0] * 64
    m[0xD00B], m[0xD00D], m[HURT] = Y, X, 0
    dy, dx = ((-1, 0), (0, 1), (1, 0), (0, -1))[m[DIRECTION]]
    m[PART + 1], m[PART + 2] = SHOTS[kind]
    m[PART + 0x0B], m[PART + 0x0D] = Y + away * dy, X + away * dx
    m[PART + 0x09] = (m[DIRECTION] * 8 + 16) % 32
    m[PART] = 1
    full, hurt = m[HEALTH], None
    for i in range(60):
        if i == swing:
            gb.button_press("a")
        gb.tick(1, True)
        if swing is not None and i == swing + 3:
            gb.button_release("a")
        if m[HEALTH] < full:
            hurt = i
            break
    gb.button_release("a")
    gb.tick(60, True)
    return hurt


for style, called in enumerate(("swings", "stabs")):
    m[SWORD_STYLE] = style
    for level in (1, 2):
        for kind in SHOTS:
            missed, away = [], 44 if kind == "arrow" else 32    # it is fast
            for name in FACES:
                g.place(Y, X)
                g.press(name, hold=2, wait=8)
                m[LEVEL] = 0                    # without a shield, to see how long it takes
                when = reach(kind, away)
                m[LEVEL] = level
                for age in (4, 8, 12):          # how old the swing is when the shot arrives
                    if when is None or reach(kind, away, when - age) is None:
                        missed.append((name, age))
            check(f"shield {level}: he {called}, and the {kind} hits him {missed or ''}", not missed)
m[SWORD_STYLE] = 0

# --- a Like Like eats the magical shield only ----------------------------------------
LIKE_LIKE, WALKS, EATS = 0x24, 10, 11
m[0xC680] = m[0xC681] = 0                     # empty hands: he must not beat it
start = io.BytesIO()
gb.save_state(start)
for level in (2, 1):
    for side, (dy, dx) in enumerate(((-1, 0), (0, 1), (1, 0), (0, -1))):
        start.seek(0)
        gb.load_state(start)
        m[LEVEL] = level
        g.heal()
        g.place(Y, X)
        m[0xD080:0xD0C0] = [0] * 64
        m[0xD081], m[0xD08B], m[0xD08D], m[0xD080] = LIKE_LIKE, Y + 24 * dy, X + 24 * dx, 1
        grabbed = told = False
        for i in range(260):
            if m[0xD084] == WALKS:             # it goes where it likes; here, to him
                m[0xD089], m[0xD086] = (side * 8 + 16) % 32, 20
            gb.tick(1, True)
            grabbed |= m[0xD084] == EATS
            told |= bool(m[0xCBA0] & 0x7F)
            if told and i % 20 == 0:
                g.press("a", hold=2, wait=1)
        check(f"a Like Like from {FACES[side]} grabs him: shield {level} is {m[LEVEL]}, "
              f"{'gone' if told else 'nothing eaten'}", grabbed and told == (level == 2)
              and m[LEVEL] == 1 and m[0xC692] & 2)
g.close()
print(f"{failed} failed")
sys.exit(bool(failed))
