"""What the NES sounds like, by its own code: runs the game's sound driver in a 6502
emulator (needs `pip install py65`) and works out what the sound chip would play.

Shares nothing with seasonal/nessound.py, which it is there to check.
"""
from py65.devices.mpu6502 import MPU

DRIVE_AUDIO, STOP = 0x9825, 0x0300
SONG, SAMPLE, TUNE1, EFFECT, TUNE0 = 0x600, 0x601, 0x602, 0x603, 0x604
CYCLES = 29781                                # of a frame; the driver restarts the counter in each
LENGTHS = (10, 254, 20, 2, 40, 4, 80, 6, 160, 8, 60, 10, 14, 12, 26, 14,
           12, 16, 24, 18, 48, 20, 96, 22, 192, 24, 72, 26, 16, 28, 32, 30)


class Memory(list):
    def __setitem__(self, at, value):
        if at.__class__ is int and 0x4000 <= at < 0x4018:
            self.log.append((at, value))
        list.__setitem__(self, at, value)


class Apu:
    """Volumes and pitches frame by frame; clocks are at a quarter of a frame."""

    def __init__(self):
        self.regs = [0] * 0x18
        self.start, self.level, self.wait = [False] * 4, [0] * 4, [0] * 4
        self.length = [0] * 4
        self.linear, self.reload = 0, False

    def write(self, at, value):
        r = at - 0x4000
        self.regs[r] = value
        if r == 0x15:
            for i in range(4):
                if not value >> i & 1:
                    self.length[i] = 0
        elif r < 0x10 and r & 3 == 3:
            c = r >> 2
            if self.regs[0x15] >> c & 1:
                self.length[c] = LENGTHS[value >> 3]
            self.start[c] = True
            if c == 2:
                self.reload = True

    def quarter(self):
        for c in 0, 1, 3:
            if self.start[c]:
                self.start[c], self.level[c], self.wait[c] = False, 15, self.regs[4 * c] & 15
            elif self.wait[c]:
                self.wait[c] -= 1
            else:
                self.wait[c] = self.regs[4 * c] & 15
                self.level[c] = self.level[c] - 1 if self.level[c] else 15 if self.regs[4 * c] & 32 else 0
        if self.reload:
            self.linear = self.regs[8] & 127
        elif self.linear:
            self.linear -= 1
        if not self.regs[8] & 128:
            self.reload = False

    def half(self):
        for c in range(4):
            if self.length[c] and not self.regs[4 * c] & (128 if c == 2 else 32):
                self.length[c] -= 1

    def volume(self, c):
        if not self.length[c]:
            return 0
        if c == 2:
            return 15 if self.linear else 0
        return self.regs[4 * c] & 15 if self.regs[4 * c] & 16 else self.level[c]

    def period(self, c):
        return self.regs[4 * c + 3] << 8 & 0x700 | self.regs[4 * c + 2]


def run(rom, frames, requests):
    """`requests`: {frame: [(address, value)]}. For each frame: the volumes of the four
    channels (averages), periods, the register writes that started notes."""
    mem = Memory([0] * 0x10000)
    mem.log = []
    list.__setitem__(mem, slice(0x8000, 0xC000), rom.read(0, 0x8000, 0x4000))
    list.__setitem__(mem, slice(0xC000, 0x10000), rom.read(7, 0xC000, 0x4000))
    apu, out = Apu(), []
    apu.write(0x4015, 0x0F)
    cpu = MPU(memory=mem, pc=0)
    for f in range(frames):
        for at, value in requests.get(f, ()):
            mem[at] = value
        cpu.pc = DRIVE_AUDIO
        cpu.stPushWord(STOP - 1)
        while cpu.pc != STOP:
            cpu.step()
        log, mem.log = mem.log, []
        started = set()
        for at, value in log:
            apu.write(at, value)
            if at == 0x4017:                  # and at once a clock for all
                apu.quarter()
                apu.half()
            elif at in (0x4003, 0x4007, 0x400B, 0x400F):
                started.add((at - 0x4000) >> 2)
        volumes = [[], [], [], []]
        for clock in range(3):
            apu.quarter()
            if clock == 1:
                apu.half()
            for c in range(4):
                volumes[c].append(apu.volume(c))
        out.append(([sum(v) / 3 for v in volumes], [apu.period(c) for c in range(3)] + [apu.regs[0x0E]],
                    started, [v for a, v in log if a == 0x4012 or a == 0x4013]))
    return out
