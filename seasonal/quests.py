"""Both quests in one cartridge.

Each quest is a whole game of its own in the ROM: the first in banks $00-$7F, the second in
banks $80-$FF. The game only knows the numbers of the first. Everything that sets a bank does
it with the same instruction, and `one_way` leads all of them through a routine that adds
$80 in the second quest. Each quest has its own, so that the first can have a shorter one: up
to a hundred changes of bank happen in a frame. A jump in RAM leads to the one of the quest.
The routines themselves are in bank 0. That need not matter to a cartridge: Seasons itself
changes banks from RAM while it reads its music. Bank 0 is always there, so it has to be the
same in both; so does all the code that is running when the quest changes.

There is room above $FF, too, but it takes the ninth bit of the bank's number, which hardly
any game ever used: an EZ-Flash Junior showed the wrong quest with it. Nothing sets it here.

A file says which quest it is in with Seasons' mark for a "hero's game", for which the list
of files shows a Triforce. The quest is set whenever a file is loaded.
"""
from .asm import assemble

IN_SECOND = 0xC613                       # wFileIsHeroGame, saved with the file
NAME, DEATHS, TEXT_SPEED = 0xC602, 0xC61E, 0xC629
FILE, FILE_SIZE = 0xC5B0, 0x550          # what is saved
SET_BANK_AT = 0xC090                     # the jump; Seasons leaves these bytes alone
ROUTINES = 0x3FCC                        # free in bank 0, between secrets.py and the stub of soundcode.py
SET_FIRST = b"\xEA\x22\x22\xC9"           # ld ($2222),a; ret
SET_OTHER = b"\xCB\xFF\xEA\x22\x22\xCB\xBF\xC9"     # set 7,a; ld ($2222),a; res 7,a; ret: flags stay
IN_FIRST = b"\xC3" + ROUTINES.to_bytes(2, "little")
IN_OTHER = b"\xC3" + (ROUTINES + len(SET_FIRST)).to_bytes(2, "little")
SECOND = 0x80                            # first bank of the second quest
SIZE = 0x400000                          # both quests; as large as any game of the time
ROOM = 0x1900, 0x1922                    # free in bank 0 after nesmenus.py and neslook.py
SET_BANK = b"\xEA\x22\x22"               # ld ($2222),a
START = 0x0170                           # the first of them, right after power on or a reset: it sets 3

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
    ld hl,set_bank
    ld a,({IN_SECOND})
    rrca
    jr nc,lo_1
    ld hl,set_other
lo_1:
    ld de,{SET_BANK_AT + len(IN_OTHER) - 1}
    ld b,{len(IN_OTHER)}
    db $F3                               ; di: interrupts change banks, too
lo_2:
    ld a,(hl+)
    ld (de),a
    dec de
    dec b
    jr nz,lo_2
    db $FB                               ; ei. It counts from the next change of bank
    pop af
    ret
set_bank:                                ; backwards
    db {",".join(map(str, IN_FIRST[::-1]))}
set_other:
    db {",".join(map(str, IN_OTHER[::-1]))}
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


def one_way(gb):
    """Lead everything that sets a bank through the routine at SET_BANK_AT. The last step of
    all: until then the instructions stand where they were."""
    write = "".join(f"ld a,{v}\n ld ({SET_BANK_AT + i}),a\n" for i, v in enumerate(IN_FIRST))
    code, _ = assemble(f"""
    db $F3                               ; di
    {write}
    ld a,3
    jp {SET_BANK_AT}""", ROOM[0])
    if ROOM[0] + len(code) > ROOM[1]:
        raise ValueError("no room for the first change of bank")
    found = []
    at = gb.data.find(SET_BANK)
    while at >= 0:
        found.append(at)
        at = gb.data.find(SET_BANK, at + 1)
    if START not in found or len(found) < 300:
        raise ValueError("the changes of bank are not where they should be")
    for at in found:
        gb.data[at:at + 3] = b"\xCD" + (ROOM[0] if at == START else SET_BANK_AT).to_bytes(2, "little")
    gb.write(0, ROOM[0], code, expect=bytes(len(code)))
    routines = SET_FIRST + SET_OTHER
    gb.write(0, ROUTINES, routines, expect=bytes(len(routines)))


def join(first, second):
    """One ROM of both. `first` and `second` are GbRoms."""
    if first.data[:0x4000] != second.data[:0x4000]:
        at = next(i for i in range(0x4000) if first.data[i] != second.data[i])
        raise ValueError(f"the quests differ at 00:{at:04x}")
    first.data += bytes(SIZE - len(first.data))
    first.data[SECOND << 14:(SECOND << 14) + len(second.data)] = second.data
    first.data[0x148] = 7
    return first
