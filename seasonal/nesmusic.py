"""The NES game's music and sounds for the Game Boy's channels: pieces of voices.py.

Squares go to squares and the triangle to the wave channel, whose waveform can be the NES
triangle step for step. Pitches are matched to a period of the chip, volumes to the
nearest envelope. The NES mixes its channels unevenly: its triangle, which knows no
volume, is as strong as a square of 23 steps. LOUD is a compromise between that balance
and the full range of the wave channel.
"""
from . import nessound, voices
from .voices import Note, Piece, Pitch, Volume

LOUD = 0.78                                   # steps of volume here for one of the NES squares
LOUD_NOISE = LOUD * 1.1
LOUD_SOUND = 0.9                              # sound effects stand out a little
_STEPS = [1 + round((15 - i) * 13 / 15) if i < 16 else 1 + round((i - 16) * 13 / 15) for i in range(32)]
TRIANGLE = bytes(a << 4 | b for a, b in zip(_STEPS[::2], _STEPS[1::2]))   # a bit less than all it can
FULL = 0x20                                   # NR32
MUSIC_CHANNELS = 0, 1, 4, 6                   # square 1, square 2, wave, noise
SOUND_CHANNELS = 2, 3, 5, 7
NOISE_CLOCKS = 256 / 60.1                     # of a noise's length in a frame


def _squares(frames, loud):
    out, freq = [], 1024
    for new, volume, period, duty in frames:
        if volume:                            # a silent channel has any pitch
            freq = voices.square_freq(nessound.square_hertz(period))
        out.append((new, volume * loud, freq, duty))
    return voices.merge(voices.square_events(out))


def _triangle(frames, waveform):
    """Notes run into one another, as on the NES, where nothing starts the wave again."""
    out, before = [], None
    for at, frame in enumerate(frames):
        freq = None if frame is None else voices.wave_freq(nessound.triangle_hertz(frame[1]))
        if freq == before:
            continue
        if freq is None:
            out.append(Volume(at, 0))
        elif before is None:
            out.append(Note(at, FULL, freq, waveform))
        else:
            out.append(Pitch(at, freq))
        before = freq
    return out


def noise_freq(period):
    return voices.noise_freq(nessound.CPU / nessound.NOISE_RATES[period])


def _drums(frames, loud):
    return [Note(at, min(round(d[0] * loud), 15) << 4 or voices.SILENT, noise_freq(d[1]),
                 min(round(d[2] * NOISE_CLOCKS), 63))
            for at, d in enumerate(frames) if d]


def song(driver, name, waveform, channels=MUSIC_CHANNELS):
    s = driver.song(name)
    parts = (_squares(s.square0, LOUD), _squares(s.square1, LOUD),
             _triangle(s.triangle, waveform), _drums(s.noise, LOUD_NOISE))
    return Piece(dict(zip(channels, parts)), len(s.square1), s.loop)


def silence(channels=MUSIC_CHANNELS):
    return Piece({c: [] for c in channels}, 1, None)


# --- sounds ------------------------------------------------------------------------

def tune(frames, channel, loop=None):
    return Piece({channel: _squares(frames, LOUD_SOUND)}, len(frames), loop)


def noises(frames, channel=7):
    """[(volume, period number)] of every frame."""
    out, starts = [], [i for i, f in enumerate(frames) if not i or f[1] != frames[i - 1][1]]
    for start, end in zip(starts, starts[1:] + [len(frames)]):
        freq = noise_freq(frames[start][1])
        for at, env in voices.fit([f[0] for f in frames[start:end]]):
            out.append(Note(start + at, env, freq, 0))
    return Piece({channel: voices.merge(out)}, len(frames), None)


WORK_RATE = 8000                              # samples are looked at with so many points a second
POINTS = 32                                   # of a waveform
CUTS = range(18, 73)                          # how many points of a sample one waveform takes


def _resample(x, rate):
    """Averages, so that nothing folds back."""
    out, step = [], rate / WORK_RATE
    for i in range(int(len(x) / step)):
        a, b = int(i * step), max(int((i + 1) * step), int(i * step) + 1)
        out.append(sum(x[a:b]) / (b - a))
    return out


def _cut(x, at):
    """The length of the piece from x[at] on that repeats itself best."""
    def likeness(n):
        a, b = x[at:at + n], x[at + n:at + 2 * n]
        a = a[:len(b)]
        if len(b) < n // 2:
            return -1
        ab, aa, bb = (sum(p * q for p, q in zip(*pair)) for pair in ((a, b), (a, a), (b, b)))
        return ab / (aa * bb) ** 0.5 if aa and bb else -1
    return max(CUTS, key=likeness)


def sample(driver, name, channel=5):
    """The Game Boy has no recorded sounds. In every frame the wave channel gets a new
    waveform instead: a few thousandths of a second out of the recording, repeated until
    the next frame. The ear hears the roar in how they change."""
    rate, x = driver.sample(name)
    x = _resample(x, rate)
    mean, smooth = x[0], []
    for v in x:                               # without the slow drift of the converter
        mean += (v - mean) * 0.03
        smooth.append(v - mean)
    frames = max(int(len(x) * voices.FRAME_RATE / WORK_RATE), 1)
    cuts = []
    for f in range(frames):
        at = int(f * WORK_RATE / voices.FRAME_RATE)
        n = _cut(smooth, at)
        piece = [smooth[min(at + i * n // POINTS, len(smooth) - 1)] for i in range(POINTS)]
        middle = sum(piece) / POINTS
        piece = [v - middle for v in piece]
        cuts.append((n, piece, (sum(v * v for v in piece) / POINTS) ** 0.5))
    strong = max(c[2] for c in cuts)
    out = []
    for f, (n, piece, _) in enumerate(cuts):
        levels = [min(max(round(7.5 + v / strong * 6), 0), 15) for v in piece]
        wave = bytes(levels[i] << 4 | levels[i + 1] for i in range(0, POINTS, 2))
        out.append(Note(f, FULL, voices.wave_freq(WORK_RATE / n), wave))
    return Piece({channel: out}, frames, None)
