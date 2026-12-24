"""Check saving: python tools/check_saves.py ROM

Plays through the menus with the buttons only, and really turns the console off in
between: the cartridge's memory goes to a file, and a new emulator starts from it.
"""
import os
import sys

from emulator import PyBoy

from playtest import HEALTH, QUEST, ROOM, Game
sys.path.insert(0, __file__.rsplit("/", 2)[0])
from seasonal import options  # noqa: E402

FILE, SIZE = 0xC5B0, 0x550                     # what is kept of a game
COPIES = [(0x0010 + 0x550 * i, 0x1000 + 0x550 * i) for i in range(3)]
RUPEES, SWORD_LEVEL, TREASURES, BAG, PIECES, FLAGS = 0xC6A5, 0xC6AC, 0xC692, 0xC680, 0xC6BB, 0xC700
MODE, MENU, PAGE, CURSOR = 0xCBB3, 0xCBCB, 0xCBCF, 0xCBD1
RESPAWN, DEATHS = 0xC62B, 0xC61E
STAGE = 0xC2E6                                 # of what comes before the menu, see check_title.py
CLOCK = range(0xC622, 0xC626)                  # time played goes on
failed = 0


def check(what, ok):
    global failed
    failed += not ok
    print("ok   " if ok else "WRONG", what)


class Console(Game):
    def off_and_on(self, spoil=()):
        path = os.path.join(self.dir, "rom.gbc")
        self.gb.stop(save=True)
        with open(path + ".ram", "rb") as f:
            ram = bytearray(f.read())
        for at in spoil:
            ram[at] ^= 0x55
        with open(path + ".ram", "wb") as f:
            f.write(ram)
        self.gb = PyBoy(path, window="null", cgb=True, sound_emulated=True)
        self.gb.set_emulation_speed(0)
        return ram

    def files(self):
        """To the list of files; it takes one press less after a game."""
        self.gb.tick(300, True)
        for _ in range(3):
            self.press("start", wait=60)
            if self.gb.memory[MODE] == 1:
                break
        check("the list of files comes up", self.gb.memory[MODE] == 1)

    def down(self, n):
        for _ in range(n):
            self.press("down", wait=20)

    def start(self, slot):
        self.down(slot)
        self.press("a", wait=60)
        self.press("a", wait=400)

    def create(self, slot):
        self.down(slot)
        self.press("a", wait=60)
        self.press("a", wait=60)
        self.press("a", wait=30)
        self.press("start", wait=30)
        self.press("a", wait=90)

    def save_menu(self):
        self.press("start", wait=60)
        self.press("select", wait=60)
        self.press("down", wait=20)
        self.press("down", wait=20)
        self.press("right", wait=20)
        self.press("a", wait=90)

    def save(self, stop):
        self.save_menu()
        self.down(2 if stop else 1)
        self.press("a", wait=200)

    def content(self):
        m = self.gb.memory
        return bytes(0 if a in CLOCK else m[a] for a in range(FILE + 2, FILE + SIZE))


def progress(g, n):
    """Something different in each file."""
    m = g.gb.memory
    for i, t in enumerate((0x05, 0x03, 0x06, 0x0E)[:n + 1]):
        m[TREASURES + t // 8] |= 1 << t % 8
        m[BAG + 2 * i] = t
    m[SWORD_LEVEL] = n + 1
    m[0xC6AA] = m[0xC6AB] = 0x04 + n
    m[RUPEES], m[PIECES] = 0x17 * (n + 1), (1 << 2 * n + 1) - 1
    m[HEALTH] = m[HEALTH + 1] = 4 * (4 + n)
    for i in range(n, 0x400, 7):               # opened, seen, taken
        m[FLAGS + i] |= 0x10 << n % 3


def main():
    rom = sys.argv[1]
    g = Console(rom)
    kept = {}
    for slot in range(3):
        g.files()
        g.create(slot)
        g.start(slot)
        progress(g, slot)
        g.warp((0x77, 0x67, 0x55)[slot])
        g.save(stop=False)
        m = g.gb.memory
        kept[slot] = g.content()
        check(f"file {slot + 1}: saved, and the game goes on", m[0xCBCB] == 0 and m[ROOM] == (0x77, 0x67, 0x55)[slot])
        before = g.state
        g.press("left", hold=8)
        check("Link can move", g.state != before)
        ram = g.off_and_on()
        for at in COPIES[slot]:
            # the check digits at the start aside
            same = bytes(0 if FILE + i in CLOCK else ram[at + i] for i in range(2, SIZE)) == kept[slot]
            check(f"file {slot + 1}: all of it is in the cartridge", same)

    for slot in range(3):
        g.files()
        g.start(slot)
        now, m = g.content(), g.gb.memory
        # entering a screen marks it as seen and sets where Link comes back; compare the rest
        odd = [FILE + 2 + i for i, (a, b) in enumerate(zip(kept[slot], now)) if a != b]
        odd = [a for a in odd if not (a < 0xC680 or a >= FLAGS and m[a] & 0x10)]
        check(f"file {slot + 1}: comes back after the power was off {[hex(a) for a in odd]}", not odd)
        check(f"file {slot + 1}: sword {m[SWORD_LEVEL]}, {m[RUPEES]:02x} Rupees, {m[HEALTH + 1] // 4} hearts",
              (m[SWORD_LEVEL], m[RUPEES], m[HEALTH + 1] // 4) == (slot + 1, 0x17 * (slot + 1), 4 + slot))
        check(f"file {slot + 1}: starts at the first screen {[hex(v) for v in g.state]}",
              g.state == (4, 0x77, 0x58, 0x68))
        m[RUPEES] = 0x99
        if slot == 0:                              # turned off without saving
            g.off_and_on()
        elif slot == 1:
            g.save(stop=True)
            g.gb.tick(200, True)
            check("save and quit leads back to the story and the title", m[STAGE] in (2, 3))
            g.off_and_on()
        else:
            g.save_menu()
            g.press("a", wait=120)                 # go on without saving
            check("one can go back to the game from there", m[RUPEES] == 0x99)
            g.off_and_on()
    for slot, rupees in enumerate((0x17, 0x99, 0x17 * 3)):
        g.files()
        g.start(slot)
        check(f"file {slot + 1} has what was saved last ({rupees:02x} Rupees)", g.gb.memory[RUPEES] == rupees)
        g.off_and_on()

    # --- one of the two copies is spoilt, then both --------------------------------
    g.off_and_on(spoil=[COPIES[2][0] + 0x100])
    g.files()
    g.start(2)
    check("a file with one spoilt copy is still there", g.gb.memory[RUPEES] == 0x17 * 3)
    ram = g.off_and_on()
    check("and both copies are good again", all(ram[COPIES[2][0] + i] == ram[COPIES[2][1] + i] for i in range(SIZE)))
    g.off_and_on(spoil=[COPIES[2][0] + 0x100, COPIES[2][1] + 0x200])
    g.files()
    g.down(2)
    g.press("a", wait=60)
    check("a file with both copies spoilt counts as empty", g.gb.memory[MODE] == 5)
    g.off_and_on()

    # --- copy and erase; the settings stay ------------------------------------------
    g.files()
    g.down(3)
    g.press("a", wait=60)                          # SETTINGS
    for _ in range(2):
        g.press("right", wait=60)
        g.press("down", wait=20)
    chosen = [g.gb.memory[a] for a in options.AT.values()]
    g.press("b", wait=60)
    g.down(4)
    g.press("a", wait=60)                          # COPY
    check("COPY", g.gb.memory[MODE] == 3)
    for button in "down", "a", "down", "a", "right", "a":   # from QUIT to file 1; to file 3; yes
        g.press(button, wait=60)
        g.shot()
    ram = g.off_and_on()
    copied = [s for s in (1, 2) if ram[COPIES[s][0]:COPIES[s][0] + SIZE] == ram[COPIES[0][0]:COPIES[0][0] + SIZE]]
    check(f"file 1 was copied to {[s + 1 for s in copied]}", copied == [2])
    g.files()
    g.down(4)
    g.press("right", wait=20)
    g.press("a", wait=60)                          # ERASE
    check("ERASE", g.gb.memory[MODE] == 4)
    for button in "down", "down", "a", "right", "a":        # from QUIT to file 2; yes
        g.press(button, wait=60)
        g.shot()
    m = g.gb.memory
    after = g.off_and_on()
    gone = [s for s in range(3) if not any(after[COPIES[s][0]:COPIES[s][0] + SIZE])]
    left = [s for s in range(3) if after[COPIES[s][0]:COPIES[s][0] + SIZE] == ram[COPIES[s][0]:COPIES[s][0] + SIZE]]
    check(f"erased: file {[s + 1 for s in gone]}, as before: {[s + 1 for s in left]}", gone == [1] and left == [0, 2])
    g.files()
    now = [g.gb.memory[a] for a in options.AT.values()]
    check(f"the settings are still {chosen}", now == chosen and any(chosen))

    # --- when Link dies ---------------------------------------------------------------
    g.start(2)
    m = g.gb.memory
    g.warp(0x67)
    m[RUPEES], m[HEALTH] = 0x42, 0
    g.gb.tick(500, True)
    g.shot()
    g.down(2)
    g.shot()
    g.press("a", wait=200)
    g.off_and_on()
    g.files()
    g.start(2)
    m = g.gb.memory
    g.shot()
    check(f"after his death all he had is saved: {m[RUPEES]:02x} Rupees, {m[DEATHS]} death, {m[HEALTH] / 4} hearts",
          m[RUPEES] == 0x42 and m[DEATHS] == 1 and m[HEALTH] >= 12)

    # --- where he comes back: the entrance of the level, or the first screen ------------
    first, level = (4, 0x77), (4, {1: 0xF3, 2: 0xF7}[QUEST])
    for name, place, there in (("the overworld", (4, 0x67), first), ("a cave", (5, 0x77), first),
                               ("Level 1", level, level)):
        for dying in False, True:
            m = g.gb.memory
            for i, v in enumerate((0x80 | place[0], place[1], 1, 0x87, 3)):      # as through a door
                m[0xCC63 + i] = v
            g.gb.tick(200, True)
            for _ in range(15):                    # the name of the level, or what the old man says
                if not m[0xCBA0]:
                    break
                g.press("a", wait=30)
            check(f"in {name}", g.state[:2] == place)
            if dying:
                m[HEALTH] = 0
                g.gb.tick(500, True)
                g.press("a", wait=500)             # go on
            else:
                g.save(stop=True)
                g.off_and_on()
                g.files()
                g.start(2)
            g.shot()
            check(f"{'dying' if dying else 'save and quit'} in {name} leads to {[hex(v) for v in g.state]}",
                  g.state[:2] == there and (there == level or g.state[2:] == (0x58, 0x68)))
    if len(sys.argv) > 2:
        g.save_shots(sys.argv[2])
    g.close()
    print(f"{failed} failed")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
