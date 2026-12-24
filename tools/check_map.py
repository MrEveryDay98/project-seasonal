"""Open the map screen in several rooms and check what it shows.

    python tools/check_map.py build/seasonal.gbc [screenshot.png]

Needs an emulator, see emulator.py, and `pip install pillow`. Takes about ten seconds; exits non-zero if a
check fails.
"""
import sys

from playtest import GROUP, ROOM, Game

WARP, FLAGS, VISITED = 0xCC63, 0xC900, 0x10
MENU_CURSOR = 0xCBB6
OAM, ARROW, CURSOR = 0xFE00, 0x0E, 0x88
X0, Y0, HIDDEN = 2, 6, 0x04


def warp(g, group, room):
    g.gb.memory[WARP:WARP + 5] = [0x80 | group, room, 0, 0x57, 3]
    g.gb.tick(150, True)


def sprites(g):
    m = g.gb.memory
    return [tuple(m[OAM + i * 4:OAM + i * 4 + 4]) for i in range(40)]


def marked(g, tile, dy, dx):
    """The room a sprite of the map points at, watching for longer than it flashes."""
    for _ in range(12):
        for y, x, t, _attr in sprites(g):
            if t == tile and 0 < y < 160:
                row, col = (y - dy) / 8 - Y0, (x - dx) / 8 - X0
                return int(row * 16 + col) if row % 1 == col % 1 == 0 else None
        g.gb.tick(6, True)
    return None


def shown(g):
    """Rooms the screen does not hide."""
    m = g.gb.memory
    return {r for r in range(0x80) if m[0, 0x9800 + (Y0 + r // 16) * 32 + X0 + r % 16] != HIDDEN}


def visited(g):
    return {r for r in range(0x80) if g.gb.memory[FLAGS + r] & VISITED}


def restart(g):
    """Save, go back to the title screen and continue."""
    g.gb.button_press("start")
    g.gb.button_press("select")
    g.gb.tick(6, True)
    g.gb.button_release("start")
    g.gb.button_release("select")
    g.gb.tick(90, True)
    g.press("down", wait=10)
    g.press("down", wait=10)
    g.press("a", wait=300)
    g.press("start", wait=80)
    g.press("start", wait=80)
    for _ in range(3):
        g.press("a", wait=100)
    g.gb.tick(300, True)


def main():
    g = Game(sys.argv[1])
    m, failures = g.gb.memory, 0

    def check(what, ok):
        nonlocal failures
        failures += not ok
        print(("ok    " if ok else "FAIL  ") + what)

    def open_map(where, room):
        g.press("select", wait=90)
        link, cursor = marked(g, ARROW, 6, 8), marked(g, CURSOR, 12, 4)
        check(f"{where}: marker and cursor on {room:02x} (got {link}, {cursor})",
              link == cursor == room)
        seen = shown(g)
        check(f"{where}: shows the {len(seen)} rooms Link has seen", seen == visited(g))
        g.shot()

    def close_map(where):
        state = m[GROUP], m[ROOM]
        g.press("b", wait=90)
        check(f"{where}: B closes the map",
              not any(t == CURSOR for _, _, t, _ in sprites(g)) and (m[GROUP], m[ROOM]) == state)

    g.new_game()
    open_map("start", 0x77)
    close_map("start")
    for room in (0x00, 0x0F, 0x70, 0x7F):
        warp(g, 4, room)
        open_map(f"room {room:02x}", room)
        close_map(f"room {room:02x}")
    warp(g, 4, 0x37)
    warp(g, 5, 0x37)
    check("in a cave", (m[GROUP], m[ROOM]) == (5, 0x37))
    open_map("cave of 37", 0x37)
    close_map("cave of 37")

    restart(g)
    check("the file continues", m[GROUP] == 4)
    room = m[ROOM]
    m[FLAGS:FLAGS + 0x80] = [v | VISITED for v in m[FLAGS:FLAGS + 0x80]]
    open_map("after save and continue", room)

    reached, at, good = set(), room, True
    for way in (["right"] * 16 + ["down"]) * 8 + ["left"] * 16 + ["up"] * 8:
        g.press(way, hold=2, wait=8)
        across = {"right": 1, "left": -1}.get(way, 0)
        down = {"down": 16, "up": -16}.get(way, 0)
        at = (at & 0x70) + down & 0x70 | at + across & 15
        good &= m[MENU_CURSOR] == at == marked(g, CURSOR, 12, 4)
        reached.add(at)
    check("the cursor visits all 128 rooms and no others", good and len(reached) == 128)
    g.press("a", wait=60)
    check("A opens no text", not m[0xCBA0])
    g.shot()
    if len(sys.argv) > 2:
        g.save_shots(sys.argv[2], 3, 3)
    g.close()
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
