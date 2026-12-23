"""Hear and measure the built ROM: asks its engine for a sound and notes, tick by tick,
what goes into the sound registers, and the sound itself. Used by check_sound.py.

    python tools/soundlab.py ROM out.wav seconds number [number ...] [music=N] [sound=N]

records numbers of Seasons (hex), each for the same share of the time.
"""
import os
import sys
import wave

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")]
from playtest import Game  # noqa: E402
from seasonal import options  # noqa: E402

QUEUE, TAIL, CHANNELS = 0xC0A0, 0xFFB3, 0xC06D
HALF = 0x100 * (int(os.environ.get("QUEST", 1)) - 1)       # where the banks of the quest begin
ENGINE, OURS, UPDATE = HALF + 0x39, HALF + 0x64, 0x4127
TABLES = range(0x43C2, 0x43E2), range(0x4A80, 0x4B00)   # of the engine, in the middle of its code
STOP, STOP_SOUNDS = 0xF0, 0xF1
RATE = 48000


def length(op):
    """Of an instruction, in bytes."""
    if op in (0x01, 0x11, 0x21, 0x31, 0x08, 0xEA, 0xFA, 0xC3, 0xCD) or op & 0xE7 in (0xC2, 0xC4):
        return 3
    if op & 0xC7 in (0x06, 0xC6) or op in (0x18, 0x20, 0x28, 0x30, 0x38, 0xE0, 0xF0, 0xE8, 0xF8, 0xCB):
        return 2
    return 1


def outputs(code):
    """Where code at $4000 writes to the sound chip: {address: the register, or None if it
    is in c}. The bytes are read as instructions one after the other, because a hook on the
    second byte of an instruction would change it."""
    out, i = {}, 0
    while i < len(code) - 1:
        if code[i] == 0xE0 and 0x10 <= code[i + 1] <= 0x26:
            out[0x4000 + i] = code[i + 1]
        elif code[i] == 0xE2:
            out[0x4000 + i] = None
        i += length(code[i])
    return out


class Lab(Game):
    """`play` numbers into a quiet game: Link stands on the first screen."""

    def __init__(self, rom, in_game=True, **settings):
        super().__init__(rom)
        with open(rom, "rb") as f:
            self.rom = f.read()
        self.log, self.now, self.audio = [], -1, []
        if in_game:
            self.new_game()
        for name, value in settings.items():
            self.gb.memory[options.AT[name]] = value
        self.hooked = False

    def watch(self):
        """From now on `log` gets (tick, register, value)."""
        gb, self.hooked = self.gb, True

        def tick(_):
            self.now += 1
        gb.hook_register(ENGINE, UPDATE, tick, None)
        for bank, end in (ENGINE, 0xD20), (OURS, self.end_of_code()):
            for at, reg in outputs(self.rom[bank * 0x4000:][:end]).items():
                if bank != ENGINE or not any(at in t for t in TABLES):
                    gb.hook_register(bank, at, self.write, reg)

    def end_of_code(self):
        """The tables behind our code are no code: it ends with a jump to playSound."""
        code = self.rom[OURS * 0x4000:][:0x4000]
        end = code.find(b"\xF1\xC3\x74\x0C")
        return max(end, 0)

    def write(self, reg):
        r = self.gb.register_file
        # playSound runs before the update of its tick
        self.log.append((self.now, 0xFF00 | (r.C if reg is None else reg), r.A))

    def ask(self, number):
        m = self.gb.memory
        at = m[TAIL]
        m[QUEUE & 0xFF00 | at] = number
        m[TAIL] = (at + 1) & 0xAF

    def quiet(self):
        self.ask(STOP)
        self.ask(STOP_SOUNDS)
        self.gb.tick(30, False)

    def record(self, frames, sound=True):
        for _ in range(frames):
            self.gb.tick(1, False)
            if sound:
                self.audio.append(self.gb.sound.ndarray.copy())

    def save(self, path):
        import numpy as np
        data = np.concatenate(self.audio).astype(np.int16)
        with wave.open(path, "wb") as f:
            f.setnchannels(2)
            f.setsampwidth(2)
            f.setframerate(self.gb.sound.sample_rate)
            f.writeframes((np.clip(data * 256, -32768, 32767)).astype(np.int16).tobytes())


def main():
    rom, out, seconds, *rest = sys.argv[1:]
    settings = {k: int(v) for k, v in (a.split("=") for a in rest if "=" in a)}
    numbers = [int(a, 16) for a in rest if "=" not in a]
    lab = Lab(rom, **settings)
    for n in numbers:
        lab.quiet()
        lab.ask(n)
        lab.record(int(float(seconds) * 60 / len(numbers)))
    lab.save(out)
    lab.close()


if __name__ == "__main__":
    main()
