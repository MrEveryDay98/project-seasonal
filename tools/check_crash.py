"""Check what a crash shows: python tools/check_crash.py ROM

Breaks the running game in several ways and looks for the report of seasonal/crash.py, reads
it back, and starts again from it. A console without colour must still get Seasons' message.
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, __file__.rsplit("/", 2)[0])
from playtest import Game  # noqa: E402
from pyboy import PyBoy  # noqa: E402
from seasonal import crash, quests  # noqa: E402

failed = 0


def check(what, ok):
    global failed
    failed += not ok
    print("ok   " if ok else "WRONG", what)


def screen(gb):
    return ["".join(crash.LETTERS[t] if t < len(crash.LETTERS) else "?" for t in gb.memory[at:at + 20])
            for at in range(0x9800, 0x9A40, 32)]


# Not every crash comes here: a processor that meets a code it does not know just stops.
ways = {"no routine to set the bank": (0xC090, [0xFF]), "a routine that goes to the start": (0xC090, [0xC3, 0, 1]),
        "a stack of zeros": (0xC1E0, [0] * 64)}
one_quest = os.path.getsize(sys.argv[1]) == 0x200000     # its banks are not set by way of RAM
for what, (at, new) in ways.items():
    if one_quest and at == 0xC090:
        continue
    g = Game(sys.argv[1])
    g.new_game()
    g.warp(0x67)
    for i, b in enumerate(new):
        g.gb.memory[at + i] = b
    g.gb.tick(60, True)
    lines = screen(g.gb)
    check(f"{what}: the report", lines[0].strip() == crash.TITLE)
    if lines[0].strip() == crash.TITLE:
        check("  the room is right", lines[1][10:14] == "0467")
        seen, rom = lines[2][1:5], open(sys.argv[1], "rb").read()
        check(f"  the bank ({seen}) is one of the ROM",
              any(f"{rom[b + crash.NUMBER - 0x4000]:02X}{rom[b + crash.SAMPLE - 0x4000]:02X}" == seen
                  for b in range(0x4000, len(rom), 0x4000)))
        g.gb.tick(60 * 30)
        check("  the ROM is as it was built", screen(g.gb)[0] == crash.GOOD)
        if "-v" in sys.argv:
            print("\n".join(lines))
            g.shot()
            g.save_shots("/tmp/crash.png", 1, 3)
        g.press("start", wait=300)
        check("  START begins again", screen(g.gb)[0].strip() != crash.TITLE and (one_quest or g.gb.memory[0xC090] == quests.IN_FIRST[0]))
    g.close()

folder = tempfile.mkdtemp()
path = os.path.join(folder, "rom.gb")
rom = bytearray(open(sys.argv[1], "rb").read())
rom[0x7C * 0x4000] ^= 4                        # in a bank that is only read by the sum
open(path, "wb").write(rom)
g = Game(path)
g.new_game()
g.warp(0x67)
g.gb.memory[0xC1E0:0xC220] = [0] * 64
g.gb.tick(60 * 30, True)
check("a ROM with one wrong bit: it is found", screen(g.gb)[0] == crash.BAD)
g.close()
shutil.copy(sys.argv[1], path)
gb = PyBoy(path, window="null", cgb=False, sound_emulated=True)
gb.set_emulation_speed(0)
gb.tick(400, True)
check("without colour: not the report, but a picture", screen(gb)[0].strip() != crash.TITLE
      and len(set(gb.screen.image.convert("L").tobytes())) > 1)
gb.screen.image.convert("RGB").save(os.path.join(folder, "dmg.png"))
if "-v" in sys.argv:
    shutil.copy(os.path.join(folder, "dmg.png"), "/tmp/dmg.png")
gb.stop(save=False)
shutil.rmtree(folder)
print(f"{failed} failed")
sys.exit(bool(failed))
