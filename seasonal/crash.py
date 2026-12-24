"""What the screen says when the game has crashed.

A program that has lost its way mostly ends up at the start of the ROM, where Seasons takes
the console for one without colour, and says so. On a Game Boy Color this shows instead what
is left of the moment: where the stack was and what was on it, the bank, the room, Link and
who was there. A photo of it is enough to look for the fault. Then it adds up the whole ROM,
which takes some 20 seconds, and the title says if the cartridge still has it as it was built.
START begins again.

One kind of crash does not come that far. Photos of two showed the same fault: the game calls
code in another bank, and when it goes back it takes the wrong word from the stack for the
number of its own bank, one before or one after. Nothing in the game does that, no interrupt
at any moment, no wrong bank; what does it on the console is not known. But the wrong word can
be told from the right one: `guard`. Then, and whenever the game gets into blank ROM, what is
left of the frame is skipped and the game goes on with the next. The buzz of a mistake is the
only sign. If it happens twice within a second, something is really broken; and with the screen
off a new place is half loaded: the report.

    S  stack pointer, bank, bank of work memory | room group, room, frames, second quest,
       how often the game went on after a fault
    B  the bank that was really there: its number (see `number`) and its byte at $4049;
       then bc, de and hl
    .  the stack, from 16 bytes below its pointer to 32 above
    T  the end of the stack of the game itself
    L  Link: kind, state, Y, X | items on B and A, sword, just hurt, menus off
    M  the monsters, first nine places | P  shots and things, first nine places
"""
from .asm import assemble

BANK, CODE = 0x5D, 0x7200                     # shared with the settings; after them
ADDER = 0xC300                                # where that runs; the report is drawn by then
KEEP = 0xC098                                 # eight bytes that nobody uses: see quests.py
REGISTERS = 0xC090 - 6                        # and these, below the routine of quests.py
SEEN = KEEP + 3                               # what the bank held, two bytes
SAVED, SINCE = KEEP + 5, KEEP + 6             # how often the game went on; when it did last
NUMBER, SAMPLE = 0x7FFD, 0x4049
MARGIN = 0x200                                # zeros that may still be data
DOOR = 0x18E0                                 # free in bank 0, before quests.one_way
START = 0x0150
CALL = 0x008A                                 # interBankCall
WRONG = 0x00E7                                # a byte $FF near it, behind a table: a call of $38
BACK, SET = 0x00E2, 0x3FCE                    # and its end, in free places of bank 0:
ZERO, ZERO_2 = 0x18F9, 0x191A                 # behind DOOR, and behind the code of quests.one_way
LOOP, LOOP_STACK = 0x326B, 0xC21E             # where a frame of the game returns to, and where that stands
TIME, BUZZ = 0xC622, 0x5A                     # wPlaytimeCounter
FONT = {
    "0": "0E11131519110E", "1": "040C040404040E", "2": "0E11010204081F", "3": "1F02040201110E",
    "4": "02060A121F0202", "5": "1F101E0101110E", "6": "0608101E11110E", "7": "1F010204080808",
    "8": "0E11110E11110E", "9": "0E11110F01020C", "A": "0E11111F111111", "B": "1E11111E11111E",
    "C": "0E11101010110E", "D": "1C12111111121C", "E": "1F10101E10101F", "F": "1F10101E101010",
    " ": "00000000000000", "H": "1111111F111111", "L": "1010101010101F", "M": "111B1515111111",
    "O": "0E11111111110E", "P": "1E11111E101010", "R": "1E11111E141211", "S": "0F10100E01011E",
    "T": "1F040404040404", "I": "0E04040404040E", "N": "11191513111111", ".": "00000000000C0C",
    "K": "11121418141211", "W": "11111115151B11",
}
LETTERS = "".join(FONT)
TITLE, GOOD, BAD = "CRASH. PLEASE WAIT", "ROM OK. SEND A PHOTO", "ROM BAD SEND A PHOTO"
SPACE = LETTERS.index(" ")


def install(gb, banks):
    """`banks`: how many the ROM has when it is finished."""
    font = b"".join(bytes.fromhex(rows + "00") for rows in FONT.values())
    def text(line):
        return ",".join(str(LETTERS.index(c)) for c in line.ljust(20))

    line = {c: LETTERS.index(c) for c in "SB.TLMP"}
    code, _ = assemble(f"""
    db $08
    dw {KEEP}               ; ld (KEEP),sp
    ld sp,$C090
    push hl
    push de
    push bc
    ld sp,$C0B0

    ld hl,{LOOP_STACK}      ; is this a frame of the game itself?
    ld a,(hl+)
    cp {LOOP & 255}
    jr nz,report
    ld a,(hl)
    cp {LOOP >> 8}
    jr nz,report
    ldh a,($B5)             ; and not an interrupt
    and $81
    jr nz,report
    ldh a,($40)             ; nor is a place being loaded, with the screen off
    rlca
    jr nc,report
    ld a,({KEEP})           ; on its own stack: $C190-$C222
    add $70
    ld b,a
    ld a,({KEEP + 1})
    adc 0
    cp $C2
    jr nz,report
    ld a,b
    cp $94
    jr nc,report
    ld a,({SAVED})          ; and not just now?
    or a
    jr z,go_on
    ld hl,{SINCE}
    ld a,({TIME})
    sub (hl)
    inc hl
    ld b,a
    ld a,({TIME + 1})
    sbc (hl)
    jr nz,go_on
    ld a,b
    cp 60
    jr c,report
go_on:
    ld hl,{SAVED}
    inc (hl)
    jr nz,few
    dec (hl)
few:
    inc hl
    ld a,({TIME})
    ld (hl+),a
    ld a,({TIME + 1})
    ld (hl),a
    ld sp,{LOOP_STACK}      ; the sounds to play stand just below $C0B0
    ld a,{BUZZ}
    call $0C74              ; playSound
    xor a
    ldh ($4F),a
    inc a
    ldh ($70),a
    ldh ($97),a
    db $FB                  ; ei, but not before the jump is done
    jp {SET}                ; set the bank to a and return

report:
    xor a
    ldh ($FF),a
    ldh a,($70)
    ld ({KEEP + 2}),a
    xor a
    ldh ($4F),a             ; a console without colour has no second bank of tiles
    ldh a,($4F)
    cp $FE
    jr z,colour
    xor a
    jp {START + 0xF}        ; the message of Seasons is right after all
colour:
    xor a
    ldh ($26),a             ; no sound
    ldh a,($40)
    rlca
    jr nc,off
wait:
    ldh a,($44)
    cp 145
    jr nz,wait
    xor a
    ldh ($40),a
off:
    xor a
    ldh ($42),a
    ldh ($43),a
    inc a
    ldh ($70),a
    ld a,$80                ; white on dark blue
    ldh ($68),a
    ld hl,colours
    ld b,8
paint:
    ld a,(hl+)
    ldh ($69),a
    dec b
    jr nz,paint
    ld hl,$8000             ; tiles
    ld de,font
    ld bc,{8 * len(FONT)}
draw:
    ld a,(de)
    inc de
    ld (hl+),a
    ld (hl+),a
    dec bc
    ld a,b
    or c
    jr nz,draw
    ld hl,$9800
    ld bc,$400
clear:
    ld a,{SPACE}
    ld (hl+),a
    dec bc
    ld a,b
    or c
    jr nz,clear
    inc a
    ldh ($4F),a             ; all of the first palette
    ld hl,$9800
    ld bc,$400
plain:
    xor a
    ld (hl+),a
    dec bc
    ld a,b
    or c
    jr nz,plain
    ldh ($4F),a

    ld hl,$9800
    ld de,title
    ld b,20
name:
    ld a,(de)
    inc de
    ld (hl+),a
    dec b
    jr nz,name

    ld a,{line["S"]}
    ld hl,$9820
    ld (hl+),a
    ld de,{KEEP + 1}
    call one
    dec de
    dec de
    call one
    ld de,$FF97
    call one
    ld de,{KEEP + 2}
    call one
    inc hl
    ld de,$CC49
    call one
    ld de,$CC4C
    call one
    ld de,$CC00
    call one
    ld de,$C613
    call one
    ld de,{SAVED}
    call one

    ld de,{SEEN}
    ld hl,$9840
    ld a,{line["B"]}
    ld (hl+),a
    call one
    call one
    ld de,{REGISTERS}
    call pairs

    ld a,({KEEP})           ; the stack, if it was in work memory
    sub 16
    and $FE
    ld e,a
    ld a,({KEEP + 1})
    sbc 0
    ld d,a
    cp $C0
    jr c,elsewhere
    cp $DF
    jr c,there
elsewhere:
    ld de,$C0B0
there:
    ld hl,$9860
    ld b,6
stack:
    push bc
    ld a,{line["."]}
    call row
    pop bc
    dec b
    jr nz,stack
    ld de,$C1F0
    ld b,6
game:
    push bc
    ld a,{line["T"]}
    call row
    pop bc
    dec b
    jr nz,game

    ld a,{line["L"]}
    ld (hl+),a
    ld bc,link
some:
    ld a,(bc)
    inc bc
    ld e,a
    ld a,(bc)
    inc bc
    ld d,a
    or a
    jr z,done
    call one
    jr some
done:
    ld hl,$9A00
    ld a,{line["M"]}
    ld de,$D081
    call kinds
    ld a,{line["P"]}
    ld de,$D0C1
    call kinds
    ld a,$91
    ldh ($40),a

    ld hl,adder
    ld de,{ADDER}
    ld b,adderend-adder
move:
    ld a,(hl+)
    ld (de),a
    inc de
    dec b
    jr nz,move
    call {ADDER}
    ld hl,$014F             ; all but the sum itself, which is there with the high byte first
    ld b,2
less:
    ld a,e
    sub (hl)
    ld e,a
    ld a,d
    sbc 0
    ld d,a
    dec hl
    dec b
    jr nz,less
    inc hl
    ld a,(hl+)
    cp d
    jr nz,wrong
    ld a,(hl)
    cp e
    jr nz,wrong
    ld de,good
    jr tell
wrong:
    ld de,bad
tell:
    ldh a,($44)
    cp 145
    jr nz,tell
    ld hl,$9800
    ld b,20
result:
    ld a,(de)
    inc de
    ld (hl+),a
    dec b
    jr nz,result
again:                      ; until START
    ld a,$10
    ldh ($00),a
    ldh a,($00)
    ldh a,($00)
    ldh a,($00)
    and 8
    jr nz,again
    ld b,0
    ld a,$11
    jp {START}

kinds:                      ; of nine places
    ld (hl+),a
    ld b,9
kind:
    call one
    dec de
    inc d
    dec b
    jr nz,kind
    ld bc,13
    add hl,bc
    ret

row:                        ; a mark, 8 bytes in pairs, and on to the next line
    ld (hl+),a
    call one
    call one
pairs:
    ld b,3
pair:
    inc hl
    call one
    call one
    dec b
    jr nz,pair
    ld bc,12
    add hl,bc
    ret

one:                        ; the byte at de
    ld a,(de)
    swap a
    and 15
    ld (hl+),a
    ld a,(de)
    inc de
    and 15
    ld (hl+),a
    ret

adder:                      ; de = the sum of all banks
    ld de,0
    ld b,0
bank:
    ld a,b
    ld ($2000),a
    ld hl,$4000
four:
    ld a,(hl+)
    add e
    ld e,a
    jr nc,sum0
    inc d
sum0:
    ld a,(hl+)
    add e
    ld e,a
    jr nc,sum1
    inc d
sum1:
    ld a,(hl+)
    add e
    ld e,a
    jr nc,sum2
    inc d
sum2:
    ld a,(hl+)
    add e
    ld e,a
    jr nc,sum3
    inc d
sum3:
    bit 7,h
    jr z,four
    inc b
    ld a,b
    cp {banks & 0xFF}
    jr nz,bank
    ld a,{BANK}
    ld ($2000),a
    ret
adderend:

link:
    dw $D001,$D004,$D00B,$D00D,$C680,$C681,$C6AC,$D02B,$CC02,0
colours:
    dw $3400,$7FFF,$7FFF,$7FFF
title:
    db {text(TITLE)}
good:
    db {text(GOOD)}
bad:
    db {text(BAD)}
font:
    db {",".join(map(str, font))}
""", CODE)
    gb.write(BANK, CODE, code, expect=bytes(len(code)))
    # The bank is set with another address, as one_way would lead this through the routine in
    # RAM, which may be what is broken. The stack stays as it was.
    door, _ = assemble(f"""
    db $F3                  ; di: an interrupt sets a bank, too
    ld a,({NUMBER})
    ld ({SEEN}),a
    ld a,({SAMPLE})
    ld ({SEEN + 1}),a
    xor a
    ld ($3000),a
    ld a,{BANK}
    ld ($2000),a
    jp {CODE}""", DOOR)
    gb.write_free(0, DOOR, door)
    # Memory that is not there reads as $FF, which is a call of $38. Nothing else uses it.
    gb.write(0, 0x38, b"\xC3" + DOOR.to_bytes(2, "little"), expect=bytes(3))
    begin, _ = assemble(f"""
    db $F3                  ; di
    cp $11
    jp nz,{DOOR}
    xor a                   ; a console starts with anything in its memory
    ld ({SAVED}),a
    ld a,b                  ; a Game Boy Advance? $FF, or else 1
    rrca
    db $9F                  ; sbc a
    or 1""", START)
    assert len(begin) == 15
    gb.write(0, START, begin, expect=bytes.fromhex("00F3FE113E0020073CCB4028023EFF"))


def guard(gb):
    """interBankCall again, with a test of the word that holds the bank it goes back to. The
    flags in it are always clear, or only zero for bank 0. A wrong word is where some code
    returns to, and its low byte stands where the flags should. Besides, bank 0 is never the
    bank of code at $4000 and above. Seasons kept the flags of the caller; nothing needs them
    after a call. It takes several small gaps of bank 0. To be called before `one_way`."""
    ends = {CALL: f"""
    ldh a,($97)
    or a                    ; clear the flags
    push af
    ld a,e
    ldh ($97),a
    ld ($2222),a
    call {CALL + 22}
    push hl
    db $F8,2                ; ld hl,sp+2: the flags
    ld a,(hl)
    add a
    jr nz,{WRONG}
    jr {BACK}""", BACK: f"""
    pop hl
    pop af
    jp {SET - 3}""", SET - 3: f"""
    jp z,{ZERO}
    ldh ($97),a
    ld ($2222),a
    ret""", ZERO: f"""
    push hl
    db $F8,3                ; ld hl,sp+3: the high byte of where it returns to
    bit 6,(hl)
    jr {ZERO_2}""", ZERO_2: f"""
    pop hl
    jp z,{SET}
    db $FF"""}
    for at, code in ends.items():
        code, _ = assemble(code, at)
        old = bytes.fromhex("FA97FFF57BEA97FFEA2222CDA000F1EA97FFEA2222C9") if at == CALL else bytes(len(code))
        gb.write(0, at, code, expect=old)
    gb.write(0, WRONG, b"\xFF", expect=b"\xFF")


def number(gb):
    """Write into each bank which one it is, for the report: Seasons fills what it leaves of
    a bank with the number, new banks have zeros. A bank that is full keeps its data. The
    zeros become $FF, so that whoever gets into a wrong bank is here at once. With zeros the
    processor went on into video memory, and what it did there hid where the fault was."""
    for bank in range(1, len(gb.data) >> 14):
        start, end = bank << 14, (bank + 1) << 14
        used = len(gb.data[start:end].rstrip(b"\0")) + MARGIN
        if used < 0x4000:
            gb.data[start + used:end] = b"\xFF" * (0x4000 - used)
        if used < 0x4000 or set(gb.data[end - 8:end]) == {bank & 0x7F}:
            gb.data[start + NUMBER - 0x4000] = bank
