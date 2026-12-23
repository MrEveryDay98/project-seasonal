"""Both quests in one cartridge.

Each quest is a whole game of its own in the ROM: the first in banks $000-$07F, the second
in banks $100-$17F. The game only ever sets the low eight bits of a bank's number, so the
ninth, which has an address of its own, chooses the quest. Bank 0 is always there, so it
has to be the same in both; so does all the code that is running when the bit changes.

A file says which quest it is in with Seasons' mark for a "hero's game", for which the list
of files shows a Triforce. The bit is set whenever a file is loaded.
"""
from .asm import assemble

IN_SECOND = 0xC613                       # wFileIsHeroGame, saved with the file
NAME, DEATHS, TEXT_SPEED = 0xC602, 0xC61E, 0xC629
FILE, FILE_SIZE = 0xC5B0, 0x550          # what is saved
HIGH_BIT = 0x3000                        # MBC5: the ninth bit of the bank
SECOND = 0x100                           # first bank of the second quest
SIZE = 0x800000                          # the smallest cartridge that has these banks

BANK, JOBS, CODE_AT = 7, 0x4002, 0x7A28  # of what is done with files: new, save, load, erase
FILES = f"""
new:                                     ; a name can be a wish for the second quest
    ld hl,{NAME}
    ld de,wish
ne_1:
    ld a,(hl+)
    and $DF                              ; small letters will do
    ld b,a
    ld a,(de)
    inc de
    cp b
    jp nz,old_new
    or a
    jr nz,ne_1
    inc a
    ld ({IN_SECOND}),a
    jp old_new
wish:
    db $5A,$45,$4C,$44,$41,0             ; ZELDA
load:
    call old_load
    push af
    ld a,({IN_SECOND})
    and 1
    ld ({HIGH_BIT}),a
    pop af
    ret
"""

# For the end of the adventure (ending.py): the file starts on the second quest. As on the
# NES only the name and the number of deaths are kept.
START_AGAIN = f"""
start_again:
    ld a,({TEXT_SPEED})
    push af
    ld hl,{NAME}
    ld b,3
ag_1:
    ld a,(hl+)
    ld e,a
    ld a,(hl+)
    ld d,a
    push de
    dec b
    jr nz,ag_1
    ld hl,{DEATHS}
    ld a,(hl+)
    ld d,(hl)
    ld e,a
    push de
    ld hl,{FILE}
    ld bc,{FILE_SIZE}
ag_2:
    xor a
    ld (hl+),a
    dec bc
    ld a,b
    or c
    jr nz,ag_2
    pop de
    ld hl,{DEATHS + 1}
    ld a,d
    ld (hl-),a
    ld (hl),e
    ld hl,{NAME + 5}
    ld b,3
ag_3:
    pop de
    ld a,d
    ld (hl-),a
    ld a,e
    ld (hl-),a
    dec b
    jr nz,ag_3
    ld a,1
    ld ({IN_SECOND}),a
    call $09B0                           ; initializeFile, which saves it, too
    pop af
    ld ({TEXT_SPEED}),a
    jp $09B4                             ; saveFile
"""


def install(gb):
    """The same for both quests."""
    old_new, _, old_load, _ = (int.from_bytes(gb.read(BANK, JOBS + 2 * i, 2), "little") for i in range(4))
    code, labels = assemble(FILES, CODE_AT, dict(old_new=old_new, old_load=old_load))
    gb.write_free(BANK, CODE_AT, code)
    gb.write(BANK, JOBS, labels["new"].to_bytes(2, "little"), expect=b"\x0A\x40")
    gb.write(BANK, JOBS + 4, labels["load"].to_bytes(2, "little"), expect=b"\x7D\x40")
    # A hero's game starts like any other, and without a ring.
    gb.write(BANK, 0x417E, gb.read(BANK, 0x417A, 2), expect=b"\xA1\x41")
    gb.write(BANK, 0x403A, b"\x18", expect=b"\x20")


def join(first, second):
    """One ROM of both. `first` and `second` are GbRoms."""
    if first.data[:0x4000] != second.data[:0x4000]:
        at = next(i for i in range(0x4000) if first.data[i] != second.data[i])
        raise ValueError(f"the quests differ at 00:{at:04x}")
    first.data += bytes(SIZE - len(first.data))
    first.data[SECOND << 14:(SECOND << 14) + len(second.data)] = second.data
    first.data[0x148] = 8
    return first
