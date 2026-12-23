"""Tests for the music: what needs no game data."""
import pytest

from seasonal import agesmusic, soundcode, voices
from seasonal.asm import assemble
from seasonal.voices import Banks, Note, Pitch, Volume


def test_pitches_are_the_nearest_the_chip_has():
    for hertz in (110, 440, 1234.5):
        assert abs(131072 / (2048 - voices.square_freq(hertz)) / hertz - 1) < 0.006
        assert abs(65536 / (2048 - voices.wave_freq(hertz)) / hertz - 1) < 0.012
    assert voices.square_freq(20) == 0                    # lower than it can


def test_fit_keeps_to_the_volumes():
    wanted = [12 - i // 3 for i in range(36)] + [0] * 5 + [9] * 6
    got, parts = [], voices.fit(wanted)
    for (at, env), end in zip(parts, [p[0] for p in parts[1:]] + [len(wanted)]):
        got += voices.envelope(env, end - at)
    assert all(abs(a - b) <= 0.75 for a, b in zip(wanted, got))
    assert len(parts) < 12                                # and does not start the tone every time


def frames_of(code):
    """How long a voice of our own kind lasts."""
    at, total = 0, 0
    while at < len(code):
        assert code[at] == voices.COMMAND
        op, frames = code[at + 1] & 0xC0, code[at + 1] & 63
        at += 2
        if not frames:
            frames = code[at]
            at += 1
        at += {0: 0, 0x40: 1, 0x80: 2, 0xC0: 3}[op]
        total += frames
    return total


@pytest.mark.parametrize("loop", (None, 0, 5, 40, 400))
def test_a_voice_keeps_its_length_and_its_loop(loop):
    events = [Note(3, 0xA0, 0x700, 2), Pitch(40, 0x701), Volume(41, 0x30), Note(500, 0x90, 0x6FF, 1)]
    code, back = voices.encode(0, events, 900, loop)
    assert frames_of(code) == 900
    if loop is None:
        assert back is None
    else:
        assert frames_of(code[back:]) == 900 - loop


def test_two_events_in_a_frame_are_refused():
    with pytest.raises(ValueError):
        voices.encode(0, [Pitch(4, 1), Pitch(4, 2)], 9, None)


def test_banks_put_the_jump_where_the_voice_is():
    banks = Banks([0x70, 0x71])
    banks.banks[0x70] += bytes(0x3FF8)                    # no room there
    bank, at = banks.voice(0, [Note(0, 0xA0, 0x700, 2)], 10, 0)
    data = banks.banks[bank]
    assert (bank, at) == (0x71, 0x4000)
    assert data[-3] == voices.GOTO and int.from_bytes(data[-2:], "little") == at + 3


def test_a_copied_track_jumps_within_itself():
    rom = bytearray(0x40 * agesmusic.BANK_SIZE)
    data = bytes([0xD8, 0x30, 0x10, 0xFE, 0x01, 0x41])    # at $4100: a volume, a note, back to the note
    rom[0x3A * 0x4000 + 0x100:0x3A * 0x4000 + 0x100 + len(data)] = data
    voice, jumps = agesmusic.Engine(bytes(rom)).voice(0x3A, 0x4100)
    assert jumps == [(4, 1)]
    banks = Banks([0x68])
    banks.add(7, lambda at: bytes(7))
    (_, _, bank, at), = agesmusic.copy(banks, [(0, 0, voice, jumps)])
    assert banks.banks[bank][at - 0x4000:] == data[:4] + (at + 1).to_bytes(2, "little")


def test_the_routines_fit_and_have_their_tables():
    tables = dict(songs=bytes(228), sounds=bytes(213), waveforms=bytes(16), pieces=lambda at: at.to_bytes(2, "little"))
    code, labels = soundcode.code(1, tables)
    assert len(code) < 0x4000 and code[0] == code[3] == 0xC3
    assert int.from_bytes(code[-2:], "little") == soundcode.CODE + len(code) - 2
    assert {"decode", "choose", "refresh"} <= set(labels)


def test_high_ram_by_c():
    assert assemble("ldh a,(c)\nldh (c),a", 0)[0] == b"\xF2\xE2"
