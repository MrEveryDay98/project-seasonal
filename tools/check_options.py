"""Check that settings last: python tools/check_options.py ROM

Changes them in memory, has them saved, and turns the game off and on.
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
print(f"{failed} failed")
sys.exit(bool(failed))
