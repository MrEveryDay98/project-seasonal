"""Link walks in four directions only, as on the NES, if the settings ask for it.

Of two directions that are held at once the one pressed last counts; let go of it and the
other does again. This is about the player's own buttons: what the game itself makes Link
do stays as it is. As on the NES the boomerang can still be thrown and led diagonally.
"""
from . import items, options
from .asm import assemble

BUTTONS, LINK, AIM = 0x4097, 0x7E40, 0x7E00       # bank 5 twice, bank 6
UPRIGHT = items.STATE + 14                        # not zero: up or down was the last to be pressed


def install(gb):
    code, _ = assemble(f"""
    ld a,($C481)            ; wKeysPressed
    ld c,a
    ld a,({options.WALK})
    or a
    ret z
    ld hl,{UPRIGHT}
    ld a,c
    and $F0
    ret z
    and $30
    jr z,upright
    ld a,c
    and $C0
    jr z,level
    ld a,($C482)            ; wKeysJustPressed: which of the two is new?
    ld b,a
    and $C0
    jr z,not_upright
    ld a,b
    and $30
    jr z,upright
    jr as_before
not_upright:
    ld a,b
    and $30
    jr nz,level
as_before:
    ld a,(hl)
    or a
    jr z,level
upright:
    ld (hl),1
    ld a,$CF
    jr only
level:
    ld (hl),0
    ld a,$3F
only:
    and c
    ld c,a
    ret""", LINK)
    gb.write_free(5, LINK, code)
    gb.write(5, BUTTONS, b"\xCD" + LINK.to_bytes(2, "little") + b"\0", expect=b"\xFA\x81\xC4\x4F")

    code, _ = assemble(f"""
    ld a,({options.WALK})
    or a
    jr z,plain
    ld a,($CC47)            ; wLinkAngle
    inc a
    jr z,plain              ; none, or he is not to be steered now
    ld a,($C481)
    and $F0
    swap a
    push hl
    ld hl,angles
    db $D7                  ; rst $10: hl += a
    ld a,(hl)
    pop hl
    cp $FF
    ret nz
plain:
    ld a,($CC47)
    ret
angles: db $FF,$08,$18,$FF,$00,$04,$1C,$FF,$10,$0C,$14,$FF,$FF,$FF,$FF,$FF
""", AIM)
    gb.write_free(6, AIM, code)
    for at in 0x4E3E, 0x4E60:                      # a boomerang thrown, and Seasons' better one led
        gb.write(6, at, b"\xCD" + AIM.to_bytes(2, "little"), expect=b"\xFA\x47\xCC")
