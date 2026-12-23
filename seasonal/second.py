"""What the monsters of the second quest do besides.

Red Bubbles take the sword away until a blue one is touched, or until something fills all
of Link's hearts; both colours are new, so the ordinary Bubble flashes, as on the NES. Ropes
flash as well and stand four times as much. Stalfos throw bones, as one of Seasons' own
kinds does: on the NES it is swords, and so it is with the NES graphics.
"""
from .asm import assemble

SWORD_LOST = 0xCC74                      # frames until Link can use it again
FOR_GOOD = 0xFF                          # our addition: until he gets it back
BUBBLE, ROPE = 0x15, 0x10
BLUE, RED = 1, 2                         # subids of the Bubble, and Seasons' palettes
DATA = 0x3F, 0x5D71                      # four bytes for each enemy, see foes.py
TOUGH = 0x1E                             # as TOUGHNESS: hurts the same, stands 8 instead of 2
TOUGHNESS = 0x0A
MONSTERS, MONSTERS_AT = 0x0C, 0x7F80     # their bank, and room there with any boss art

CREATURES = f"""
touched:                    ; by a Bubble
    ld e,$82
    ld a,(de)
    or a
    ld hl,{SWORD_LOST}
    jr nz,coloured
    ld a,(hl)
    inc a
    ret z                   ; it is gone already
    ld (hl),180
    ret
coloured:
    cp {RED}
    ld a,{FOR_GOOD}
    jr z,given
    xor a
given:
    ld (hl),a
    ret

born:                       ; a Bubble: a = its speed
    call set_speed
    ld e,$82
    ld a,(de)
    or a
    call nz,dye
    jp $1E27                ; objectSetVisible82
moved:
    ld e,$82
    ld a,(de)
    or a
    call z,flash
    jp $275F                ; enemyAnimate

rope:
    push af                 ; what has happened to it
    call flash
    pop af
    jp hazards

flash:                      ; all four colours of the NES
    ld a,($CC00)            ; wFrameCounter
    rrca
    and 3
dye:
    ld c,a
    ld h,d
    ld l,$9B                ; the palette it has by nature
    ld a,(hl)
    and $F8
    or c
    ld b,(hl)
    ld (hl+),a
    ld c,a
    ld a,(hl)               ; and the one it shows: another if it is hurt
    cp b
    ret nz
    ld (hl),c
    ret
"""


def install(gb):
    def call(at):
        return b"\xCD" + at.to_bytes(2, "little")

    def jump(at):
        return b"\xC3" + at.to_bytes(2, "little")
    code, at = assemble(CREATURES, MONSTERS_AT, dict(set_speed=0x4364, hazards=0x5018))
    gb.write_free(MONSTERS, MONSTERS_AT, code)
    gb.write(MONSTERS, 0x5367, call(at["touched"]) + bytes(2), expect=b"\x3E\xB4\xEA\x74\xCC")
    gb.write(MONSTERS, 0x538C, jump(at["born"]) + bytes(3), expect=b"\xCD\x64\x43\xC3\x27\x1E")
    gb.write(MONSTERS, 0x539F, jump(at["moved"]), expect=jump(0x275F))
    gb.write(MONSTERS, 0x4E2A, call(at["rope"]), expect=call(0x5018))
    gb.write(DATA[0], DATA[1] + 4 * ROPE + 2, bytes([TOUGH]), expect=bytes([TOUGHNESS]))
    # Stalfos: what only their third kind did, the first does now
    gb.write(0x0D, 0x463E, b"\0", expect=b"\x02")

    # The count of frames stands still at FOR_GOOD
    count, _ = assemble(f"""
        ld hl,{SWORD_LOST}
        ld a,(hl)
        dec a
        cp {FOR_GOOD - 1}
        ret nc
        ld (hl),a
        ret""", 0x78D0)
    gb.write_free(6, 0x78D0, count)
    gb.write(6, 0x4869, call(0x78D0) + bytes(5), expect=b"\x21\x74\xCC\x7E\xB7\x28\x01\x35")
    # A potion gives the sword back. The call here is to what items.py has made of using it.
    drink = gb.read(6, 0x46E8, 3)
    if drink[0] != 0xCD:
        raise ValueError("the potions come first")
    potion, _ = assemble(f"""
        call {int.from_bytes(drink[1:], "little")}
        xor a
        ld ({SWORD_LOST}),a
        ret""", 0x78E0)
    gb.write_free(6, 0x78E0, potion)
    gb.write(6, 0x46E8, call(0x78E0))
    # and the fairy at the pond, who has something to do then even if Link is well
    fairy, at = assemble(f"""
    ill:
        ld a,({SWORD_LOST})
        inc a
        jr nz,hearts
        inc a
        ret
    hearts:
        ld hl,$C6A2             ; wLinkHealth
        ld a,(hl+)
        cp (hl)
        ret
    heal:
        push af
        xor a
        ld ({SWORD_LOST}),a
        pop af
        jp $16EB                ; giveTreasure""", 0x7B80)
    gb.write_free(0x0D, 0x7B80, fairy)
    where = 0x5000 + gb.read(0x0D, 0x5000, 0x100).index(b"\x21\xA2\xC6\x2A\xBE")
    gb.write(0x0D, where, call(at["ill"]) + bytes(2))
    gb.write(0x0D, 0x50D8, call(at["heal"]), expect=call(0x16EB))
