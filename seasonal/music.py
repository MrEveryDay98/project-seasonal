"""Which music and which sounds the settings choose.

SONGS and SOUNDS say what each number of Seasons becomes. A number they leave out keeps
Seasons' own piece. Everything is read from the user's ROMs and put into banks $64-$71;
soundcode.py plays it and looks up the numbers there.

The screen that changes the settings calls `refresh` (bank soundcode.BANK, in what
install() returns) after a change: the music that is playing then starts again, if the
setting makes it another piece. A new setting of the sounds needs nothing.
"""
from . import agesmusic, nesmusic, nessound, soundcode
from .options import SETTINGS
from .soundcode import KEEP, LAST_FANFARE, MUSIC_NUMBERS, NUMBERS
from .voices import Banks

BANKS = range(soundcode.BANK + 1, 0x72)
SEASONS, NES, AGES, AWAKENING = range(4)

# The numbers of Seasons that the game plays, by what they are for.
OVERWORLD, GAME_OVER, CAVE, FANFARE, FILE_SELECT, CREDITS, BOSS, CELLAR, GANON, SAVED, STORY, TITLE = (
    0x03, 0x09, 0x0F, 0x10, 0x11, 0x2A, 0x2E, 0x2F, 0x34, 0x38, 0x3F, 0x01)
LEVELS = {1: 0x13, 2: 0x14, 3: 0x15, 4: 0x16, 5: 0x17, 6: 0x18, 7: 0x19, 8: 0x1A, 9: 0x1C}

NES_SONGS = {
    TITLE: "title", STORY: "title", FILE_SELECT: "title",
    OVERWORLD: "overworld",
    CAVE: "silence",                          # as on the NES
    **{number: "underworld" for level, number in LEVELS.items() if level < 9},
    LEVELS[9]: "last level",
    CELLAR: "underworld",
    BOSS: KEEP, GANON: KEEP,                  # the level's music plays on
    SAVED: "zelda", CREDITS: "ending", GAME_OVER: "game over",
}

# Only what Seasons lacks: the title, the story, Ganon and the ending are the same in both.
AGES_TRACKS = {
    OVERWORLD: 0x04,                          # the overworld of the past
    CAVE: 0x26, CELLAR: 0x12,                 # a Tokay's house, the way to the Maku Tree
    FILE_SELECT: 0x08,                        # Nayru's song
    **{number: 0x12 + level for level, number in LEVELS.items() if level < 9},
    LEVELS[9]: 0x28,                          # the Black Tower
    BOSS: 0x35,                               # Ralph
}

# number: a song, or one of the driver's sounds
NES_SOUNDS = {
    FANFARE: "triforce", LAST_FANFARE: "ganon",
    0x4C: "item", 0xAB: "item",               # an item is held up
    0x4D: "secret", 0x5B: "secret",
    0x4E: "harmed", 0x50: "parry",
    0x52: "bomb set", 0x6F: "bomb", 0x79: "bomb",
    0x56: "rupee", 0x84: "rupee",             # moving a cursor
    0x61: "rupee", 0x57: "heart", 0x8C: "heart", 0x5E: "taken", 0x8B: "taken", 0x77: "appears",
    0x5D: "beam", 0x5F: "hurt", 0x60: "low hearts", 0x64: "dying",
    0x63: "shout", 0x67: "shout", 0x94: "shout",
    0x66: "heart", 0x89: "heart",             # letters
    0x6E: "stairs", 0x70: "door", 0x72: "flame", 0x73: "died",
    0x74: "sword", 0x75: "sword", 0x78: "arrow",
    0x7C: "roar 1", 0x7F: "roar 2",
    0x9D: "flute", 0x9E: "flute", 0x9F: "flute",
    0xA4: "magic", 0xBA: "magic", 0xBB: "magic",
}
LOW, HIGH = 0, 15


class Library:
    """Collects pieces and where their voices are."""

    def __init__(self):
        self.banks = Banks(BANKS)
        self.heads, self.at = [], {}          # what soundcode's `play` reads for each piece

    def head(self, kind, voices):
        """`voices`: [(channel, importance, bank, address)]. Returns the number of the piece."""
        data = bytes([kind]) + b"".join(
            bytes([importance << 4 | channel, bank]) + at.to_bytes(2, "little")
            for channel, importance, bank, at in voices) + b"\xFF"
        if data not in self.heads:
            self.heads.append(data)
        return self.heads.index(data) + 1

    def add(self, name, piece, music, importance=0):
        """A piece of voices.py; `name` finds it again if it is wanted with another importance."""
        if name not in self.at:
            self.at[name] = [(channel, *self.banks.voice(channel, events, piece.length, piece.loop))
                             for channel, events in piece.voices.items()]
        kind = 0 if not music else 1 if piece.loop is None else 2
        return self.head(kind, [(c, importance, bank, at) for c, bank, at in self.at[name]])

    def table(self, at):
        out = b""
        for head in self.heads:
            out += (at + 2 * len(self.heads) + sum(map(len, self.heads[:len(out) // 2]))).to_bytes(2, "little")
        return out + b"".join(self.heads)


def _importance(gb, number):
    """How important Seasons thinks a sound is: a less important one cannot interrupt it."""
    at = int.from_bytes(gb.read(soundcode.ENGINE, POINTERS + 3 * number + 1, 2), "little")
    return gb.read(soundcode.ENGINE, at, 1)[0] >> 4


POINTERS = 0x57CF                             # bank $39: for each number a bank and a list of channels


def _nes(gb, rom, library):
    driver, waveform = nessound.Driver(rom), 0
    made = {}

    def piece(name):
        if name not in made:
            made[name] = _nes_piece(driver, name, waveform)
        return made[name]
    songs, sounds = {}, {}
    for number, name in NES_SONGS.items():
        songs[number] = KEEP if name == KEEP else library.add(("nes", name), piece(name), True)
    for number, name in NES_SOUNDS.items():
        music = number < MUSIC_NUMBERS or number == LAST_FANFARE
        sounds[number] = library.add(("nes sound", name, music), nesmusic.song(driver, name, waveform)
                                     if music else piece(name), music, 0 if music else _importance(gb, number))
    return songs, sounds


def _ages(path, library):
    with open(path, "rb") as f:
        engine = agesmusic.Engine(f.read())
    out = {}
    for number, track in AGES_TRACKS.items():
        voices = [(channel, 0, bank, at) for channel, _, bank, at
                  in agesmusic.copy(library.banks, engine.track(track))]
        out[number] = library.head(2, voices)
    return out


def _nes_piece(driver, name, waveform):
    if name == "silence":
        return nesmusic.silence()
    if name == "game over":
        frames = driver.tune1(name)
        piece = nesmusic.tune(frames, 1, 0)
        return piece._replace(voices={0: [], 4: [], 6: [], **piece.voices})
    if name == "item":
        return nesmusic.song(driver, name, waveform, nesmusic.SOUND_CHANNELS)
    if name in nessound.SONGS:
        return nesmusic.song(driver, name, waveform)
    if name in nessound.TUNE0:
        return nesmusic.tune(driver.tune0(name), 2)
    if name in nessound.TUNE1:
        return nesmusic.tune(driver.tune1(name), 3)
    if name in nessound.SAMPLE:
        return nesmusic.sample(driver, name)
    return nesmusic.noises(driver.effect(name))


def install(gb, rom, ages=None, awakening=None):
    """`rom` is the NES ROM; `ages` and `awakening` are paths or None. Returns the labels of
    soundcode.py and the values that the music setting can have."""
    library, waveforms = Library(), [nesmusic.TRIANGLE]
    songs = {}
    songs[NES], sounds = _nes(gb, rom, library)
    last_piece = sounds.pop(LAST_FANFARE)
    if ages:
        songs[AGES] = _ages(ages, library)

    def table(numbers, size):
        return bytes(numbers.get(n, 0) for n in range(size))
    tables = dict(
        songs=b"".join(table(songs.get(s, {}), MUSIC_NUMBERS) for s in range(NES, len(SETTINGS["music"]))),
        sounds=table(sounds, NUMBERS), waveforms=b"".join(waveforms), pieces=library.table)
    code, labels = soundcode.code(last_piece, tables)
    gb.write(soundcode.BANK, soundcode.CODE, code)
    for bank, data in library.banks.banks.items():
        if data:
            gb.write(bank, 0x4000, bytes(data))
    soundcode.patch(gb, labels)
    return labels, [SEASONS, *songs]
