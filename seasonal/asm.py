"""A small Game Boy assembler, enough for the routines this project adds."""
import re

R8 = {r: i for i, r in enumerate(("b", "c", "d", "e", "h", "l", "(hl)", "a"))}
R16 = {"bc": 0, "de": 1, "hl": 2, "sp": 3}
PUSH = {"bc": 0, "de": 1, "hl": 2, "af": 3}
CC = {"nz": 0, "z": 1, "nc": 2, "c": 3}
ALU = {"add": 0, "adc": 1, "sub": 2, "sbc": 3, "and": 4, "xor": 5, "or": 6, "cp": 7}
CB = {"rlc": 0, "rrc": 1, "rl": 2, "rr": 3, "sla": 4, "sra": 5, "swap": 6, "srl": 7}
FIXED = {
    "ret": 0xC9, "daa": 0x27, "cpl": 0x2F, "scf": 0x37, "ccf": 0x3F, "nop": 0x00,
    "rlca": 0x07, "rrca": 0x0F, "rla": 0x17, "rra": 0x1F, "jp hl": 0xE9,
    "ld a,(hl+)": 0x2A, "ld (hl+),a": 0x22, "ld a,(hl-)": 0x3A, "ld (hl-),a": 0x32,
    "ld a,(bc)": 0x0A, "ld (bc),a": 0x02, "ld a,(de)": 0x1A, "ld (de),a": 0x12,
    "ldh a,(c)": 0xF2, "ldh (c),a": 0xE2,
}


def assemble(source, org, names=()):
    """Assemble to bytes; returns (code, labels). `names` gives known addresses."""
    lines = []
    for line in source.splitlines():
        line = line.split(";")[0].strip()
        while (m := re.match(r"(\w+):\s*", line)):
            lines.append((m[1], None))
            line = line[m.end():]
        if line:
            lines.append((None, re.sub(r"\s*,\s*", ",", re.sub(r"\s+", " ", line))))
    labels = dict(names)
    for final in (False, True):
        out = bytearray()
        for label, text in lines:
            if label:
                if not final and label in labels:
                    raise ValueError(f"label {label} is defined twice")
                labels[label] = org + len(out)
            else:
                out += _encode(text, org + len(out), labels, final)
    return bytes(out), labels


def _encode(text, at, labels, final):
    if text in FIXED:
        return bytes([FIXED[text]])
    op, _, rest = text.partition(" ")
    args = rest.split(",") if rest else []

    def value(s):
        total = 0
        for sign, term in re.findall(r"([+-]?)([$\w]+)", s):
            if term.startswith("$"):
                v = int(term[1:], 16)
            elif term.isdigit():
                v = int(term)
            elif term in labels or not final:
                v = labels.get(term, at)
            else:
                raise ValueError(f"unknown name {term} in: {text}")
            total += -v if sign == "-" else v
        return total

    def byte(s):
        return value(s) & 0xFF

    def word(s):
        return value(s).to_bytes(2, "little")

    if op == "db":
        return bytes(byte(a) for a in args)
    if op == "dw":
        return b"".join(word(a) for a in args)
    if op in ("jr", "jp", "call", "ret"):
        cond = CC[args.pop(0)] << 3 if args and args[0] in CC and (op == "ret" or len(args) > 1) else None
        if op == "ret":
            return bytes([0xC0 | cond])
        if op == "jr":
            d = value(args[0]) - at - 2
            if final and not -128 <= d < 128:
                raise ValueError(f"jump too far: {text}")
            return bytes([0x18 if cond is None else 0x20 | cond, d & 0xFF])
        code = {"jp": (0xC3, 0xC2), "call": (0xCD, 0xC4)}[op]
        return bytes([code[0] if cond is None else code[1] | cond]) + word(args[0])
    if op in ("push", "pop"):
        return bytes([(0xC5 if op == "push" else 0xC1) | PUSH[args[0]] << 4])
    if op in ("inc", "dec"):
        if args[0] in R16:
            return bytes([(0x03 if op == "inc" else 0x0B) | R16[args[0]] << 4])
        return bytes([(0x04 if op == "inc" else 0x05) | R8[args[0]] << 3])
    if op in CB:
        return bytes([0xCB, CB[op] << 3 | R8[args[0]]])
    if op in ("bit", "res", "set"):
        return bytes([0xCB, {"bit": 0x40, "res": 0x80, "set": 0xC0}[op] | int(args[0]) << 3 | R8[args[1]]])
    if op in ALU:
        if op == "add" and args[0] == "hl":
            return bytes([0x09 | R16[args[1]] << 4])
        a = args[-1]
        return bytes([0x80 | ALU[op] << 3 | R8[a]]) if a in R8 else bytes([0xC6 | ALU[op] << 3, byte(a)])
    if op == "ld":
        to, frm = args
        if to in R8 and frm in R8:
            return bytes([0x40 | R8[to] << 3 | R8[frm]])
        if to in R16 and not frm.startswith("("):
            return bytes([0x01 | R16[to] << 4]) + word(frm)
        if to == "a" and frm.startswith("("):
            return b"\xFA" + word(frm[1:-1])
        if frm == "a" and to.startswith("("):
            return b"\xEA" + word(to[1:-1])
        if to in R8:
            return bytes([0x06 | R8[to] << 3, byte(frm)])
    if op == "ldh":
        to, frm = args
        return bytes([0xF0, byte(frm[1:-1])]) if to == "a" else bytes([0xE0, byte(to[1:-1])])
    raise ValueError(f"cannot assemble: {text}")
