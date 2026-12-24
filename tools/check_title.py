"""Check the title screen and the story before it: python tools/check_title.py ROM [picture.png]

Boots without touching a button, so the intro has to lead to our title by itself.
"""
import sys

from emulator import PyBoy

STAGE, STEP = 0xC2E6, 0xC2E7        # of what comes before the menu; the story is stage 2, the title 3
TIME, FADING = 0xCBB3, 0xC4AB
LOOK = 0xC4BC
# For either look: the water, a dot of the Triforce, and what stands still during the story
PLACES = {0: ((48, 112, 80, 144), (92, 38), (0, 112, 160, 144)), 1: ((32, 128, 64, 144), (100, 10), (0, 0, 8, 144))}

failed = 0


def check(what, ok):
    global failed
    failed += not ok
    print("ok   " if ok else "WRONG", what)


gb = PyBoy(sys.argv[1], window="null", cgb=True)
gb.set_emulation_speed(0)
turns, refreshes, seen = [0], [0], set()
while (gb.memory[STAGE], gb.memory[STEP]) != (2, 1):
    gb.tick(1, False)
FALLS, TRIFORCE, STILL = PLACES[gb.memory[LOOK]]
gb.hook_register(3, 0x4E98, lambda _: turns.__setitem__(0, turns[0] + 1), None)
gb.hook_register(0, 0x0040, lambda _: refreshes.__setitem__(0, refreshes[0] + 1), None)
land = set()
for i in range(6000):
    gb.tick(1, True)
    if gb.memory[STAGE] == 3:
        break
    if gb.memory[TIME] | gb.memory[TIME + 1] << 8 and not gb.memory[FADING] and i % 7 == 0:
        picture = gb.screen.image.convert("RGB")
        seen.add(picture.crop((0, 0, 160, 96)).tobytes())
        land.add(picture.crop(STILL).tobytes())
check(f"the words of the story rise ({len(seen)} pictures)", len(seen) > 200)
check("what is around them stands still", len(land) == 1)
check(f"and in every frame ({refreshes[0]}, {turns[0]})", refreshes[0] - turns[0] < 3)
check("the intro leads to the title", gb.memory[STAGE] == 3)
gb.hook_deregister(3, 0x4E98)
gb.hook_deregister(0, 0x0040)
gb.tick(80, True)
frames = []
for _ in range(64):
    gb.tick(1, True)
    frames.append(gb.screen.image.convert("RGB").copy())
if len(sys.argv) > 2:
    frames[-1].save(sys.argv[2])
falls = [f.crop(FALLS).tobytes() for f in frames]
turns, most = sum(a != b for a, b in zip(falls, falls[1:])), len(falls) - 1
# Seasons' waterfall has a new picture every eight frames, the NES's rolls all the time
check(f"the water falls ({turns} of {most} frames)", turns == most if gb.memory[LOOK] else turns in (7, 8))
check("in more than two pictures", len(set(falls)) > 3)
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
