"""Tracks of Oracle of Ages. Its sound engine is that of Seasons to the byte, so a track
is copied as it is; only the jumps in it need their new addresses."""

ENGINE = 0x39
POINTERS_AT = 0x4BFB                          # where playSound has the address of the list of sounds
BANK_SIZE = 0x4000
END, GOTO = 0xFF, 0xFE
WITH_BYTE = (0xF6, 0xF8, 0xF9, 0xFD)          # commands with one byte after them
WITHOUT = (0xF1, 0xF2, 0xF3)


class Engine:
    """The sounds in a ROM of either Oracle game."""

    def __init__(self, rom):
        self.rom = rom
        self.pointers = self.word(ENGINE, POINTERS_AT)

    def bytes(self, bank, at, n):
        start = bank * BANK_SIZE + at - 0x4000
        return self.rom[start:start + n]

    def word(self, bank, at):
        return int.from_bytes(self.bytes(bank, at, 2), "little")

    def channels(self, number):
        """[(channel, importance, bank, address)] of a sound."""
        entry = self.pointers + 3 * number
        bank, at, out = ENGINE + self.bytes(ENGINE, entry, 1)[0], self.word(ENGINE, entry + 1), []
        while (head := self.bytes(ENGINE, at, 1)[0]) != END:
            out.append((head & 15, head >> 4, bank, self.word(ENGINE, at + 1)))
            at += 3
        return out

    def voice(self, bank, start):
        """The data of a music channel and [(where in it a jump's address is, what it leads to)],
        both counted from the start."""
        at, jumps = start, []
        while True:
            op = self.bytes(bank, at, 1)[0]
            if op == END:
                at += 1
                break
            if op == GOTO:
                to = self.word(bank, at + 1)
                if not start <= to < at:
                    raise ValueError(f"a track jumps out of itself at {bank:02x}:{at:04x}")
                jumps.append((at + 1 - start, to - start))
                at += 3
                break
            if op < 0xD0 or 0xE0 <= op < 0xF0 or op in WITH_BYTE:
                at += 2                       # a note with its length, the envelopes, ...
            elif op < 0xE0 or op in WITHOUT:
                at += 1
            else:
                raise ValueError(f"a command {op:02x} in a track at {bank:02x}:{at:04x}")
        data = bytearray(self.bytes(bank, start, at - start))
        for i, _ in jumps:                    # so that the same track is the same anywhere
            data[i:i + 2] = bytes(2)
        return bytes(data), jumps

    def track(self, number):
        return [(channel, importance, *self.voice(bank, at))
                for channel, importance, bank, at in self.channels(number)]


def copy(banks, track):
    """Puts a track into `banks` (voices.Banks): [(channel, importance, bank, address)]."""
    out = []
    for channel, importance, data, jumps in track:
        def make(at, data=data, jumps=jumps):
            moved = bytearray(data)
            for i, to in jumps:
                moved[i:i + 2] = (at + to).to_bytes(2, "little")
            return moved
        out.append((channel, importance, *banks.add(len(data), make)))
    return out
