"""Check the music and the sounds of the settings by what the built ROM writes to its
sound chip: python tools/check_sound.py NES ROM (needs `pip install py65`)

The NES pieces are compared, frame by frame, with the NES game's own driver, run in a
6502 emulator. ROM has to be built from the same NES ROM; which settings it has does not
matter.
"""
import math
import sys

import gb_apu
import nes_apu
from playtest import QUEST
from soundlab import STOP_SOUNDS, Lab, options
from seasonal import crash, music, nesmusic, nessound, quests, soundcode
from seasonal.nesrom import NesRom

HZ = 1789773
# number: (what it is, the driver's request, frames)
SONGS = {
    music.OVERWORLD: ("overworld", (nes_apu.SONG, 0x01), 2304 + 700),      # past the loop
    music.LEVELS[1]: ("underworld", (nes_apu.SONG, 0x40), 1500),
    music.LEVELS[9]: ("last level", (nes_apu.SONG, 0x20), 1344 + 300),
    music.TITLE: ("title", (nes_apu.SONG, 0x80), 1500),
    music.CREDITS: ("ending", (nes_apu.SONG, 0x10), 1500),
    music.SAVED: ("zelda", (nes_apu.SONG, 0x06), 280),
    music.FANFARE: ("triforce", (nes_apu.SONG, 0x04), 440),
    music.LAST_FANFARE: ("ganon", (nes_apu.SONG, 0x02), 185),
    0x4C: ("item", (nes_apu.SONG, 0x08), 84),
}
HIT = 0x4E
failed = 0

BANK = 0x4000

def check(what, ok):
    global failed
    failed += not ok
    print("ok   " if ok else "WRONG", what)


def played(lab, number, frames, in_level=None):
    """What the chip plays from the tick on in which `number` starts."""
    lab.quiet()
    if in_level is not None:
        lab.gb.memory[0xCC62] = in_level
    lab.log.clear()
    first = lab.now + 1
    lab.ask(number)
    lab.record(frames + 10, False)
    return gb_apu.replay(lab.log, first, first + frames - 1)


def cents(a, b):
    return abs(1200 * math.log2(a / b))


def compare(ours, theirs, loud, channels=(0, 1, 2)):
    """Frames where one is silent and the other is not, the worst pitch in cents, the worst
    volume in steps, and frames whose drums are not the same."""
    silent, pitch, volume, drums = 0, 0, 0, 0
    for (state, started), (levels, periods, begun, _) in zip(ours, theirs):
        for c in channels:
            level, (have, hertz, _) = levels[c], state[c]
            if (level > 0.5) != (have > 0):
                silent += 1
            elif have:
                pitch = max(pitch, cents(hertz, HZ / ((32 if c == 2 else 16) * (periods[c] + 1))))
                if c < 2:
                    volume = max(volume, abs(have / loud - level))
        drums += (3 in begun and levels[3] > 0) != (3 in started and state[3][0] > 0)
    return silent, pitch, volume, drums


def songs(nes, lab):
    for number, (name, request, frames) in SONGS.items():
        got = compare(played(lab, number, frames), nes_apu.run(nes, frames, {0: [request]}), nesmusic.LOUD)
        check(f"{name}: {frames} frames, {got[0]} of them out of step, pitch within {got[1]:.1f} cents, "
              f"volume within {got[2]:.1f} steps, {got[3]} drums wrong",
              got[0] == got[3] == 0 and got[1] < 10 and got[2] < 1.3)


def sounds(nes, lab):
    """The tunes of the squares; the others are not the same kind of sound here."""
    where = [(nes_apu.TUNE0, nessound.TUNE0), (nes_apu.TUNE1, nessound.TUNE1)]
    driver, seen = nessound.Driver(nes), set()
    for number, name in music.NES_SOUNDS.items():
        for register, names in where:
            if name not in names or name in seen:
                continue
            seen.add(name)
            tune = driver.tune0(name) if register == nes_apu.TUNE0 else driver.tune1(name)
            frames = min(len(tune), 300) - 1
            channel = 1 if register == nes_apu.TUNE1 else 0
            got = compare(played(lab, number, frames),
                          nes_apu.run(nes, frames, {0: [(register, 1 << names[name])]}),
                          nesmusic.LOUD_SOUND, (channel,))
            check(f"{number:02x} {name}: {got[0]} of {frames} frames out of step, pitch within {got[1]:.1f} "
                  f"cents, volume within {got[2]:.1f} steps", got[0] <= 1 and got[1] < 12 and got[2] < 1.3)


def behaviour(lab):
    m = lab.gb.memory

    def places():
        return [m[a] for a in range(0xFFDA, 0xFFE0)], m[soundcode.PIECE]

    def goes_on(first, then, frames=200):
        """Whether what `first` plays is not disturbed by `then`."""
        lab.quiet()
        m[0xCC62] = first
        lab.ask(first)
        lab.gb.tick(frames, False)
        before = places()
        wait = m[0xFFE2] | m[0xFFE3] << 8
        lab.ask(then)
        lab.gb.tick(2, False)
        return before == places() and (m[0xFFE2] | m[0xFFE3] << 8) - wait in range(-1, 40)
    check("the title goes on where the story was", goes_on(music.STORY, music.TITLE))
    check("a boss has the music of its level", goes_on(music.LEVELS[2], music.BOSS))
    check("the last boss too", goes_on(music.LEVELS[9], music.GANON))
    check("another level of the same theme does not start it again", goes_on(music.LEVELS[2], music.LEVELS[3]))
    # a sound borrows a channel
    lab.quiet()
    lab.ask(music.LEVELS[1])
    lab.gb.tick(100, False)
    lab.log.clear()
    lab.ask(0x5E)                             # the second square, for 44 frames
    first = lab.now
    lab.gb.tick(120, False)
    ticks = [t - first for t, r, v in lab.log if r == 0xFF19 and v & 0x80]
    check("a sound takes its channel and the music has it back", any(t < 5 for t in ticks) and any(t > 50 for t in ticks)
          and m[0xC06D + 1] and not m[0xC06D + 3])
    for number in range(soundcode.NUMBERS):
        lab.ask(number)
        lab.gb.tick(3, False)
    lab.quiet()
    check("every number can be played", not any(m[a] for a in range(0xC06D, 0xC075)))


def heard(lab):
    """A blow that lands, a Rupee and a heart are heard whatever else is to be heard."""
    lasting = {"beam": music.BEAM, "low hearts": music.BEEP, "something taken": music.TAKEN,
               "a clink": music.CLINK, "a kill": music.KILLED, "a blow": HIT, "a rupee": music.RUPEE}

    m, blows, rupees = lab.gb.memory, 2, 3      # and the channels they have

    def start(before, after, wait):
        """How far each channel has read its data in the first frames of `after`, which is asked
        for `wait` frames after `before`."""
        lab.quiet()
        lab.ask(STOP_SOUNDS)
        lab.gb.tick(5, False)
        for n in before:
            lab.ask(n)
        lab.gb.tick(wait, False)
        for n in after:
            lab.ask(n)
        out = []
        for _ in range(12):
            lab.gb.tick(1, False)
            out.append([m[0xC06D + c] and (m[0xFFDA + c], m[0xFFE2 + 2 * c], m[0xFFE3 + 2 * c]) for c in range(8)])
        return out[2:]                          # it may take a frame to be read

    for setting in (0, 1):
        m[options.AT["sound"]] = setting
        look = "NES" if setting else "Seasons"
        for name, number, c in (("a blow", HIT, blows), ("a rupee", music.RUPEE, rupees), ("a heart", 0x57, blows)):
            alone = [s[c] for s in start([], [number], 3)]
            bad = {what for what, n in lasting.items() for wait in (2, 5, 9) if n != number
                   and [s[c] for s in start([n], [number], wait)] != alone}
            check(f"{look}: {name} is heard after anything else {bad or ''}", alone[0] and not bad)
        blow, rupee = ([s[c] for s in start([], [n], 3)] for n, c in ((HIT, blows), (music.RUPEE, rupees)))
        for more in ([], [music.BEAM], [music.BEEP]):
            for order in ([HIT, music.RUPEE, *more], [*more, music.RUPEE, HIT]):
                got = start([], order, 3)
                check(f"{look}: together, both are heard: {bytes(order).hex(' ')}",
                      [s[blows] for s in got] == blow and [s[rupees] for s in got] == rupee)
    lab.gb.memory[options.AT["sound"]] = 1


def others(lab):
    """The tracks of the other ROMs: they play, and go on playing."""
    for value, name, numbers in (music.AGES, "ages", music.AGES_TRACKS), (music.AWAKENING, "awakening",
                                                                         music.AWAKENING_SONGS):
        lab.gb.memory[options.AT["music"]] = value
        for number in numbers:
            chip = played(lab, number, 600)
            loud = sum(any(c[0] for c in state) for state, _ in chip)
            check(f"{name} {number:02x}: sounds in {loud} of 600 frames", loud > 60)


def main():
    nes, rom = NesRom.load(sys.argv[1]), sys.argv[2]
    lab = Lab(rom, music=music.NES, sound=1)
    sound = crash.NUMBER - 0x4000           # each bank has its own number there
    second = [n for n in (soundcode.ENGINE, *range(0x3A, 0x3F), soundcode.BANK, *music.BANKS)
              if lab.rom[n * BANK:][:sound] != lab.rom[(n + quests.SECOND) * BANK:][:sound]]
    if len(lab.rom) > quests.SECOND * BANK:   # not a ROM of one quest
        check(f"the second quest has the same sound; other banks: {second}", not second)
    heard(lab)
    if QUEST == 2:                         # the emulator cannot watch its banks, but they are the same
        sys.exit(failed > 0)
    lab.watch()
    songs(nes, lab)
    sounds(nes, lab)
    behaviour(lab)
    songs_of = lab.rom[soundcode.BANK * 0x4000 + lab.end_of_code() + 4:]      # the first table there
    has = [any(songs_of[i * soundcode.MUSIC_NUMBERS:][:soundcode.MUSIC_NUMBERS]) for i in (1, 2)]
    if all(has):
        others(lab)
    else:
        print("     no Ages or no Awakening in this ROM")
    lab.close()
    print(f"{failed} wrong")
    sys.exit(failed > 0)


if __name__ == "__main__":
    main()
