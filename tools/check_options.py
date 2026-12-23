"""Check the settings: python tools/check_options.py ROM

They have to survive turning the game off and on, the screen for them has to change them,
and the sword has to follow. (What they do to pictures and sound is tested elsewhere.)
"""
import sys

from playtest import Game
sys.path.insert(0, __file__.rsplit("/", 2)[0])
from seasonal import options  # noqa: E402

failed = 0


def check(what, ok):
    global failed
    failed += not ok
    print("ok   " if ok else "WRONG", what)


def values(gb):
    return [gb.memory[a] for a in options.AT.values()]


g = Game(sys.argv[1])
gb = g.gb
gb.tick(120, True)
start = values(gb)
check(f"a new cartridge: {dict(zip(options.AT, start))}", all(v < 4 for v in start))
g.new_game()
check("a new game leaves them alone", values(gb) == start)
# what is stored, as `save` would have it
other = [1, 1, 1, 1]


def store(what, spoil=0):
    m = gb.memory
    m[0x0000] = 0x0A
    total = 0
    for i, v in enumerate(what):
        m[options.STORED + 2 + i] = v
        total += v
    m[options.STORED], m[options.STORED + 1] = options.MARK
    m[options.STORED + 2 + len(what)] = ~total & 0xFF ^ spoil
    m[0x0000] = 0


def reboot():
    """All four buttons, as a player would do it."""
    for b in ("a", "b", "start", "select"):
        gb.button_press(b)
    gb.tick(20, True)
    for b in ("a", "b", "start", "select"):
        gb.button_release(b)
    gb.tick(60, True)


store(other)
reboot()
check(f"they are back after a restart: {values(gb)}", values(gb) == other)
g.new_game()                               # the buttons do it only in the game
store([1, 0, 1, 0], spoil=4)
reboot()
check("spoilt ones are not used", values(gb) == start)
g.new_game()
store([9, 1, 200, 1])
reboot()
check(f"nor values that do not exist: {values(gb)}", values(gb) == [0, 1, 0, 1])
g.close()

# --- the screen ---------------------------------------------------------------
STEP, MODE, ROW = 0xCBB4, 0xCBB3, 0xCBBC
g = Game(sys.argv[1])
gb = g.gb
m = gb.memory
gb.tick(300, True)
for _ in range(3):
    g.press("start", wait=60)
first = values(gb)
g.press("a", wait=60)
g.press("down", wait=20)
g.press("a", wait=60)
check("an empty file leads to the settings", m[MODE] == 7 and m[STEP] == 1)
for row, name in enumerate(options.SETTINGS):
    seen, start = [], values(gb)[row]
    for _ in range(9):
        seen.append(values(gb)[row])
        g.press("right", wait=30)
        if values(gb)[row] == start:
            break
    check(f"{name}: goes round {seen}", len(seen) == len(set(seen)) and len(seen) > (name in ("look", "sword")))
    g.press("left", wait=30)
    check(f"{name}: and the other way", values(gb)[row] == seen[-1])
    g.press("down", wait=20)
chosen = values(gb)
g.press("b", wait=60)
check("B leads back to the empty file", m[MODE] == 5)
g.press("a", wait=60)
g.press("a", wait=30)
g.press("start", wait=30)
g.press("a", wait=90)
check("a new file starts from there", m[MODE] == 1)
for _ in range(3):
    g.press("down", wait=20)
g.press("a", wait=60)
check("the list of files leads to the settings, too", m[MODE] == 7)
g.press("start", wait=60)
check("and back", m[MODE] == 1)
places = []
for _ in range(5):
    places.append(m[ROW])
    g.press("down", wait=20)
check(f"every place on that screen can be reached: {places}", sorted(places) == [0, 1, 2, 3, 4])
g.press("start", wait=60)
g.press("start", wait=400)
check("the game starts with what was chosen", values(gb) == chosen)

# --- the sword ----------------------------------------------------------------
SWORD, ITEM, ANGLE_OF, BEAM = 5, 0xD600, 0xD630, 0x27
for style in (0, 1):
    m[options.SWORD] = style
    m[0xC680] = m[0xC681] = SWORD
    m[0xC692] |= 1 << SWORD
    m[0xC6AC] = 1
    for direction in ("right", "left", "up", "down"):
        g.place(0x48, 0x58)
        g.press(direction, hold=3, wait=10)
        gb.button_press("a")
        out, beam, seen = 0, False, set()
        for _ in range(60):                    # the button stays down
            gb.tick(1, True)
            if m[ITEM]:
                out += 1
                seen.add(m[ANGLE_OF])
            beam |= any(m[0xD700 + 0x100 * i] and m[0xD701 + 0x100 * i] == BEAM for i in range(5))
        gb.button_release("a")
        gb.tick(40, True)
        if style:
            check(f"{direction}: out for {out} frames, straight, with a beam", out < 20 and len(seen) == 2 and beam)
        else:
            check(f"{direction}: a swing, then held ready", out > 50 and len(seen) > 2 and not beam)
g.close()
print(f"{failed} failed")
sys.exit(bool(failed))
