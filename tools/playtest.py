"""Drive the built ROM in an emulator: start a new game and walk between rooms.

    python tools/playtest.py build/seasonal.gbc [screenshot.png]

Needs an emulator, see emulator.py, and `pip install pillow`. Exits non-zero if a check fails.
"""
import os
import shutil
import sys
import tempfile

from PIL import Image
from emulator import PyBoy

sys.path.insert(0, __file__.rsplit("/", 2)[0])
from seasonal import crash  # noqa: E402

GROUP, ROOM, LINK_Y, LINK_X = 0xCC49, 0xCC4C, 0xD00B, 0xD00D
TEXT_ACTIVE, SWORD_LEVEL, ITEM_B = 0xCBA0, 0xC6AC, 0xC680
LAYOUT, COLLISION, HEALTH = 0xCF00, 0xCE00, 0xC6A2
NAME_TYPED = 4, 0xD7A0
QUEST = int(os.environ.get("QUEST", 1))         # which one all these checks look at


class Game:
    def __init__(self, rom):
        self.dir = tempfile.mkdtemp()
        path = os.path.join(self.dir, "rom.gbc")
        shutil.copy(rom, path)
        # The game waits on the sound hardware, so sound must be emulated.
        self.gb = PyBoy(path, window="null", cgb=True, sound_emulated=True)
        self.gb.set_emulation_speed(0)
        self.shots = []
        self.may_fail = False                   # is a fault meant to happen?
        self._tick, self.gb.tick = self.gb.tick, self._careful

    def _careful(self, *args, **more):
        """No play may set off the guard against crashes: see seasonal/crash.py."""
        going = self._tick(*args, **more)
        if not self.may_fail and self.gb.frame_count > 200 and self.gb.memory[crash.SAVED]:
            raise AssertionError(f"the game had a fault at frame {self.gb.frame_count}")
        return going

    def close(self):
        self.gb.stop(save=False)
        shutil.rmtree(self.dir)

    def press(self, button, hold=4, wait=30):
        self.gb.button_press(button)
        self.gb.tick(hold, True)
        self.gb.button_release(button)
        self.gb.tick(wait, True)

    def new_game(self):
        self.gb.tick(300, True)
        self.press("start", wait=60)
        self.press("start", wait=60)
        self.press("start", wait=60)
        self.press("a", wait=60)     # file 1
        self.press("a", wait=60)     # new game
        self.press("a", wait=30)     # one letter
        if QUEST == 2:
            for i, c in enumerate(b"ZELDA\0"):
                self.gb.memory[NAME_TYPED[0], NAME_TYPED[1] + i] = c
        self.press("start", wait=30)  # jump to OK
        self.press("a", wait=90)
        self.press("a", wait=60)     # text speed
        self.press("a", wait=400)    # start

    @property
    def state(self):
        m = self.gb.memory
        # WRAM bank 1 is the normal one between frames.
        return m[GROUP], m[ROOM], m[LINK_Y], m[LINK_X]

    def warp(self, room, y=0x58, x=0x78):
        """Fade to an overworld screen, as if through a door."""
        for i, v in enumerate((0x80 | 4, room, 0, y & 0xF0 | x >> 4, 3)):
            self.gb.memory[0xCC63 + i] = v
        self.unharmed(150)

    def unharmed(self, frames):
        """Let time pass while nothing can hurt Link: some monsters take four hearts at once."""
        for _ in range(frames // 10):
            self.gb.memory[0xD02B] = 0x80               # from here up he does not blink
            self.gb.tick(10, True)
        self.gb.memory[0xD02B] = 0

    def monsters(self):
        """(id, subid, state, y, x) of each live enemy."""
        m = self.gb.memory
        return [tuple(m[a + i] for i in (1, 2, 4, 0x0B, 0x0D))
                for a in range(0xD080, 0xE080, 0x100) if m[a]]

    def heal(self):
        self.gb.memory[HEALTH] = self.gb.memory[HEALTH + 1]

    def place(self, y, x):
        self.gb.memory[LINK_Y] = y
        self.gb.memory[LINK_X] = x
        self.gb.tick(20, True)

    def layout(self):
        return bytes(self.gb.memory[LAYOUT:LAYOUT + 0xB0])

    def solid(self, y, x):
        return self.gb.memory[COLLISION + (y >> 4) * 16 + (x >> 4)] != 0

    def shot(self):
        self.shots.append(self.gb.screen.image.convert("RGB").copy())

    def save_shots(self, path, columns=4, scale=2):
        rows = (len(self.shots) + columns - 1) // columns
        im = Image.new("RGB", (160 * columns, 144 * rows))
        for i, s in enumerate(self.shots):
            im.paste(s, (i % columns * 160, i // columns * 144))
        im.resize((im.width * scale, im.height * scale), 0).save(path)


def play_cave(g, check):
    """Take the sword from the cave on the starting screen."""
    m = g.gb.memory

    def close_text():
        for _ in range(15):
            if not m[TEXT_ACTIVE]:
                return True
            g.gb.tick(60, True)
            g.press("a", wait=20)
        return False

    def go_in():
        g.place(0x2C, 0x38)
        g.press("up", hold=30, wait=200)
        g.shot()

    go_in()
    check("the cave mouth leads inside", g.state[:2] == (5, 0x77))
    check("the old man speaks", m[TEXT_ACTIVE] and close_text())
    g.press("up", hold=50, wait=30)
    g.shot()
    check("Link picks up the sword", m[SWORD_LEVEL] == 1 and m[ITEM_B] == 5 and close_text())
    g.press("down", hold=80, wait=200)
    check("the way out leads back to the mouth", g.state == (4, 0x77, 0x18, 0x38))
    go_in()
    check("the old man is gone afterwards", g.state[:2] == (5, 0x77) and not m[TEXT_ACTIVE])
    g.press("down", hold=80, wait=200)


def play_monsters(g, check):
    """Fight on a few overworld screens. Link must have the sword."""
    m = g.gb.memory
    octorok, zora, ghini, armos, fairy = 0x09, 0x08, 0x17, 0x1D, 0x38

    g.warp(0x67)
    g.shot()
    check("four Octoroks at the Level 1 crossroads", [f[0] for f in g.monsters()] == [octorok] * 4)
    for _ in range(60):
        alive = g.monsters()
        if not alive:
            break
        g.heal()
        m[LINK_Y], m[LINK_X], m[0xD008] = min(alive[0][3] + 14, 0xA0), alive[0][4], 0
        g.press("b", wait=14)
    check("the sword kills them", not g.monsters())
    for d, x in (("right", 0xDC), ("left", 20)):
        ahead = range(0xD8, 0xF0, 16) if d == "right" else (8, 24)
        y = next(i * 16 + 8 for i in range(1, 10)
                 if not any(g.solid(i * 16 + 8, c) for c in ahead))
        g.heal()
        g.place(y, x)
        g.press(d, hold=50, wait=50)
    check("they stay dead after a walk next door", g.state[1] == 0x67 and not g.monsters())

    g.warp(0x2D)
    g.shot()
    check("a Zora in the river", zora in [f[0] for f in g.monsters()])
    g.heal()
    g.warp(0x08)
    boulders = [a for a in range(0xD0C0, 0xE0C0, 0x100) if m[a] and m[a + 1] == 0x48]
    g.shot()
    check("three boulders on the mountain", len(boulders) == 3)
    g.warp(0x39, 0x98, 0x68)
    g.shot()
    check("the fairy waits at her pond", [f[0] for f in g.monsters()] == [fairy])

    g.warp(0x21, 0x68, 0x58)
    g.heal()
    g.place(0x48, 0x58)
    before = len(g.monsters())
    g.press("up", hold=60, wait=60)
    g.shot()
    check("pushing a gravestone wakes a Ghini",
          before == 1 and [f[0] for f in g.monsters()] == [ghini] * 2)
    room, y, x = {1: (0x0B, 0x68, 0x88), 2: (0x1C, 0x68, 0x68)}[QUEST]
    g.warp(room, 0x88, 0x78)
    g.heal()
    g.place(y + 12, x)
    g.press("up", hold=30, wait=90)
    g.shot()
    check("touching a statue wakes one Armos",
          sum(f[0] == armos and f[2] > 8 for f in g.monsters()) == 1 and not g.solid(y, x))
    m[LINK_Y] = 0x98
    g.gb.tick(60, True)
    hits, a = 0, next(a for a in range(0xD080, 0xE080, 0x100) if m[a] and m[a + 1] == armos and m[a + 2] & 0x80)
    for _ in range(60):
        g.heal()
        if not m[a] or m[a + 1] != armos or not m[a + 0x29]:
            break
        if m[a + 0x2B]:
            g.gb.tick(4, True)
            continue
        health = m[a + 0x29]
        m[LINK_Y], m[LINK_X], m[0xD008] = m[a + 0x0B] + 14, m[a + 0x0D], 0
        g.press("b", wait=11)
        hits += m[a + 0x29] < health
    check(f"the first sword beats it in three hits ({hits})", hits == 3)

    g.warp(0x22, 0x88, 0x78)
    first, seen = m[0xCC00], 0
    g.gb.button_press("left")
    for _ in range(300):
        g.gb.tick(1, False)
        g.heal()
        first, seen = m[0xCC00], seen + (m[0xCC00] != first)
    g.gb.button_release("left")
    check(f"no slowdown among the dozen statues of Level 6 ({seen} of 300 frames)", seen > 260)


def main():
    g = Game(sys.argv[1])
    failures = 0

    def check(what, ok):
        nonlocal failures
        failures += not ok
        print(("ok    " if ok else "FAIL  ") + what)

    g.new_game()
    g.shot()
    group, room, y, x = g.state
    check(f"new game starts in room 77 (got {group}:{room:02x} at {y:02x},{x:02x})",
          (group, room) == (4, 0x77))
    play_cave(g, check)
    g.place(0x58, 0x68)
    # Leave each way along an open row or column, then come back.
    back = dict(up="down", down="up", left="right", right="left")
    step = dict(up=-16, down=16, left=-1, right=1)
    for d in ("left", "right", "up"):
        home = g.state[1]
        lines = [i * 16 + 8 for i in (range(11) if d in ("left", "right") else range(15))
                 if not any(g.solid(*((i * 16 + 8, c) if d in ("left", "right") else (c, i * 16 + 8)))
                            for c in ([24, 8] if d in ("left", "up") else
                                      [0xD8, 0xE8] if d == "right" else [0x98, 0xA8]))]
        if not lines:
            check(f"found an exit {d}", False)
            continue
        line = lines[len(lines) // 2]
        near = {"left": (line, 24), "right": (line, 0xD8), "up": (24, line)}[d]
        g.place(*near)
        g.shot()
        for way, want in ((d, home + step[d]), (back[d], home)):
            g.press(way, hold=60, wait=60)
            g.shot()
            check(f"walk {way} into room {want:02x} (got {g.state[1]:02x})", g.state[1] == want)
    play_monsters(g, check)
    if len(sys.argv) > 2:
        g.save_shots(sys.argv[2])
    g.close()
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
