"""Run the game's own room-layout code in a 6502 emulator and compare every tile
with our decoder. Needs `pip install py65`.

    python tools/crosscheck_6502.py path/to/rom.nes
"""
import os
import sys

from py65.devices.mpu6502 import MPU

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from seasonal.nesrom import NesRom  # noqa: E402
from seasonal.world import CELLAR_IDS, World  # noqa: E402

LEVEL, ROOM, TILES, ATTRS, BLOCK, INFO = 0x10, 0xEB, 0x6530, 0x530, 0x687E, 0x6B7E
STOP = 0x0700


def call(mem, addr, **regs):
    cpu = MPU(memory=mem, pc=addr)
    for k, v in regs.items():
        setattr(cpu, k, v)
    cpu.stPushWord(STOP - 1)
    for _ in range(2_000_000):
        if cpu.pc == STOP:
            return
        cpu.step()
    raise RuntimeError(f"routine ${addr:04X} did not return")


def memory(rom, block, info, level, room):
    mem = [0] * 0x10000
    mem[0x8000:0xC000] = rom.read(5, 0x8000, 0x4000)
    mem[0xC000:] = rom.read(7, 0xC000, 0x4000)
    # The game copies helper routines and tables into RAM at boot.
    mem[0x6C90:0x7F00] = rom.read(1, 0xA500, 0x1270)
    mem[0x67F0:0x687E] = rom.read(6, 0x9CD8, 0x8E)
    mem[BLOCK:BLOCK + 768] = block
    mem[INFO:INFO + 252] = info
    mem[LEVEL], mem[ROOM] = level, room
    return mem


def squares(mem, cols, rows, x0=0, y0=0):
    def t(x, y):
        return mem[TILES + x * 22 + y]
    return [[(t(x, y), t(x, y + 1), t(x + 1, y), t(x + 1, y + 1))
             for x in range(x0 * 2, (x0 + cols) * 2, 2)] for y in range(y0 * 2, (y0 + rows) * 2, 2)]


def main():
    rom = NesRom.load(sys.argv[1])
    bad = checked = 0
    for quest in (1, 2):
        w = World(rom, quest)
        for level in range(10):
            if level and w.block(level) == w.block(level - 1):
                continue  # same room block as the previous level
            for room in range(0x80):
                layout = w.attrs(level, room)[3] & 0x3F
                mem = memory(rom, w.block(level), w.levels[level], level, room)
                if level == 0:
                    call(mem, 0xA9F4)
                    ok = squares(mem, 16, 11) == w.overworld_layout(room)[0]
                    call(mem, 0x83D7, a=room)
                    r = w.overworld_room(room)
                    for y in range(11):
                        for x in range(16):
                            cell = mem[ATTRS + (y // 2) * 8 + x // 2]
                            pal = cell >> ((x % 2) * 2 + (y % 2) * 4) & 3
                            inner = 2 <= x <= 13 and 2 <= y <= 8
                            ok &= pal == r["palette_inner" if inner else "palette_outer"]
                elif layout in CELLAR_IDS:
                    n = layout - 0x3E
                    call(mem, 0xAB30)
                    call(mem, 0xAB4F, x=4 + 2 * n)
                    ok = squares(mem, 16, 11) == w.cellar_layout(n)
                elif layout < 42:
                    call(mem, 0xA720)
                    ok = squares(mem, 12, 7, 2, 2) == w.floor_layout(layout)
                else:
                    continue
                checked += 1
                if not ok:
                    bad += 1
                    print(f"MISMATCH quest {quest} level {level} room ${room:02X}")
    print(f"{checked - bad} of {checked} rooms match the original code")
    sys.exit(bool(bad))


main()
