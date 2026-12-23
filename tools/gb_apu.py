"""What the Game Boy's sound chip makes of a log of register writes, tick by tick."""

NAMES = "square 1", "square 2", "wave", "noise"
STEP = 64 / 59.73                             # clocks of the envelopes in a tick


class Chip:
    def __init__(self):
        self.regs = {0x1A: 0x80}              # the engine leaves the wave channel on
        self.age = [0] * 4                    # ticks since the last start
        self.on = [False] * 4
        self.wave = bytes(16)

    def write(self, reg, value):
        r = reg & 0xFF
        self.regs[r] = value
        if 0x30 <= r < 0x40:
            i = r - 0x30
            self.wave = self.wave[:i] + bytes([value]) + self.wave[i + 1:]
        for c, start in enumerate((0x14, 0x19, 0x1E, 0x23)):
            if r == start and value & 0x80:
                self.age[c], self.on[c] = 0, True

    def volume(self, c):
        """0 to 15, as it is about the middle of the tick."""
        get = self.regs.get
        if not self.on[c]:
            return 0
        if c == 2:
            return {0: 0, 1: 15, 2: 7.5, 3: 3.75}[get(0x1C, 0) >> 5 & 3] if get(0x1A, 0) & 0x80 else 0
        env, length, control = (get(r, 0) for r in ((0x12, 0x11, 0x14), (0x17, 0x16, 0x19), 0, (0x21, 0x20, 0x23))[c])
        if not env & 0xF8:
            return 0
        if control & 0x40 and self.age[c] >= (64 - (length & 63)) / 256 * 59.73:
            return 0
        volume, pace = env >> 4, env & 7
        steps = int((self.age[c] + 0.5) * STEP / pace + 0.5 / pace) if pace else 0
        return min(volume + steps, 15) if env & 8 else max(volume - steps, 0)

    def hertz(self, c):
        get = self.regs.get
        if c == 3:
            v = get(0x22, 0)
            return 524288 / (v & 7 or 0.5) / 2 ** ((v >> 4) + 1)
        x = 2048 - (get((0x13, 0x18, 0x1D)[c], 0) | (get((0x14, 0x19, 0x1E)[c], 0) & 7) << 8)
        return (131072, 131072, 65536)[c] / x

    def duty(self, c):
        return self.regs.get((0x11, 0x16)[c], 0) >> 6 if c < 2 else self.wave

    def tick(self):
        out = [(self.volume(c), self.hertz(c), self.duty(c) if c < 3 else 0) for c in range(4)]
        self.age = [a + 1 for a in self.age]
        return out


def replay(log, first=None, last=None):
    """[(for each channel (volume, hertz, duty or waveform)), {channels that were started}]
    of every tick from `log`: [(tick, register, value)]."""
    chip, out, at = Chip(), [], 0
    log = sorted(log, key=lambda e: e[0])
    for tick in range(log[0][0], (last if last is not None else log[-1][0]) + 1):
        started = set()
        while at < len(log) and log[at][0] == tick:
            _, reg, value = log[at]
            chip.write(reg, value)
            if reg & 0xFF in (0x14, 0x19, 0x1E, 0x23) and value & 0x80:
                started.add((0x14, 0x19, 0x1E, 0x23).index(reg & 0xFF))
            at += 1
        state = chip.tick()
        if first is None or tick >= first:
            out.append((state, started))
    return out
