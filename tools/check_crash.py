"""Check what a crash shows: python tools/check_crash.py ROM

Breaks the running game in several ways and looks for the report of seasonal/crash.py, reads
it back, and starts again from it. A console without colour must still get Seasons' message.
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, __file__.rsplit("/", 2)[0])
from playtest import Game, QUEST  # noqa: E402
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


one_quest = os.path.getsize(sys.argv[1]) == 0x200000     # its banks are not set by way of RAM


class Fault:
    """What both photos of a console showed: at the end of a call between banks the wrong word
    is taken from the stack for the bank to go back to."""
    def __init__(self, game, word, skip=0):
        self.game, self.word, self.skip = game, word, skip
        game.may_fail = True
        game.gb.hook_register(0, crash.CALL + 13, self.now, None)

    def now(self, _):
        m, at = self.game.gb.memory, self.game.gb.register_file.SP
        if self.word is None or not 0xC190 < at < 0xC220 or m[0xC21E] | m[0xC21F] << 8 != crash.LOOP:
            return
        if self.skip:
            self.skip -= 1
            return
        m[at], m[at + 1] = self.word & 0xF0, self.word >> 8     # there are no other flags
        self.word = None


g = Game(sys.argv[1])
g.new_game()
second = g.gb.memory[quests.IN_SECOND]
check("this is the quest asked for", second == QUEST - 1)
done = 0
for word in (0x0097, 0x60D7, 0x422E, 0x0080):
    for skip in range(0, 12):
        g.warp(0x67)
        g.may_fail = True
        g.gb.memory[crash.SAVED] = 0
        fault = Fault(g, word, skip)
        g.gb.tick(3)
        g.gb.hook_deregister(0, crash.CALL + 13)
        g.gb.tick(20)
        frame, x = g.gb.memory[0xCC00], g.state[3]
        g.gb.button_press("left")
        g.gb.tick(20)
        g.gb.button_release("left")
        m = g.gb.memory
        ok = (fault.word is None and m[crash.SAVED] == 1 and (m[0xCC00] - frame) % 256 == 20 and g.state[1] == 0x67
              and g.state[3] < x and screen(g.gb)[0].strip() != crash.TITLE)
        done += ok
        if not ok:
            check(f"the word {word:04x} at call {skip}: the game goes on, {m[crash.SAVED]} faults", False)
check(f"{done} wrong words on the stack: the game goes on after each", done == 48)
m = g.gb.memory
if not one_quest:
    routine = (quests.IN_FIRST, quests.IN_OTHER)[second]
    check("the routine that sets the bank is as it was", bytes(m[quests.SET_BANK_AT:quests.SET_BANK_AT + 8]) == routine)
m[crash.SAVED] = 0
for i in range(2):                             # in one second: that is no accident any more
    fault = Fault(g, 0x60D7)
    g.gb.tick(3)
    g.gb.hook_deregister(0, crash.CALL + 13)
    g.gb.tick(20)
    check(f"fault {i + 1} within a second: {('the game goes on', 'the report')[i]}",
          (screen(g.gb)[0].strip() == crash.TITLE) == bool(i))
check("  it says that one went before", screen(g.gb)[1][18:20] == "01")
g.close()

# Not every crash comes here: a processor that meets a code it does not know just stops.
ways = {"no routine to set the bank": (0xC090, [0xFF]), "a routine that goes to the start": (0xC090, [0xC3, 0, 1]),
        "a stack of zeros": (0xC1E0, [0] * 64)}
for what, (at, new) in ways.items():
    if one_quest and at == 0xC090:
        continue
    g = Game(sys.argv[1])
    g.new_game()
    g.warp(0x67)
    g.may_fail = True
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
        g.gb.memory[crash.SAVED] = 0x77         # as if switched on: anything may be there
        g.press("start", wait=300)
        check("  START begins again", screen(g.gb)[0].strip() != crash.TITLE and (one_quest or g.gb.memory[0xC090] == quests.IN_FIRST[0]))
        check("  the count of faults begins at 0", g.gb.memory[crash.SAVED] == 0)
    g.close()

folder = tempfile.mkdtemp()
path = os.path.join(folder, "rom.gb")
rom = bytearray(open(sys.argv[1], "rb").read())
rom[0x7C * 0x4000] ^= 4                        # in a bank that is only read by the sum
open(path, "wb").write(rom)
g = Game(path)
g.new_game()
g.warp(0x67)
g.may_fail = True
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
