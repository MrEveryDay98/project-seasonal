"""Tracks of Link's Awakening. Its sound engine is another one than that of the Oracles, so
its songs are played here, one tick of 1/60 s after the other, and what would go into the
sound registers becomes a piece of voices.py. The notes, waveforms and tables are read
from the ROM; what is written down here is only how the engine goes about them.

A song has four channels, each a list of phrases. A phrase is a row of commands, and of
notes, which are offsets into a table of frequencies. The engine is there twice, in two
banks with different songs.
"""
import re
from collections import namedtuple

from . import voices
from .voices import Note, Pitch, Volume

BANKS = 0x1B, 0x1E
BANK_SIZE = 0x4000
SQUARE_1, SQUARE_2, WAVE, NOISE = range(4)
CHANNELS = {SQUARE_1: 0, SQUARE_2: 1, WAVE: 4, NOISE: 6}          # of the Oracles' engine
REST, DRUM = 0x01, 0xFF                       # instead of a note
QUIET = 0x08
MUTE, FULL, HALF, QUARTER = 0x00, 0x20, 0x40, 0x60                # NR32
VIBRATO_FROM, VIBRATO_TO = 0x19, 0x2D         # ticks after the start of the note
DIVE = 100                                    # by which a pitched drum falls in a tick
# After how many ticks the volume of the wave channel changes, for its two shapes
BOUNCE = {3: HALF, 5: QUARTER, 7: MUTE, 10: QUARTER, 13: MUTE}
SWELL = {3: QUARTER, 5: HALF, 6: FULL}
FADES_AT = 6                                  # ticks before the end of a note, if it wants that
LONGEST = 40000                               # ticks; no song is as long

# Where the code has the addresses of its tables: what is around them.
TABLES = dict(
    songs=rb"\x21(..)\xE6\x7F\xCD", notes=rb"\x21(..)\x09\x2A\x12\x1C\x7E\x12\xE1",
    noises=rb"\x21(..)\x09\x2A\x12\x1C\x7B\xFE\x4B", vibrato=rb"\xD6\x19\xCB\x27\x6F\x26\x00\x11(..)",
    envelopes=rb"\x06\x00\x21(..)\x09\x7E\xC1\xE2", drum=rb"\x3E\x01\xEA\x79\xD3\x21(..)")

class Channel:
    def __init__(self, number, phrases):
        self.number, self.phrases, self.at = number, phrases, None
        self.left, self.length = 1, 0
        self.sound = (0, 0, 0)                # what command 9D sets
        self.freq = self.now = 0              # of the note, and with its effects
        self.resting, self.age = False, 0
        self.repeats, self.back = 0, 0
        self.vibrato = 0                      # ticks since the start of the note
        self.dives = False
        self.shape, self.shape_age = None, 0
        self.cut = 0                          # when the second envelope starts

    def state(self):
        return tuple(v if not isinstance(v, dict) else len(v) for v in vars(self).values())


class Player:
    """One song of one bank. `tick` gives what happens to each channel: a dict that can have
    env, freq, duty (or wave) and start."""

    def __init__(self, rom, bank, index):
        self.data = rom[bank * BANK_SIZE:(bank + 1) * BANK_SIZE]
        self.table = {}
        for name, pattern in TABLES.items():
            found = re.search(pattern, self.data, re.S)
            if not found:
                raise ValueError("this is not the sound engine of Link's Awakening DX 1.2")
            self.table[name] = int.from_bytes(found[1], "little")
        head = self.word(self.table["songs"] + 2 * (index - 1))
        self.transpose, self.speed = self.byte(head), self.word(head + 1)
        self.channels, self.done = [], False
        for n in range(4):
            phrases = self.word(head + 3 + 2 * n)
            channel = Channel(n, phrases)
            if phrases >> 8:
                channel.at = self.word(phrases)
                self.channels.append(channel)

    def byte(self, at):
        return self.data[at - 0x4000]

    def word(self, at):
        return self.byte(at) | self.byte(at + 1) << 8

    def tick(self):
        self.out = {n: {} for n in range(4)}
        for c in self.channels:
            c.left -= 1
            if c.left:
                self.effects(c)
            else:
                self.commands(c)
            if self.done:
                return {n: {} for n in range(4)}
        for c in self.channels:
            c.age += 1
        return self.out

    # --- commands

    def next(self, c):
        value = self.byte(c.at)
        c.at += 1
        return value

    def commands(self, c):
        while True:
            op = self.next(c)
            if op == 0x00:
                if not self.next_phrase(c):
                    return
            elif op == 0x9D:
                c.sound = self.next(c), self.next(c), self.next(c)
            elif op == 0x9E:
                self.speed = self.next(c) | self.next(c) << 8
            elif op == 0x9F:
                self.transpose = self.next(c)
            elif op == 0x9B:
                c.repeats = self.next(c)
                c.back = c.at
            elif op == 0x9C:
                c.repeats -= 1
                if c.repeats:
                    c.at = c.back
            elif op in (0x99, 0x94):
                c.shape = BOUNCE if op == 0x99 else SWELL
            elif op == 0x9A:
                c.shape = None
            elif op in (0x97, 0x98):
                c.dives = op == 0x97
            elif op in (0x95, 0x96):
                pass                          # whether sound effects may take the channel
            elif op & 0xF0 == 0xA0:
                c.length = self.byte(self.speed + (op & 15))
                if c.sound[1] & 0xF0:
                    part = c.sound[1] >> 5    # 1: three quarters of the note, 2: one, 4: half
                    half = c.length >> 1
                    c.cut = (half if part & 4 else half >> 1 if part & 2 else half + (half >> 1)) or 2
                return self.note(c, self.next(c))
            else:
                return self.note(c, op)

    def next_phrase(self, c):
        c.phrases += 2
        while True:
            to = self.word(c.phrases)
            if to >> 8 == 0:
                self.done = True              # one channel ends the song
                return False
            if to >> 8 != 0xFF:
                c.at = to
                return True
            c.phrases = self.word(c.phrases + 2)

    # --- notes

    def note(self, c, note):
        c.left, c.age = c.length, 0
        if c.number == NOISE:
            if note == DRUM:
                self.noise(self.table["drum"] + 5, registers=True)
            else:
                self.noise(self.table["noises"] + note)
            return
        c.vibrato = c.shape_age = 0
        c.resting = note == REST
        if not c.resting:
            c.freq = self.word(self.table["notes"] + (note + self.signed(self.transpose))) & 0xFFF
        c.now = c.freq
        env, _, duty = c.sound
        if c.number == WAVE:
            self.out[WAVE] = dict(start=True, env=MUTE if c.resting else duty & 0x60, freq=c.freq,
                                  wave=c.sound[0] | c.sound[1] << 8)
        else:
            self.out[c.number] = dict(start=True, env=QUIET if c.resting else env, freq=c.freq, duty=duty >> 6)

    @staticmethod
    def signed(v):
        return v - 256 if v & 0x80 else v

    def noise(self, at, registers=False):
        """Five bytes: envelope, unused, length, frequency, start. The drum is there in the
        order of the registers, and in two halves, but the engine for sound effects starts
        the second one before the first can be heard."""
        if registers:
            length, env, freq, start = (self.byte(at + i) for i in range(4))
        else:
            env, _, length, freq, start = (self.byte(at + i) for i in range(5))
        self.out[NOISE] = dict(start=True, env=env, freq=freq,
                               duty=64 - (length & 63) if start & 0x40 else 0)

    # --- while a note sounds

    def effects(self, c):
        out = self.out[c.number]
        if c.number == WAVE and c.sound[2] & 0x80 and c.left == FADES_AT:
            out["env"] = HALF
        if c.resting:
            return
        if c.number != NOISE:
            self.bend(c, out)
        self.second_envelopes()

    def bend(self, c, out):
        kind = c.sound[2] & 15
        if kind == 1:
            c.vibrato += 1
            if c.vibrato == VIBRATO_TO:
                c.vibrato = VIBRATO_FROM
            if c.vibrato >= VIBRATO_FROM:
                at = self.table["vibrato"] + 2 * (c.vibrato - VIBRATO_FROM)
                self.pitch(c, out, c.freq + self.signed(self.byte(at + 1)))
        elif kind:
            self.pitch(c, out, c.freq - 1)
        if c.dives:
            self.pitch(c, out, c.now - DIVE)
        elif c.number == WAVE and c.shape:
            c.shape_age += 1
            if c.shape_age in c.shape:
                out["env"] = c.shape[c.shape_age]

    @staticmethod
    def pitch(c, out, freq):
        c.now = out["freq"] = freq & 0xFFF

    def second_envelopes(self):
        """After a part of the note the squares can start again with another envelope."""
        for c in self.channels[:2]:
            if c.number <= SQUARE_2 and not c.resting and c.sound[1] and c.age == c.cut and c.left:
                env = self.byte(self.table["envelopes"] + (c.sound[1] & 15) - 1)
                self.out[c.number].update(start=True, env=env)


Voice = namedtuple("Voice", "channel events length loop")


def play(rom, bank, index, most=LONGEST):
    """{channel: (ticks, where they start to repeat or None)}. The channels of some songs go
    round in different times, so each is followed until it has been in the same state before."""
    player, ticks, seen, found = Player(rom, bank, index), [], {}, {}
    while len(ticks) < most:
        for c in player.channels:
            state = c.number, player.transpose, player.speed, c.state()
            if c.number not in found and state in seen:
                found[c.number] = len(ticks), seen[state]
            seen.setdefault(state, len(ticks))
        if len(found) == len(player.channels):
            break
        tick = player.tick()
        if player.done:
            break
        ticks.append(tick)
    else:
        raise ValueError(f"song {bank:02x}:{index} does not come round")
    ends = {c.number: found.get(c.number, (len(ticks), None)) for c in player.channels}
    if player.done:                           # it ends for all at once
        ends = {n: (len(ticks), None) for n in ends}
    return {n: ([t[n] for t in ticks[:end]], loop) for n, (end, loop) in ends.items()}


def _events(channel, ticks, waveform):
    out = []
    env, freq, tone = QUIET, 1024, 0
    for at, t in enumerate(ticks):
        env, freq = t.get("env", env), t.get("freq", freq)
        tone = t.get("duty", tone) if channel != WAVE else waveform(t["wave"]) if "wave" in t else tone
        silent = not (env & 0x60 if channel == WAVE else env & 0xF8)
        if t.get("start"):
            if silent:
                out.append(Volume(at, MUTE if channel == WAVE else QUIET))
            else:
                out.append(Note(at, env, freq & (0xFF if channel == NOISE else 0x7FF), tone))
        elif "env" in t:
            out.append(Volume(at, env))
        elif "freq" in t:
            out.append(Pitch(at, freq & 0x7FF))
    return voices.merge(out) if channel != WAVE else out


def _begin(played):
    """A song that is played once, from its first tone on: the ending waits for its pictures."""
    if any(loop is not None for _, loop in played.values()):
        return played
    first = min(at for ticks, _ in played.values() for at, t in enumerate(ticks)
                if t.get("start") and t["env"] & 0xF0)
    return {n: (ticks[first:], None) for n, (ticks, _) in played.items()}


def song(rom, bank, index, waveform):
    """[Voice]. `waveform(16 bytes)` gives the number under which our engine knows them."""
    data = rom[bank * BANK_SIZE:(bank + 1) * BANK_SIZE]
    return [Voice(CHANNELS[n], _events(n, ticks, lambda at: waveform(data[at - 0x4000:at - 0x3FF0])),
                  len(ticks), loop)
            for n, (ticks, loop) in _begin(play(rom, bank, index)).items()]
