"""The sword as on the NES, if the settings ask for it: a thrust straight ahead.

Link lunges, the sword is out for eight frames and comes back; at full health it lets go
of its beam then, whichever sword it is. Holding the button does not charge it, so there
is no spin either. Seasons has the poses and the straight sword already: it uses them
when a sword that is held ready meets a wall.
"""
from . import options
from .asm import assemble

FREE = 0x7FC8                              # bank 6
BEFORE, OUT, BACK = 0x06, 0x44, 0x26       # Seasons' numbers for where the sword is, and:
#   $40: cut grass and such now, $20: let go of the beam now, $80: the end
LUNGE = 0xB4                               # of Link's pictures, the one with his arm out


def install(gb):
    code, at = assemble(f"""
start:                      ; what the sword does first; it ends with the animation of a swing
    call $52E2
    ld a,({options.SWORD})
    or a
    ret z
    ld hl,thrust_at
    jp $4428
held:                       ; is the button still down?
    ld a,({options.SWORD})
    cp 1
    jp nz,$53E8
    dec a
    ret
beam:                       ; no carry if this sword has a beam
    ld a,({options.SWORD})
    or a
    ret nz
    ld a,($C6AC)
    cp 2
    ret
thrust_at: dw thrust
thrust:
    db 4,{LUNGE},{BEFORE}
    db 8,{LUNGE},{OUT}
    db 2,{LUNGE},{BACK}
    db $7F,{LUNGE},{BEFORE | 0x80}
""", FREE)
    gb.write_free(6, FREE, code)

    def call(name):
        return b"\xCD" + at[name].to_bytes(2, "little")
    gb.write(6, 0x4AE4, call("start"), expect=b"\xCD\xE2\x52")
    gb.write(6, 0x4B26, call("held"), expect=b"\xCD\xE8\x53")
    gb.write(6, 0x4B0F, call("beam") + b"\0\0", expect=b"\xFA\xAC\xC6\xFE\x02")
