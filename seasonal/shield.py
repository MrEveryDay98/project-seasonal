"""Link always carries a shield, as on the NES: it is no item for a button.

It stops shots that come from the side he faces while his hands are free, and nothing else:
a monster that walks into it hurts him, and so does a Darknut's sword. In Seasons both bump
off. Which shots each shield stops is still Seasons' own table, but for a Lynel's beam, which
the magical one stops on the NES. A new file has the small one; a Like Like eats the magical
one and leaves the small one.

While he swings his sword nothing is stopped, as on the NES: the shield is down, and the
blade does not knock shots out of the air as it does in Seasons.
"""
from .asm import assemble

BANK, CODE = 0x5D, 0x4100                  # shared with the settings
TREASURE = 1
OWNED, LEVEL, UP = 0xC692, 0xC6A9, 0xCC89
MODES = 0x6A90                             # and what happens then, 32 bytes a kind
BEAM, BLADE = 0x1B, 0x1D                   # a Lynel's beam, and the sword a monster holds
SHOTS_MEET = 0x6940                        # bank 7: what each kind of shot takes notice of, a bit each


def install(gb):
    code, _ = assemble(f"""
    xor a
    ld ({UP}),a
    ld a,($CC00)            ; one place of the bag a frame: older files may have a shield there
    and $1F
    cp 18
    jr nc,bag_done
    add a,$80
    ld l,a
    ld h,$C6
    ld a,(hl)
    cp {TREASURE}
    jr nz,bag_done
    ld (hl),0
    ld a,$FF
    ld ($CBEA),a            ; and draw the top of the screen again
bag_done:
    ld hl,{OWNED}
    bit {TREASURE},(hl)
    jr nz,owned
    set {TREASURE},(hl)
    ld a,1
    ld ({LEVEL}),a
owned:
    ld a,($CC78)            ; swimming
    ld hl,$CC75             ; or carrying something
    or (hl)
    ret nz
    ld a,($CC48)            ; or riding
    rrca
    ret c
    ld a,($CCAF)            ; or whirled about
    rlca
    ret c
    ld hl,$D200
hands:                      ; or using an item
    ld a,(hl)
    or a
    ret nz
    inc h
    ld a,h
    cp $D6
    jr nz,hands
    ld a,({LEVEL})
    ld ({UP}),a
    ret""", CODE)
    gb.write(BANK, CODE, code)
    stub, _ = assemble(f"ld hl,{CODE}\n ld e,{BANK}\n jp $008A", 0x7FA9)
    gb.write_free(6, 0x7FA9, stub)
    gb.write(6, 0x4865, b"\xCD\xA9\x7F\0", expect=b"\xAF\xEA\x89\xCC")
    # A shot has to come at the shield. Seasons only asks if it touches it, and one from
    # the side can do so before it reaches Link. Now: more than a quarter turn from the way
    # he faces, unless it does not fly at all.
    facing, _ = assemble(f"""
    ldh a,($AC)             ; what touches him: a monster's body, or a shot ($C0)?
    cp $C0
    ld a,0
    ret nz                  ; no shield stops a body
    ld e,$D0                ; speed
    ld a,(de)
    or a
    jr z,up
    ld e,$C9                ; angle, 32 to a full turn
    ld a,(de)
    cp 32
    jr nc,up
    ld e,a
    ld a,($D008)            ; the way Link faces, 0 to 3
    add a,a
    add a,a
    add a,a
    cpl
    inc a
    add a,e
    and 31
    sub 9
    cp 15
    ld a,0
    ret nc
up:
    ld a,({UP})
    ret""", 0x7F40)
    gb.write_free(7, 0x7F40, facing)
    gb.write(7, 0x42B4, b"\xCD\x40\x7F", expect=b"\xFA\x89\xCC")
    # Rocks, arrows and bones only meet Link and his shield, not what he has in his hands
    for shot in (0x18, 0x1A, 0x1C):
        gb.write(7, SHOTS_MEET + 4 * shot, b"\x0F\0\0\0", expect=b"\xFF\x11\0\0")
    # One bit for Link himself, then one for each shield
    meets = gb.read(7, SHOTS_MEET + 4 * BEAM, 1)[0]
    gb.write(7, SHOTS_MEET + 4 * BEAM, bytes([meets | 4]), expect=b"\x09")
    row = MODES + 32 * 0x66                    # what a beam does with each thing it meets
    gb.write(7, row + 2, gb.read(7, row + 3, 1), expect=b"\0")
    gb.write(7, SHOTS_MEET + 4 * BLADE, b"\xF1", expect=b"\xFF")
    # He looks as he does with a shield on his arm, not as if he held it out all the time
    gb.write(6, 0x45AC, b"\x18", expect=b"\x28")
    gb.write(6, 0x45E2, b"\x18\x0C", expect=b"\xFA\x81")
    # It never goes into the bag
    skip, _ = assemble(f"ldh a,($8B)\n cp {TREASURE}\n ret z\n jp $46BC", 0x7FF0)
    gb.write_free(0x3F, 0x7FF0, skip)
    give = gb.read(0x3F, 0x4501, 16).index(b"\xCD\xBC\x46") + 0x4501
    gb.write(0x3F, give, b"\xCD\xF0\x7F")
    # A Like Like has eaten something only if it was the magical one
    gb.write(0x0C, 0x5DC9, b"\xFA" + LEVEL.to_bytes(2, "little") + b"\xFE\x02\x38",
             expect=b"\x3E\x01\xCD\x17\x17\x30")
