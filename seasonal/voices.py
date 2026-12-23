"""Music and sounds as events, and as the bytes that our addition to the sound engine plays.

A voice is a list of events for one of the engine's channels, each at a frame:

    Note(at, env, freq, duty)     start a tone. `env` is volume and envelope as in NR12
    Volume(at, env)               the same tone with another volume
    Pitch(at, freq)               another pitch, without starting the tone again

For the wave channel `env` is the volume code as in NR32 and `duty` the waveform: a number
in the table of waveforms, or the 16 bytes themselves. For noise `freq` is NR43 and `duty`
the length in 1/256 s, 0 for no end. See soundcode.py for what the bytes mean.
"""
from collections import namedtuple

Note = namedtuple("Note", "at env freq duty")
Volume = namedtuple("Volume", "at env")
Pitch = namedtuple("Pitch", "at freq")
Piece = namedtuple("Piece", "voices length loop")      # voices: {channel: events}; loop: a frame or None

SILENT = 0x08                                 # volume 0, and the converter stays on: no click
WAIT, VOLUME, PITCH, NOTE = 0x00, 0x40, 0x80, 0xC0
COMMAND, GOTO, END = 0xF1, 0xFE, 0xFF         # of the engine
NOTE_CLOCK, WAVE_CLOCK, NOISE_CLOCK, STEP_RATE = 131072, 65536, 524288, 64
FRAME_RATE = 59.73


def is_wave(channel):
    return channel in (4, 5)


def is_noise(channel):
    return channel >= 6


# --- pitch -------------------------------------------------------------------------

def square_freq(hertz):
    """NR13 and NR14 for a tone; the lowest is 64 Hz."""
    return min(max(round(2048 - NOTE_CLOCK / hertz), 0), 2047)


def wave_freq(hertz):
    return min(max(round(2048 - WAVE_CLOCK / hertz), 0), 2047)


def noise_freq(rate, short=False):
    """NR43 whose noise changes at the rate nearest to this one."""
    best = min(((abs(NOISE_CLOCK / (r or 0.5) / 2 ** (s + 1) / rate - 1), s << 4 | r)
                for s in range(14) for r in range(8)))
    return best[1] | short << 3


# --- volume ------------------------------------------------------------------------

def envelope(env, frames):
    """The volumes that NR12 gives in the frames after the start of a tone."""
    volume, pace, out = env >> 4, env & 7, []
    for f in range(frames):
        # a step can come up to one clock early, so count from half a clock on
        steps = int((f + 0.5) * STEP_RATE / FRAME_RATE / pace + 0.5 / pace) if pace else 0
        out.append(min(volume + steps, 15) if env & 8 else max(volume - steps, 0))
    return out


ALL = [v << 4 | up << 3 | pace for v in range(16) for up in (0, 1) for pace in range(8)
       if not (pace == 0 and up) and not (up and v == 15) and not (v == 0 and not up)]
CURVES = {}


def fit(volumes, tolerance=0.75):
    """[(frame, NR12)] so that the volume stays within `tolerance` of the wanted one. The
    chip's own envelope does as much as it can, since starting a tone again is audible."""
    if not CURVES:
        CURVES.update((env, envelope(env, 256)) for env in ALL)
    out, at = [], 0
    while at < len(volumes):
        if volumes[at] < 0.5:
            best, run = SILENT, 0
            while at + run < len(volumes) and volumes[at + run] < 0.5:
                run += 1
        else:
            best, run, error = None, 0, 0
            for env, curve in CURVES.items():
                if abs((env >> 4) - volumes[at]) > tolerance:
                    continue
                n = total = 0
                for want, have in zip(volumes[at:at + 256], curve):
                    if abs(want - have) > tolerance:
                        break
                    n += 1
                    total += (want - have) ** 2
                if best is None or n > run or n == run and total < error:
                    best, run, error = env, n, total
        out.append((at, best))
        at += run
    return out


# --- from frames to events ---------------------------------------------------------

def square_events(frames):
    """`frames`: for each frame (is it a new note, volume 0 to 15, frequency, duty)."""
    out, starts = [], [i for i, f in enumerate(frames) if f[0] or i == 0]
    for start, end in zip(starts, starts[1:] + [len(frames)]):
        changes = dict(fit([f[1] for f in frames[start:end]]))
        for i, (_, _, freq, duty) in enumerate(frames[start:end]):
            at, before = start + i, frames[start + i - 1] if i else None
            if i in changes:
                if i and before[2:] == (freq, duty):
                    out.append(Volume(at, changes[i]))
                else:
                    out.append(Note(at, changes[i], freq, duty))
            elif before[3] != duty:
                raise ValueError("a tone changes its duty while it sounds")
            elif before[2] != freq:
                out.append(Pitch(at, freq))
    return out


def merge(events):
    """Without what changes nothing: silence that goes on, the same volume again."""
    out, silent = [], False
    for e in events:
        if silent and (isinstance(e, Pitch) or getattr(e, "env", None) == SILENT):
            continue
        silent = getattr(e, "env", None) == SILENT
        out.append(e)
    return out


# --- from events to bytes ----------------------------------------------------------

def _length(op, frames):
    """The first byte of an event that lasts so many frames, and the waits after it."""
    first, rest = min(frames, 63), max(frames - 63, 0)
    waits = b""
    while rest:
        n = min(rest, 255)
        waits += bytes([COMMAND, WAIT, n])
        rest -= n
    return op | first, waits


def _event(channel, event, frames):
    op = {Note: NOTE, Volume: VOLUME, Pitch: PITCH}[type(event)]
    first, waits = _length(op, frames)
    data = [COMMAND, first]
    if op == PITCH:
        data += event.freq.to_bytes(2, "little")
    elif is_noise(channel):
        data += [event.env] + ([event.freq, event.duty] if op == NOTE else [])
    elif is_wave(channel):
        inline = op == NOTE and isinstance(event.duty, bytes)
        data.append(event.env | (0x80 if inline else event.duty if op == NOTE else 0))
        if op == NOTE:
            data += event.freq.to_bytes(2, "little") + (event.duty if inline else b"")
    else:
        data.append(event.env)
        if op == NOTE:
            data += (event.freq | event.duty << 14).to_bytes(2, "little")
    return bytes(data) + waits


def encode(channel, events, length, loop):
    """The bytes of one voice, and where in them it goes on after the end (None: it ends)."""
    if not events or events[0].at:
        events = [Volume(0, 0 if is_wave(channel) else SILENT)] + list(events)
    out, back = bytearray([COMMAND, 0, 0]), None           # the set-up
    ends = [e.at for e in events[1:]] + [length]
    for event, end in zip(events, ends):
        if end <= event.at:
            raise ValueError("two events in one frame")
        if loop is not None and event.at <= loop < end:
            if event.at < loop:
                out += _event(channel, event, loop - event.at)
                back = len(out)
                wait = _length(WAIT, end - loop)
                out += bytes([COMMAND, wait[0]]) + wait[1]
                continue
            back = len(out)
        out += _event(channel, event, end - event.at)
    return bytes(out), back


class Banks:
    """Puts data into a row of banks, each piece where there is room."""

    def __init__(self, banks):
        self.banks = {b: bytearray() for b in banks}

    def add(self, size, make):
        """`make(address)` gives the bytes; returns (bank, address)."""
        for bank, data in self.banks.items():
            if len(data) + size <= 0x4000:
                at = 0x4000 + len(data)
                made = make(at)
                if len(made) != size:
                    raise ValueError("data changed its size")
                data += made
                return bank, at
        raise ValueError("the music does not fit")

    def voice(self, channel, events, length, loop):
        code, back = encode(channel, events, length, loop)
        if back is None:
            return self.add(len(code) + 1, lambda at: code + bytes([END]))
        return self.add(len(code) + 3, lambda at: code + bytes([GOTO]) + (at + back).to_bytes(2, "little"))
