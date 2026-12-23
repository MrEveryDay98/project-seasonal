"""The NES game's music and sounds, read from the user's ROM.

This does what the game's sound driver does (bank 0, $9825) and notes for every frame
what each channel of the NES then plays. A song is a row of phrases; a phrase has a
header and one script of notes for all four channels. The first square leads: when its
notes end, the phrase ends for everyone, so the channels cannot drift apart.

What comes out is one entry per frame and channel, or None for silence:
squares (new note?, volume 0-15, period, duty), triangle (new note?, period),
noise (volume, period number, length in frames) in the frames where one starts.
"""
from collections import namedtuple

BANK = 0
PHRASES, ORDER_LEN = 0x8D60, 36               # numbers of headers, then the headers
TUNES0, TUNES1 = 0x985B, 0x9A55
SHAPE, TUNE_SHAPE = 0x9F92, 0x9B63            # volumes in the course of a note
PERIODS, LENGTHS = 0x9F00, 0x9FD1
NOISES = 0x9ED0                               # volumes, periods, lengths of the four drums
BOMB, SWORD, ARROW, FLAME, STAIRS = 0x9A3D, 0x9FB2, 0x9FBC, 0x9FC1, 0x9EF5
SAMPLES = 0x9BEA                              # addresses, lengths, rates
CPU = 1789773
NOISE_RATES = (4, 8, 16, 32, 64, 96, 128, 160, 202, 254, 380, 508, 762, 1016, 2034, 4068)
DMC_RATES = (428, 380, 340, 320, 286, 254, 226, 214, 190, 160, 142, 128, 106, 84, 72, 54)
LENGTH_COUNTS = (10, 254, 20, 2, 40, 4, 80, 6, 160, 8, 60, 10, 14, 12, 26, 14)
QUARTERS = 4                                  # clocks of the envelopes in a frame, as the driver sets them

# Which phrases, as places in the table; those from the second list on go round.
SONGS = {
    "title": ([], range(25, 35)),
    "overworld": ([8], range(9, 15)),
    "underworld": ([], range(15, 17)),
    "last level": ([], [5]),
    "ending": (range(17, 20), range(20, 25)),
    "item": ([3], []),
    "triforce": ([2], []),
    "ganon": ([1], []),
    "zelda": ([35], []),
}
TUNE0 = {"parry": 0, "harmed": 1, "magic": 2, "key": 3, "heart": 4, "bomb set": 5, "low hearts": 6}
TUNE1 = {"rupee": 0, "appears": 1, "secret": 2, "taken": 3, "flute": 4, "died": 5, "game over": 6, "dying": 7}
SAMPLE = {"beam": 0, "shout": 1, "door": 2, "hurt": 3, "roar 1": 4, "roar 2": 5, "roar 3": 6}

Header = namedtuple("Header", "lengths script triangle square0 noise shape short_triangle")
Frames = namedtuple("Frames", "square0 square1 triangle noise loop")    # loop: a frame or None


def square_hertz(period):
    return CPU / (16 * (period + 1))


def triangle_hertz(period):
    return CPU / (32 * (period + 1))


class Envelope:
    """Volume of a tone whose first byte leaves it to the chip."""

    def __init__(self):
        self.duty, self.level, self.wait, self.start = 0x90, 0, 0, False

    def frame(self):
        """The volume in the coming frame: that of the first clock in it, which a note
        that starts now already belongs to."""
        for i in range(QUARTERS):
            if self.start:
                self.start, self.level, self.wait = False, 15, self.duty & 15
            elif self.wait:
                self.wait -= 1
            else:
                self.wait, self.level = self.duty & 15, max(self.level - 1, 0)
            if i == 0:
                now = self.level
        return self.duty & 15 if self.duty & 16 else now


class Square:
    def __init__(self):
        self.envelope, self.period, self.new, self.left, self.out = Envelope(), 0, False, 0, []
        self.shape = self.vibrato = 0

    def start(self, period):
        self.period, self.new, self.envelope.start = period, True, True
        self.left = LENGTH_COUNTS[1] // 2     # frames until the length counter ends it

    def frame(self, period=None):
        volume = self.envelope.frame()
        self.left -= 1
        self.out.append((self.new, volume if self.left >= 0 else 0,
                         self.period if period is None else period, self.envelope.duty >> 6))
        self.new = False


def wobble(count, period):
    """The driver's vibrato: a step up or down for four frames each."""
    return period if count < 16 else period - 1 if count & 4 else period + 1


class Driver:
    def __init__(self, rom):
        self.rom = rom
        headers = rom.read(BANK, PHRASES, ORDER_LEN)
        if headers[:3] != bytes((0x7D, 0xB5, 0x6E)) or rom.word(BANK, PERIODS + 0x28) != 0x4001:
            raise ValueError("the music is not where it should be in this NES ROM")
        self.phrases = [self._header(n) for n in headers]
        self.lengths = rom.read(BANK, LENGTHS, 0x30)

    def _header(self, n):
        b = self.rom.read(BANK, PHRASES + n, 8)
        return Header(b[0], b[1] | b[2] << 8, b[3], b[4], b[5], b[6], b[7] >> 7)

    def period(self, note):
        """The notes are places in a table; the empty one is a rest."""
        high, low = self.rom.read(BANK, PERIODS + note, 2)
        return high << 8 | low if low else None

    def song(self, name):
        intro, loop = SONGS[name]
        title, drums = name == "title", name in ("title", "overworld", "ending")
        player = Player(self, title, drums)
        for n in intro:
            player.phrase(self.phrases[n])
        if not loop:
            return player.frames(None)
        starts = []
        for _ in range(3):                    # until a round begins like the one before
            starts.append(len(player.squares[1].out))
            for n in loop:
                player.phrase(self.phrases[n])
        for a, b in zip(starts, starts[1:]):
            if player.same(a, b):
                return player.frames(a, b)
        raise ValueError(f"no loop in the NES song: {name}")

    # --- short tunes ---

    def tune0(self, name):
        """A byte is a frame: a note, or a first byte for the channel and a note."""
        at, out = self.rom.read(BANK, TUNES0 + TUNE0[name], 1)[0], Square()
        out.envelope.duty = 0x90
        while (b := self.rom.read(BANK, TUNES0 + at, 1)[0]):
            at += 1
            if b & 0x80:
                out.envelope.duty, b = b, self.rom.read(BANK, TUNES0 + at, 1)[0]
                at += 1
            if (period := self.period(b)) is not None:
                out.start(period)
            out.frame()
        return out.out

    def tune1(self, name):
        script = self.rom.read(BANK, TUNES1, 0x100)
        shapes = self.rom.read(BANK, TUNE_SHAPE, 32)
        at, out, length = script[TUNE1[name]], Square(), 0
        while (b := script[at]):
            at += 1
            if b & 0x80:
                length, b = b & 0x7F, script[at]
                at += 1
            if (period := self.period(b)) is not None:
                out.start(period)
            out.envelope.duty, shape = 0x86, 31
            for count in range(length, 0, -1):
                period = None
                if name in ("flute", "dying"):
                    out.envelope.duty = shapes[shape]
                    shape = max(shape - 1, 0)
                    period = wobble(count, out.period)
                out.frame(period)
        return out.out

    # --- noise ---

    def effect(self, name):
        """[(volume, period number)] of every frame."""
        def table(at, n):
            return [(b >> 4, b & 15) for b in self.rom.read(BANK, at, n)[::-1]]
        if name == "sword":
            out = table(SWORD, 10)
        elif name == "arrow":
            out = table(ARROW, 5)
        elif name == "bomb":
            out = table(BOMB, 24)
        elif name == "flame":
            shape = self.rom.read(BANK, FLAME - 1, 17)
            out = [(shape[n >> 1] & 15, 14) for n in range(32, 0, -1)]
        elif name == "stairs":
            notes, out, step = self.rom.read(BANK, STAIRS, 6), [], 13
            for _ in range(56):
                step = step - 1 or 12
                out.append((notes[step - 1] >> 4, notes[step - 1] & 15) if step < 7 else (0, 0))
        return out[:-1]                       # the driver ends the sound in its last frame

    # --- samples ---

    def sample(self, name):
        """(points per second, the levels of a recorded sound)."""
        n = SAMPLE[name]
        start, length, rate = (self.rom.read(BANK, SAMPLES + 7 * i + n, 1)[0] for i in range(3))
        level, out = 0, []
        for b in self.rom.read(7, 0xC000 + 64 * start, 16 * length + 1):
            for i in range(8):
                step = 2 if b >> i & 1 else -2
                if 0 <= level + step <= 127:
                    level += step
                out.append(level)
        return CPU / DMC_RATES[rate & 15], out


class Player:
    """Plays phrases into lists of frames."""

    def __init__(self, driver, title, drums):
        self.driver, self.title, self.drums = driver, title, drums
        self.squares = Square(), Square()
        self.triangle, self.noise = [], []
        self.period, self.sounding, self.hold, self.new = 0, 0, False, False
        self.shapes = driver.rom.read(BANK, SHAPE, 33)

    def frames(self, loop, end=None):
        return Frames(self.squares[0].out[:end], self.squares[1].out[:end], self.triangle[:end],
                      self.noise[:end], loop)

    def same(self, a, b):
        """Does what follows b repeat what follows a?"""
        return all(line[a:b] == line[b:2 * b - a] for line in (
            self.squares[0].out, self.squares[1].out, self.triangle, self.noise))

    def length(self, b, header):
        return self.driver.lengths[header.lengths + (b & 7)]

    def phrase(self, header):
        script = self.driver.rom.read(BANK, header.script, 0x100)
        start = len(self.squares[1].out)
        end = self._square(self.squares[1], script, 0, header, None)
        if header.square0:
            self._square(self.squares[0], script, header.square0, header, end - start)
        else:
            for _ in range(end - start):
                self.squares[0].frame()
        self._triangle(script, header, end - start)
        self._noise(script, header, end - start)

    def _square(self, square, script, at, header, frames):
        """One voice for so many frames, or until its notes end."""
        length = left = 0
        while frames is None or frames:
            if not left:
                b = script[at]
                at += 1
                if not b and frames is None:
                    break
                if b & 0x80:
                    length, b = self.length(b, header), script[at]
                    at += 1
                left, square.vibrato = length, 0
                if (period := self.driver.period(b)) is None:
                    square.shape = 0
                else:
                    square.start(period)
                    square.shape = 32
            left -= 1
            square.vibrato += 1
            shape = self.shapes[square.shape]
            square.shape = max(square.shape - 1, 0)
            volume = shape >> 4 if header.shape < 0x80 or not shape & 15 else shape & 15
            square.envelope.duty = 0x90 | volume
            square.frame(wobble(square.vibrato, square.period) if self.title else None)
            if frames is not None:
                frames -= 1
        return len(square.out)

    def _triangle(self, script, header, frames):
        """`sounding`: frames the triangle still has; for ever while `hold`."""
        at, length, left, count = header.triangle, 0, 1, 0
        repeats = back = 0
        for _ in range(frames):
            left -= 1
            effects = True
            if not left:
                while True:
                    b = script[at]
                    at += 1
                    if b > 0xF0:
                        repeats, back = b - 0xF0, at
                    elif b == 0xF0:
                        repeats -= 1
                        if repeats:
                            at = back
                    else:
                        break
                if b & 0x80:
                    length, b = self.length(b, header), script[at]
                    at += 1
                if not b:                     # the end: silent for what is left of the phrase
                    self.sounding, self.hold, effects = 0, False, False
                    left = 0x100
                else:
                    if (period := self.driver.period(b)) is not None:
                        self.period, self.new, self.sounding = period, True, 8
                    left, count = length, 0
            if effects:
                count += 1
                self.hold = not header.short_triangle and self.sounding > 0
            on = self.hold or self.sounding > 0
            self.triangle.append((self.new, wobble(count, self.period)) if on else None)
            self.new = False
            if not self.hold and self.sounding:
                self.sounding -= 1

    def _noise(self, script, header, frames):
        at, left = header.noise, 1
        volumes, periods, lengths = (self.driver.rom.read(BANK, NOISES + 4 * i, 4) for i in range(3))
        for _ in range(frames):
            left -= 1
            drum = None
            if self.drums and not left:
                if not script[at]:            # drums go round until the phrase ends
                    at = header.noise
                b = script[at]
                at += 1
                left = self.driver.lengths[header.lengths + (b >> 6 | (b & 1) << 2)]
                n = (b & 0x3E) >> 4
                drum = volumes[n] & 15, periods[n] & 15, LENGTH_COUNTS[lengths[n] >> 3] / 2
            self.noise.append(drum)
