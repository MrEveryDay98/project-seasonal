"""Load and patch the Seasons ROM. Addresses are for the US version only."""
import hashlib

MD5 = "f2dc6c4e093e4f8c6cbea80e8dbd62cb"
BANK = 0x4000


class GbRom:
    def __init__(self, data, check=True):
        if check and hashlib.md5(data).hexdigest() != MD5:
            raise ValueError("not an unmodified US copy of Oracle of Seasons "
                             f"(expected MD5 {MD5})")
        self.data = bytearray(data)

    @classmethod
    def load(cls, path):
        with open(path, "rb") as f:
            return cls(f.read())

    @staticmethod
    def offset(bank, addr):
        if not (0 <= addr < 0x4000 if bank == 0 else 0x4000 <= addr < 0x8000):
            raise ValueError(f"bad address {bank:02x}:{addr:04x}")
        return addr if bank == 0 else bank * BANK + addr - 0x4000

    def read(self, bank, addr, n):
        o = self.offset(bank, addr)
        return bytes(self.data[o:o + n])

    def write(self, bank, addr, data, expect=None):
        """Overwrite bytes in one bank, optionally checking what was there."""
        o = self.offset(bank, addr)
        self.offset(bank, addr + max(len(data), 1) - 1)
        if expect is not None and bytes(self.data[o:o + len(expect)]) != bytes(expect):
            raise ValueError(f"unexpected bytes at {bank:02x}:{addr:04x}")
        self.data[o:o + len(data)] = data

    def write_free(self, bank, addr, data):
        """Write to space that the original game leaves as filler."""
        old = self.read(bank, addr, len(data))
        if set(old) - {bank}:                 # the filler is the bank's number
            raise ValueError(f"{bank:02x}:{addr:04x} is not free")
        self.write(bank, addr, data)

    def write_new(self, bank, addr, data):
        """Write to a bank that expand() added, over nothing."""
        if any(self.read(bank, addr, len(data))):
            raise ValueError(f"{bank:02x}:{addr:04x} is in use")
        self.write(bank, addr, data)

    def expand(self):
        """Grow from 1 MiB to 2 MiB; banks $40-$7F are new."""
        self.data += bytes(0x200000 - len(self.data))
        self.data[0x148] = 6

    def finish(self, title):
        t = title.encode("ascii")[:11]
        self.data[0x134:0x13F] = t.ljust(11, b"\0")
        x = 0
        for b in self.data[0x134:0x14D]:
            x = (x - b - 1) & 0xFF
        self.data[0x14D] = x
        self.data[0x14E:0x150] = b"\0\0"
        self.data[0x14E:0x150] = (sum(self.data) & 0xFFFF).to_bytes(2, "big")
        return bytes(self.data)
