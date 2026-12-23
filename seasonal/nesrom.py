"""Load an NES ROM and check that the tables we read are where we expect."""
import hashlib

BANK_SIZE = 0x4000
PRG_SIZE = 8 * BANK_SIZE

KNOWN_PRG = {
    "be2f5dc8c5ba8ec1a344a71f9fb204750af24fe7": "USA Rev 1 (PRG1)",
}

# (bank, address, expected 16-bit pointers). These hold in both PRG0 and PRG1.
_POINTER_CHECKS = [
    (6, 0x8000, [0x8400] + [0x8700] * 6 + [0x8A00] * 3),
    (6, 0x9D0F, [0x9BD8]),
    (5, 0x9F9C, [0x9418]),
    (5, 0xA704, [0xA2D6]),
]


class RomError(Exception):
    pass


class NesRom:
    def __init__(self, data):
        if data[:4] != b"NES\x1a":
            raise RomError("not an iNES file (missing NES header)")
        if data[4] != 8:
            raise RomError(f"expected 128 KiB of PRG ROM, header says {data[4] * 16} KiB")
        start = 16 + (512 if data[6] & 4 else 0)
        self.prg = data[start:start + PRG_SIZE]
        if len(self.prg) != PRG_SIZE:
            raise RomError("file is truncated")
        for bank, addr, expected in _POINTER_CHECKS:
            found = [self.word(bank, addr + 2 * i) for i in range(len(expected))]
            if found != expected:
                raise RomError(
                    f"table at bank {bank} ${addr:04X} is not where it should be; "
                    "only unmodified US ROMs (PRG0 or PRG1) are supported")
        self.sha1 = hashlib.sha1(self.prg).hexdigest()
        self.revision = KNOWN_PRG.get(self.sha1, "unrecognised revision")

    @classmethod
    def load(cls, path):
        with open(path, "rb") as f:
            return cls(f.read())

    def read(self, bank, addr, length):
        base = 0xC000 if bank == 7 else 0x8000
        off = bank * BANK_SIZE + addr - base
        return self.prg[off:off + length]

    def word(self, bank, addr):
        return int.from_bytes(self.read(bank, addr, 2), "little")
