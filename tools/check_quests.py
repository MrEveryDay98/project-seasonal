"""Both quests in one cartridge: python tools/check_quests.py ROM [shots.png]

Types names with the buttons, and goes from one file to another with and without turning
the console off. A real console starts with junk in its memory, so it also loads files after
that. That the first quest ends in the second is in play_through.py.
"""
import random
import sys

import check_saves
from check_saves import COPIES, DEATHS, MODE, RUPEES, SIZE, Console, check
from playtest import HEALTH, NAME_TYPED
from seasonal import quests

KEYS = [a + b for a, b in zip(("ABCDEF", "GHIJKL", "MNOPQR", "STUVWX", "YZ    "),
                              ("abcdef", "ghijkl", "mnopqr", "stuvwx", "yz    "))]
POND, FAIRY = 0x0B, 0x38                 # she is there in the second quest only


class Two(Console):
    def name(self, slot, name):
        """A new file, its name typed with the buttons."""
        self.down(slot)
        for _ in range(2):
            self.press("a", wait=60)
        x = y = 0
        for c in name:
            row = next(i for i, r in enumerate(KEYS) if c in r)
            column = KEYS[row].index(c)
            for button, n in ("down" if row > y else "up", abs(row - y)), \
                    ("right" if column > x else "left", abs(column - x)):
                for _ in range(n):
                    self.press(button, wait=8)
            x, y = column, row
            self.press("a", wait=10)
        bank, at = NAME_TYPED
        typed = bytes(self.gb.memory[bank, at:at + len(name)]).decode("latin-1")
        self.shot()
        self.press("start", wait=30)
        self.press("a", wait=90)
        return typed

    def quest(self):
        """Which world is Link in?"""
        self.warp(POND)
        fairy = FAIRY in [f[0] for f in self.monsters()]
        self.warp(0x77)
        self.heal()
        return 2 if fairy else 1

    def junk(self, seed):
        """Turn it on with junk in all its memory, as it is without an emulator's help."""
        self.off_and_on()
        m, rnd = self.gb.memory, random.Random(seed)

        def fill(_):
            for a in range(0xC000, 0xD000):
                m[a] = rnd.randrange(256) if seed else 0xFF
            for bank in range(1, 8):
                for a in range(0xD000, 0xE000):
                    m[bank, a] = rnd.randrange(256) if seed else 0xFF
            for a in range(0xFF80, 0xFFFE):
                m[a] = rnd.randrange(256) if seed else 0xFF
        self.gb.hook_register(0, 0x100, fill, None)

    def is_in(self, what, quest):
        there, says = self.quest(), self.gb.memory[quests.IN_SECOND] + 1
        check(f"{what}: quest {quest} (the world of {there}, the file says {says})", there == says == quest)


def main():
    with open(sys.argv[1], "rb") as f:
        rom = f.read()
    # A flash cartridge showed the wrong quest when this took the ninth bit of a bank's number
    check(f"the ROM is of a usual size: {len(rom) >> 20} MB, the header says {32 << rom[0x148] >> 10}",
          len(rom) == 32768 << rom[0x148] == quests.SIZE <= 0x400000)
    check("every change of bank asks for the quest", rom.count(quests.SET_BANK) == 4)      # the two routines, in both halves
    g = Two(sys.argv[1])
    names = "Zelda", "ZELD", "LINK"
    for slot, name in enumerate(names):
        g.files()
        typed = g.name(slot, name)
        check(f"typed {typed}", typed == name)
        g.start(slot)
        g.is_in(f"a new file called {name}", 2 if name == "Zelda" else 1)
        g.gb.memory[RUPEES] = 0x11 * (slot + 1)
        g.save(stop=False)
        g.off_and_on()
    for slot in (0, 1, 0, 2, 0):               # without turning it off
        g.files()
        g.start(slot)
        g.is_in(f"file {slot + 1} after another", 2 if slot == 0 else 1)
        check("with what was in it", g.gb.memory[RUPEES] == 0x11 * (slot + 1))
        g.save(stop=True)
        g.gb.tick(200, True)

    for seed, slot in enumerate((0, 1, 2, 0)):
        g.junk(seed)
        g.files()
        g.start(slot)
        g.is_in(f"file {slot + 1} after junk in memory", 2 if slot == 0 else 1)
    g.save(stop=True)
    g.gb.tick(200, True)

    m = g.gb.memory
    g.files()
    g.shot()
    g.start(0)
    g.warp(0x67)
    deaths = m[DEATHS]
    m[HEALTH] = 0
    g.gb.tick(500, True)
    g.press("a", wait=300)                     # go on
    g.is_in("after his death in the second quest", 2)
    check(f"deaths: {m[DEATHS]}, before {deaths}", m[DEATHS] == deaths + 1)
    g.save(stop=True)
    g.gb.tick(200, True)

    g.files()
    g.down(4)
    g.press("a", wait=60)
    check("COPY", m[MODE] == 3)
    for button in "down", "a", "down", "a", "right", "a":   # file 1 to file 3, which is not empty
        g.press(button, wait=60)
        g.shot()
    ram = g.off_and_on()
    same = [s + 1 for s in (1, 2) if ram[COPIES[s][0]:][:SIZE] == ram[COPIES[0][0]:][:SIZE]]
    print("note  copied to", same)
    for slot in range(3):
        g.files()
        g.start(slot)
        g.is_in(f"file {slot + 1} after copying", 2 if slot == 0 or slot + 1 in same else 1)
        g.off_and_on()
    if len(sys.argv) > 2:
        g.save_shots(sys.argv[2])
    g.close()
    print(f"{check_saves.failed} failed")
    sys.exit(bool(check_saves.failed))


if __name__ == "__main__":
    main()
