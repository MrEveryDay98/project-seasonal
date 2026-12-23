"""Check the title screen: python tools/check_title.py ROM [picture.png]

Boots without touching a button, so the intro has to lead to our title by itself.
"""
import sys

from pyboy import PyBoy

STAGE, STEP = 0xC2E6, 0xC2E7        # of what comes before the menu; the title is stage 3
FALLS = (48, 112, 80, 144)
TRIFORCE = (92, 38)             # a dot of it between the letters

failed = 0


def check(what, ok):
    global failed
    failed += not ok
    print("ok   " if ok else "WRONG", what)


gb = PyBoy(sys.argv[1], window="null", cgb=True)
gb.set_emulation_speed(0)
for _ in range(6000):
    gb.tick(1, False)
    if gb.memory[STAGE] == 3:
        break
check("the intro leads to the title", gb.memory[STAGE] == 3)
gb.tick(80, True)
frames = []
for _ in range(64):
    gb.tick(1, True)
    frames.append(gb.screen.image.convert("RGB").copy())
if len(sys.argv) > 2:
    frames[-1].save(sys.argv[2])
falls = [f.crop(FALLS).tobytes() for f in frames]
check("the water moves in every frame", all(a != b for a, b in zip(falls, falls[1:])))
check("the Triforce glows", len({f.getpixel(TRIFORCE) for f in frames}) > 3)
still = {f.crop((0, 80, 160, 104)).tobytes() for f in frames}
check("the words stand still", len(still) == 1)
for _ in range(3000):
    gb.tick(1, False)
    if gb.memory[STAGE] != 3:
        break
check("left alone, it goes back to the intro", gb.memory[STAGE] != 3)
gb.stop(save=False)

gb = PyBoy(sys.argv[1], window="null", cgb=True)
gb.set_emulation_speed(0)
for i in range(1200):
    if i % 40 == 0 and gb.memory[STAGE] != 3:
        gb.button("start")
    gb.tick(1, False)
    if (gb.memory[STAGE], gb.memory[STEP]) == (3, 1):
        break
gb.tick(60, True)
title = gb.screen.image.convert("RGB").tobytes()
gb.button("start")
gb.tick(150, True)
colors = gb.screen.image.convert("RGB").getcolors()
check("start opens the menu", gb.screen.image.convert("RGB").tobytes() != title and (0, 0, 0) == max(colors)[1])
gb.stop(save=False)
print(f"{failed} failed")
sys.exit(bool(failed))
