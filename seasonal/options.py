"""Settings of the running game: a byte for each in WRAM, kept in the cartridge's memory.

Read the byte (0 is always "as in Seasons") wherever a setting makes a difference. The
bytes are filled in when the game starts, before anything is drawn or heard, and belong to
no file: they hold for the title screen and for all three files. After a change call
`save`. What a setting can be is in SETTINGS; a build that lacks a choice, because the ROM
for it was not given, leaves it out of `available`.
"""
from .asm import assemble

BANK, CODE = 0x5D, 0x4000
FIRST = 0xC4BC                             # four bytes that Seasons leaves alone
STORED = 0xBFF0                            # after the last file: a mark, the values, their sum
MARK = b"SE"
STUB = 0x4EB0                              # in bank 3, over the ride of Seasons' intro

SETTINGS = {
    "look": ("seasons", "nes"),
    "sword": ("swing", "stab"),
    "music": ("seasons", "nes", "ages", "awakening"),
    "sound": ("seasons", "nes"),
}
AT = {name: FIRST + i for i, name in enumerate(SETTINGS)}
LOOK, SWORD, MUSIC, SOUND = AT.values()


def parse(text):
    """{"look": 1} from "look=nes"; several are separated by commas."""
    out = {}
    for part in filter(None, text.split(",")):
        name, _, value = part.partition("=")
        if name not in SETTINGS or value not in SETTINGS[name]:
            raise ValueError(f"no such setting: {part}")
        out[name] = SETTINGS[name].index(value)
    return out


def install(gb, start=None, available=None):
    """`start`: what a new cartridge begins with, as from parse(). `available`: for each
    setting the values this ROM can do; others that are found stored count as 0. Returns
    the names of the routines, for interBankCall ($008A) with e = BANK."""
    start, allowed = start or {}, {n: list(range(len(v))) for n, v in SETTINGS.items()}
    allowed.update(available or {})
    for name, value in start.items():
        if value not in allowed[name]:
            raise ValueError(f"this ROM has no {name}={SETTINGS[name][value]}")
    masks = [sum(1 << v for v in allowed[n]) for n in SETTINGS]
    n = len(SETTINGS)
    code, labels = assemble(f"""
load:
    ld a,$0A
    ld ($1111),a            ; the cartridge's memory can be read
    ld hl,{STORED}
    ld a,(hl+)
    cp {MARK[0]}
    jr nz,fresh
    ld a,(hl+)
    cp {MARK[1]}
    jr nz,fresh
    ld de,{FIRST}
    ld bc,{n * 256}
read:
    ld a,(hl+)
    ld (de),a
    inc de
    add a,c
    ld c,a
    dec b
    jr nz,read
    ld a,(hl)
    cpl
    cp c
    jr z,check
fresh:
    ld hl,start
    ld de,{FIRST}
    ld b,{n}
new:
    ld a,(hl+)
    ld (de),a
    inc de
    dec b
    jr nz,new
check:                      ; only what this ROM has
    xor a
    ld ($1111),a
    ld hl,{FIRST}
    ld de,masks
    ld b,{n}
each:
    ld a,(hl)
    cp 8
    jr nc,none
    ld c,a
    inc c
    ld a,(de)
shift:
    rrca
    dec c
    jr nz,shift
    jr c,fine
none:
    ld (hl),0
fine:
    inc hl
    inc de
    dec b
    jr nz,each
    ret

save:
    ld a,$0A
    ld ($1111),a
    ld hl,{STORED}
    ld (hl),{MARK[0]}
    inc hl
    ld (hl),{MARK[1]}
    inc hl
    ld de,{FIRST}
    ld bc,{n * 256}
write:
    ld a,(de)
    inc de
    ld (hl+),a
    add a,c
    ld c,a
    dec b
    jr nz,write
    ld a,c
    cpl
    ld (hl),a
    xor a
    ld ($1111),a
    ret

masks: db {",".join(map(str, masks))}
start: db {",".join(str(start.get(name, 0)) for name in SETTINGS)}
""", CODE)
    gb.write(BANK, CODE, code)
    # right after the sound is started; by then the memory is clean
    stub, _ = assemble(f"call $0C93\n ld hl,{labels['load']}\n ld e,{BANK}\n jp $008A", STUB)
    gb.write(3, STUB, stub)
    at = 0x4000 + gb.read(3, 0x4000, 0x80).index(b"\xCD\x93\x0C")
    gb.write(3, at, b"\xCD" + STUB.to_bytes(2, "little"))
    return labels
