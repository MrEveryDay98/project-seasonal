"""Code of the dungeon bosses and other creatures that Seasons lacks or stages differently.

The game keeps its bosses in two ROM banks. We run them from copies of those
banks, in which the bosses we have no use for make way for ours; the helper
routines at the front of each bank stay where they were.
"""

from .options import MUSIC

# Which attack does what is a table of 32 effects (one per kind of weapon) for
# each "collision mode". These modes belonged to bosses that are gone.
SOFT, HARD, EYE, SILVER, FLAME = 0x08, 0x09, 0x0C, 0x42, 0x43

# Kinds of weapon, as the game numbers them. The arrows are ours: the game has
# none for the player.
ARROW, SILVER_ARROW = 0x10, 0x11
SWORDS = (4, 5, 6, 7, 8, 9, 0x0A, 0x0B, 0x19)
ROD, BOMB = 0x0C, 0x17

# Engine routines and variables
ENGINE = dict(
    random=0x042F, palette=0x04E7, sound=0x0C74, collisions_at=0x14A5, room_flags=0x1956,
    collided=0x1C07, set_z=0x2358, show0=0x1E15, show1=0x1E1E, show2=0x1E27, show3=0x1E30,
    fly1=0x1DFA, fly2=0x1E03, hide=0x1E39, aim=0x1E52, aim_at=0x1E62, fall=0x1F04,
    apply_speed=0x1FDB, slots=0x20B5, copy_pos=0x21FD, find_item=0x2274, next_item=0x227B,
    uncount=0x249F, puff=0x24AD, animate=0x275F, animation=0x2772, die_quietly=0x27C2,
    die=0x27CE, spawn=0x2E08, spawn_uncounted=0x2E15, delete=0x2E28, mark_killed=0x30E3,
    free_part=0x3EA7,
    knockback=0x400A, bounce=0x42DE, dec1=0x439A, dec2=0x43A3, cardinal=0x43B4,
    any_cardinal=0x43C6, any_angle=0x43CF, projectile=0x437C, flicker=0x441F,
    boss_dead=0x450F, boss_init=0x4565,
    enemies=0xCC30, frame=0xCC00, music=0xCC51, music2=0xCC62, doors=0xCCAD, playing=0xCCA7,
    la_old=0xFF8F,             # scratch
    music_setting=MUSIC,
)
MUS_BOSS, STOP_MUSIC, SND_HURT, SND_DEAD, SND_TELEPORT = 0x2E, 0xF0, 0x63, 0x67, 0x8D
SPIT = 0x31                # a fireball aimed at the player

# In place of the routine that locks the player in and walks him to his place:
# what the boss must do in any room. One that was beaten before does not come
# back. `a` is the enemy whose extra graphics to load (bit 7: none), `b` a palette.
INIT = """
        bit 7,a
        jr nz,no_gfx
        ld ($cc1c),a
no_gfx: ld a,b
        or a
        call nz,palette
        ldh a,($ad)              ; the game also enters here
        ld d,a
        call room_flags
        bit 7,(hl)
        jr nz,beaten
        ld a,(music_setting)     ; the NES has no other music for bosses
        dec a
        ld a,$f0                 ; stop the music
        call nz,sound
        ld a,$ff
        ld (music),a
        ret
beaten: pop hl                   ; and do not return to the caller
        call uncount
        jp delete
"""

SHARED = """
; Is any other like this one still alive? Those that count have bit 6 of their
; subid set, or are placed with subid 0. Returns z if not.
alone:  ld e,$81
        ld a,(de)
        ld c,a
        ld h,$d0
al1:    ld a,h
        cp d
        jr z,al2
        ld l,$80
        ld a,(hl+)
        or a
        jr z,al2
        ld a,(hl+)
        cp c
        jr nz,al2
        ld a,(hl)
        or a
        jr z,other
        bit 6,a
        jr nz,other
al2:    inc h
        ld a,h
        cp $e0
        jr c,al1
        xor a
        ret
other:  or h
        ret

; In the boss's last moment: remember that the room is won.
killed: call alone
        jr nz,more
        call room_flags
        set 7,(hl)
        jp mark_killed
more:   call mark_killed
        pop hl                   ; the music plays on
        jp delete

; The last of several goes out like a boss, the others like any monster.
dead:   ld e,$a4
        ld a,(de)
        or a
        jp z,boss_dead
        call alone
        jp z,boss_dead
        jp die

; Wait for the doors to shut, then start the fight in the next state.
wait:   ld a,(doors)
        or a
        ret nz
        ld h,d
        ld l,$84
        inc (hl)
        ld a,$2e                 ; boss music
        ld (music),a
        jp sound

; z if the square at b,c (y,x) is floor inside the room
floor:  ld a,b
        sub $20
        cp $70
        jr nc,wall
        ld a,c
        sub $20
        cp $b0
        jr nc,wall
        jp collisions_at
wall:   or 1
        ret

; Turn an object that flies about over the walls back into the room
inside: ld h,d
        ld l,$8b
        ld a,(hl)
        cp $38
        ld c,$10
        jr c,in_turn
        cp $79
        ld c,0
        jr nc,in_turn
        ld l,$8d
        ld a,(hl)
        cp $40
        ld c,$08
        jr c,in_turn
        cp $b1
        ld c,$18
        ret c
in_turn:
        ld l,$89
        ld (hl),c
        ret

; a = b * sine of c (128 to the circle); keeps c and hl
sine:
        push hl
        push de
        ld hl,sines
        ld e,c
        ld d,0
        add hl,de
        ld a,(hl)
        jr si_go
; a = a * b / 128
scale:  push hl
        push de
        ld d,0
si_go:  ld e,b
        ld b,a
        bit 7,a
        jr z,si_1
        cpl
        inc a
si_1:  ld h,a
        ld l,0
        push bc
        ld b,8
si_2:  add hl,hl
        jr nc,si_3
        add hl,de
si_3:  dec b
        jr nz,si_2
        pop bc
        add hl,hl
        ld a,h
        bit 7,b
        jr z,si_4
        cpl
        inc a
si_4:  pop de
        pop hl
        ret
"""


def dw(*names):
    return "\n        dw ".join(("", *names)) + "\n"


# -- ids $70 and up -----------------------------------------------------------

VIRE = """
vire:   jr z,vi_ok
        sub 3
        ret c
        jp z,die
        dec a
        jp nz,knockback
        ld e,$aa                 ; what hit it?
        ld a,(de)
        and $7f
        cp $15
        jr z,vi_ok
        cp $16
        jr z,vi_ok
        cp 4
        jr c,vi_ok
        ld b,2                   ; a blow that does not kill makes two Keese of it
vi_split:
        call spawn
        jr nz,vi_gone
        ld (hl),$32
        inc l
        ld (hl),0
        call copy_pos
        ld a,b
        swap a
        sub $18
        ld l,$8d
        add (hl)
        ld (hl),a
        dec b
        jr nz,vi_split
vi_gone:
        call puff
        call uncount
        jp delete
vi_ok:  ld h,d
        ld l,$84
        ld a,(hl)
        or a
        jr nz,vi_run
        ld (hl),8
        ld l,$90
        ld (hl),$1e              ; speed .75
        call any_cardinal
        call fly2
vi_run: call animate
        ld c,$20
        call fall
        jr nz,vi_air
        ld (hl),$fe              ; hop again
        dec l
        ld (hl),$80
        ld a,($ccf0)             ; is there bait?
        or a
        jr z,vi_free
        ldh a,($b0)
        ld b,a
        ldh a,($b1)
        ld c,a
        call aim_at
        add 4
        and $18
        ld e,$89
        ld (de),a
        jr vi_air
vi_free:
        call random
        and 3
        jr z,vi_turn
        cp 1
        jr nz,vi_air
        call cardinal
        jr vi_air
vi_turn:
        call any_cardinal
vi_air: call bounce
        jp apply_speed
"""

DIGDOGGER = f"""
dig:    jr z,di_ok
        cp 3
        jp z,dead
di_ok:  ld h,d
        ld l,$84
        ld a,(hl)
        sub 8
        jr nc,di_go
        ld l,$82
        bit 6,(hl)
        jp nz,di_child
        ld a,$7c
        ld b,$84
        call boss_init
        ld h,d
        ld l,$84
        ld (hl),8
        ld l,$a5
        ld (hl),{HARD}
        inc l
        ld (hl),$0c
        inc l
        ld (hl),$0e
        inc l
        ld (hl),$fc
        ld l,$90
        ld (hl),$14              ; speed .5
        call any_angle
        jp show2
di_go:  db $c7
        dw wait,di_roam,di_shrink,di_small

di_roam:
        ld a,(playing)
        or a
        jr nz,di_flute
di_move:
        call dec1
        jr nz,di_on
        ld (hl),40
        call random
        and 3
        jr z,di_on
        sub 2                    ; veer a little, or not
        add a
        ld e,$89
        ld h,d
        ld l,e
        add (hl)
        and $1f
        ld (de),a
di_on:  call bounce
        call apply_speed
        jp animate
di_flute:
        ld h,d
        ld l,$84
        inc (hl)
        ld l,$86
        ld (hl),70
        ld l,$a4
        res 7,(hl)
        ld a,$67
        jp sound
di_shrink:
        call dec1
        jp nz,flicker
        ld l,$82
        ld b,(hl)
di_more:
        call spawn
        jr nz,di_out
        ld (hl),$7c
        inc l
        ld (hl),$40
        call copy_pos
        dec b
        jr nz,di_more
di_out: call puff
        call uncount
        jp delete

di_child:
        ld l,$84
        ld (hl),11
        ld l,$90
        ld (hl),$28              ; speed 1
        ld l,$a5
        ld (hl),{SOFT}
        inc l
        ld (hl),7
        inc l
        ld (hl),7
        inc l
        ld (hl),$fc
        inc l
        ld (hl),12
        call any_angle
        ld a,6
        call animation
        jp show2
di_small:
        call random
        and $1f
        jr nz,di_move
        call any_angle
        jp di_move
"""

GOHMA = f"""
gohma:  jr z,go_ok
        cp 3
        jr z,go_hit
        cp 4
        jr nz,go_ok
go_hit: ld h,d
        ld l,$b2                 ; already falling apart?
        ld a,(hl)
        or a
        jp nz,boss_dead
        ld l,$aa
        ld a,(hl)
        cp ${0x80 | ARROW:02x}
        jr z,go_arrow
        cp ${0x80 | SILVER_ARROW:02x}
        jr nz,go_ok
go_arrow:
        ld l,$a5
        ld a,(hl)
        cp {EYE}
        jr nz,go_ok
        ld l,$b0
        dec (hl)
        jr nz,go_live
        ld l,$a9
        ld (hl),0
        ld l,$b2
        ld (hl),1
        jp boss_dead
go_live:
        ld l,$a9
        ld (hl),$7f
        ld l,$a4
        set 7,(hl)
go_ok:  ld h,d
        ld l,$84
        ld a,(hl)
        sub 8
        jr nc,go_go
        ld a,$7b
        ld b,0
        call boss_init
        ld h,d
        ld l,$84
        ld (hl),8
        ld l,$82
        ld a,(hl)
        and 1
        ld b,1
        ld c,2                   ; the red one falls to one arrow
        jr z,go_red
        ld b,3
        ld c,1
go_red: ld l,$b0
        ld (hl),b
        ld l,$9b
        ld (hl),c
        inc l
        ld (hl),c
        ld l,$a9
        ld (hl),$7f
        ld l,$90
        ld (hl),$14
        ld l,$b1
        ld (hl),100
        ld l,$a5
        ld (hl),{HARD}
        inc l
        ld (hl),8
        inc l
        ld (hl),$10
        inc l
        ld (hl),$fc
        ld l,$86
        ld (hl),1
        ld a,2
        call animation
        jp show2
go_go:  db $c7
        dw wait,go_walk

go_walk:
        call dec1
        jr nz,go_eye
        call random
        and $1f
        add 40
        ld e,$86
        ld (de),a
        call any_cardinal
        call go_look
go_eye: ld h,d
        ld l,$b1                 ; the eye opens for a while, then shuts
        dec (hl)
        jr nz,go_spit
        ld l,$b3
        ld a,(hl)
        xor 4
        ld (hl),a
        ld l,$b1
        ld (hl),130
        jr z,go_shut
        ld (hl),90
go_shut:
        call go_look
go_spit:
        call dec2
        jr nz,go_mode
        ld (hl),75
        ld b,{SPIT}
        call projectile
go_mode:
        ld h,d
        ld l,$a1                 ; the picture tells whether the eye shows
        ld a,(hl)
        rlca
        ld a,{HARD}
        jr nc,go_set
        ld a,{EYE}
go_set: ld l,$a5
        ld (hl),a
        ld l,$8b                 ; stay well inside the room
        ld a,(hl)
        cp $30
        ld c,$10
        jr c,go_back
        cp $78
        ld c,0
        jr nc,go_back
        ld l,$8d
        ld a,(hl)
        cp $40
        ld c,$08
        jr c,go_back
        cp $b0
        ld c,$18
        jr c,go_step
go_back:
        ld l,$89
        ld (hl),c
go_step:
        call apply_speed
        jp animate
go_look:
        ld h,d
        ld l,$b3
        ld e,$89
        ld a,(de)
        swap a
        rlca
        and 2
        add (hl)
        add 2
        jp animation
"""

LANMOLA = f"""
; The head moves the whole worm: every 8 pixels each piece takes over the way
; the one before it went. `direction` is 0-3, or $ff while still under the head.
lan:    ld b,a
        ld e,$82
        ld a,(de)
        rlca
        jp c,la_seg
        ld a,b
        cp 3
        jr nz,la_ok
        ld h,d
        call la_wound
la_ok:  ld h,d
        ld l,$84
        ld a,(hl)
        sub 8
        jr nc,la_go

        ld a,$ff
        ld b,0
        call boss_init
        ld b,4
        call slots
        ret nz
        ld h,d
        ld l,$82
        set 6,(hl)
        ld l,$84
        ld (hl),8
        ld l,$b4
        ld (hl),4
        ld l,$88
        ld (hl),$ff
        ld e,$b0
        ld b,4
la_grow:
        call spawn_uncounted
        ld (hl),$71
        inc l
        ld (hl),$80
        ld a,h
        ld (de),a
        inc e
        push de
        call copy_pos
        pop de
        ld l,$97
        ld (hl),d
        dec l
        ld (hl),$80
        ld l,$88
        ld (hl),$ff
        dec b
        jr nz,la_grow
        call la_paint
        jp show1

la_go:  db $c7
        dw wait,la_move,dead

; Paint the pieces red or blue and set their health
la_paint:
        ld e,$82
        ld a,(de)
        and 1
        ld c,1
        jr nz,la_blue
        inc c
la_blue:
        ld h,d
        call la_dye
        ld e,$b0
        ld b,4
la_p1:  ld a,(de)
        ld h,a
        call la_dye
        inc e
        dec b
        jr nz,la_p1
        ret
la_dye: ld l,$b8                 ; the game overwrites the palette once, so keep it
        ld (hl),c
        ld l,$9b
        ld (hl),c
        inc l
        ld (hl),c
        ld l,$a9
        ld (hl),3
        ret

la_seg: ld a,b
        cp 3
        jr nz,la_s1
        ld h,d
        call la_wound
        ld e,$97
        ld a,(de)
        ld h,a
        ld l,$b5
        inc (hl)
la_s1:  ld h,d
        ld l,$97                 ; gone with the head
        ld h,(hl)
        ld l,$81
        ld a,(hl)
        cp $71
        jp nz,delete
        ld h,d
        ld l,$84
        ld a,(hl)
        cp 12
        jr z,la_cut
        cp 9
        jr z,la_sa
        ld (hl),9
        ld l,$b8
        ld c,(hl)
        call la_dye
        ld l,$a5
        ld (hl),{SOFT}
        inc l
        ld (hl),6
        inc l
        ld (hl),6
        inc l
        ld (hl),$fc
        ld a,LAN_BODY
        call animation
        call show2
la_sa:  jp animate
la_cut: call puff
        ld a,$73
        call sound
        jp delete

; A piece (h) has taken enough: mend it and let the head know
la_wound:
        ld l,$a9
        ld (hl),3
        ld l,$a4
        set 7,(hl)
        ld l,$ab
        ld (hl),$20
        ld l,$b5
        ld a,h
        cp d
        ret nz
        ld e,$82
        ld a,(de)
        rlca
        ret c
        inc (hl)
        ret

la_move:
        ld h,d
        ld l,$a5
        ld (hl),{SOFT}
        ld l,$b5
        ld a,(hl)
        or a
        jr z,la_run
        dec (hl)
        dec l
        ld a,(hl)
        or a
        jr z,la_end
        dec (hl)                 ; drop the last piece
        dec a
        add $b0
        ld l,a
        ld h,(hl)
        ld l,$84
        ld (hl),12
        jr la_run
la_end: ld l,$a9
        ld (hl),0
        ld l,$84
        inc (hl)
        jp dead

la_run: call la_step
        ld e,$82
        ld a,(de)
        rrca
        call c,la_step
        jp animate

la_step:
        ld h,d
        ld l,$b6
        ld a,(hl)
        or a
        jr nz,la_slide
        ld (hl),8
        ld l,$8b                 ; at a square's middle: which way now?
        ld a,(hl)
        and $0f
        cp 8
        jr nz,la_half
        ld l,$8d
        ld a,(hl)
        and $0f
        cp 8
        jr nz,la_half
        call la_shift
        call la_turn
        jr la_slide
la_half:
        call la_shift
la_slide:
        ld h,d
        ld l,$b6
        dec (hl)
        call la_nudge
        ld e,$b4
        ld a,(de)
        or a
        ret z
        ld b,a
        ld e,$b0
la_sl1: ld a,(de)
        ld h,a
        call la_nudge
        inc e
        dec b
        jr nz,la_sl1
        ret
la_nudge:                        ; move piece h one pixel
        ld l,$88
        ld a,(hl)
        cp 4
        ret nc
        ld l,$8b
        or a
        jr z,la_dec
        cp 2
        jr z,la_inc
        ld l,$8d
        cp 1
        jr z,la_inc
la_dec: dec (hl)
        ret
la_inc: inc (hl)
        ret

la_shift:                        ; pass the ways down to the tail
        ld e,$88
        ld a,(de)
        ld c,a
        ld e,$b0
        ld b,4
la_sh1: ld a,(de)
        ld h,a
        ld l,$81
        ld a,(hl)
        cp $71
        ret nz
        ld l,$88
        ld a,(hl)
        ld (hl),c
        ld c,a
        inc e
        dec b
        jr nz,la_sh1
        ret

la_turn:
        ld e,$88
        ld a,(de)
        ld (la_old),a
        call random
        and 1
        jr z,la_new
        ld a,(la_old)            ; as before, if it can
        cp 4
        jr nc,la_new
        call la_free
        jr z,la_take
la_new: ld b,12
la_try: push bc
        call random
        and 3
        ld c,a
        ld a,(la_old)
        cp 4
        jr nc,la_t1
        xor 2
        cp c
        jr z,la_no               ; never straight back
la_t1:  ld a,c
        call la_free
        jr z,la_yes
la_no:  pop bc
        dec b
        jr nz,la_try
        ld a,(la_old)            ; a dead end
        xor 2
        and 3
        jr la_take
la_yes: pop bc
la_take:
        ld e,$88
        ld (de),a
        jp animation

; z if the next square in way a is free; keeps a
la_free:
        push af
        add a
        ld hl,la_ways
        add l
        ld l,a
        jr nc,la_f1
        inc h
la_f1:  ld e,$8b
        ld a,(de)
        add (hl)
        ld b,a
        inc hl
        ld e,$8d
        ld a,(de)
        add (hl)
        ld c,a
        call floor
        jr nz,la_f2
        pop af
        ld b,a
        xor a
        ld a,b
        ret
la_f2:  pop af
        ld b,a
        or $80
        ld a,b
        ret
la_ways:
        db $f0,0,0,$10,$10,0,0,$f0
"""

PATRA = f"""
; Eight small eyes circle a large one, which cannot be hurt before they are gone.
; b0 turn, b1/b2 radius across and down, b3 time, b4 eyes left, b5/b6 radius wanted
pat:    ld b,a
        ld e,$82
        ld a,(de)
        rlca
        jp c,pa_eye
        ld a,b
        cp 3
        jp z,boss_dead
        ld h,d
        ld l,$84
        ld a,(hl)
        sub 8
        jr nc,pa_go

        ld b,8
        call slots
        ret nz
        ld a,$ff
        ld b,0
        call boss_init
        ld h,d
        ld l,$84
        ld (hl),8
        ld l,$b4
        ld (hl),8
        ld l,$90
        ld (hl),$14
        ld l,$a5
        ld (hl),{HARD}
        inc l
        ld (hl),$0a
        inc l
        ld (hl),$0a
        inc l
        ld (hl),$fc
        inc l
        ld (hl),18
        call pa_widths
        ld b,8
pa_make:
        call spawn_uncounted
        ld (hl),$72
        inc l
        ld a,b
        dec a
        swap a
        or $80
        ld (hl),a                ; its place in the ring, sixteen steps apart
        call copy_pos
        ld l,$97
        ld (hl),d
        dec l
        ld (hl),$80
        dec b
        jr nz,pa_make
        call any_angle
        ld a,PATRA_BODY
        call animation
        jp fly2

pa_go:  db $c7
        dw wait,pa_fly

; Radii of the plain ring: wide for one kind, narrow for the other
pa_widths:
        ld h,d
        ld l,$82
        ld a,(hl)
        or a
        ld a,44
        jr z,pa_w1
        ld a,24
pa_w1:  ld l,$b1
        ld (hl+),a
        ld (hl),a
        ld l,$b5
        ld (hl+),a
        ld (hl),a
        ret

pa_fly: ld h,d
        ld l,$b0
        inc (hl)
        ld a,(frame)
        rrca
        jr c,pa_steer
        ld l,$b3
        inc (hl)
        jr nz,pa_ring
        ld l,$b7                 ; time for the other dance
        ld a,(hl)
        xor 1
        ld (hl),a
        call pa_wish
pa_ring:
        ld h,d
        ld l,$b1                 ; both radii drift to what is wanted
        ld e,$b5
        call pa_drift
        ld l,$b2
        ld e,$b6
        call pa_drift
        ld l,$b7                 ; dance one of the wide kind: the ring flattens and swells
        bit 0,(hl)
        jr z,pa_steer
        ld l,$82
        bit 0,(hl)
        jr nz,pa_steer
        ld l,$b6
        ld a,(hl)
        ld l,$b2
        cp (hl)
        jr nz,pa_steer
        xor 56                   ; 44 and 20
        ld l,$b6
        ld (hl),a
pa_steer:
        call dec1
        jr nz,pa_edge
        ld (hl),50
        call any_angle
pa_edge:
        call inside
        ld h,d
        ld l,$b4
        ld a,(hl)
        or a
        jr nz,pa_hard
        ld l,$a5
        ld (hl),{SOFT}
pa_hard:
        call apply_speed
        jp animate

pa_wish:
        ld l,$82
        bit 0,(hl)
        jr nz,pa_narrow
        ld c,44
        ld b,44
        jr z,pa_w2
pa_narrow:
        ld l,$b7
        bit 0,(hl)
        ld b,24
        jr z,pa_w3
        ld b,48
pa_w3:  ld c,b
pa_w2:  ld l,$b5
        ld (hl),c
        inc l
        ld (hl),b
        ld a,(hl)
        ret
pa_drift:
        ld a,(de)
        cp (hl)
        ret z
        jr c,pa_less
        inc (hl)
        ret
pa_less:
        dec (hl)
        ret

pa_eye: ld e,$97
        ld a,(de)
        ld h,a
        ld l,$81
        ld a,(hl)
        cp $72
        jp nz,delete
        ld a,b
        cp 3
        jr nz,pa_live
        ld l,$b4
        dec (hl)
        jp die_quietly
pa_live:
        ld l,$84
        ld a,(hl)
        cp 8
        ld e,$84
        ld a,(de)
        jr nz,pa_place
        cp 9
        jr z,pa_place
        ld a,9
        ld (de),a
        push hl
        ld h,d
        ld l,$a5
        ld (hl),{SOFT}
        inc l
        ld (hl),5
        inc l
        ld (hl),5
        inc l
        ld (hl),$fc
        inc l
        ld (hl),4
        ld l,$9b
        ld a,CHILD_PALETTE
        ld (hl+),a
        ld (hl),a
        ld a,PATRA_CHILD
        call animation
        call show1
        pop hl
pa_place:
        ld e,$82
        ld a,(de)
        and $70
        ld l,$b0
        add (hl)
        and $7f
        ld c,a                   ; where in the circle
        ld l,$b2
        ld b,(hl)
        call sine
        ld l,$8b
        add (hl)
        ld e,l
        ld (de),a
        ld a,c
        add 32
        and $7f
        ld c,a
        ld l,$b1
        ld b,(hl)
        call sine
        ld l,$8d
        add (hl)
        ld e,l
        ld (de),a
        jp animate
"""

PEOPLE = f"""
; Zelda waits; the fires around her hurt, and those a sword can put out count.
zelda:  ld h,d
        ld l,$84
        ld a,(hl)
        or a
        jp nz,animate
        ld (hl),8
        ld l,$a4
        ld (hl),0
        jp show2

fire:   jr z,fi_ok
        cp 3
        jp z,die
fi_ok:  ld h,d
        ld l,$84
        ld a,(hl)
        or a
        jp nz,animate
        ld (hl),8
        ld l,$a4
        set 7,(hl)
        inc l
        ld (hl),{SOFT}
        inc l
        ld (hl),6
        inc l
        ld (hl),6
        inc l
        ld (hl),$fe
        inc l
        ld (hl),2
        ld l,$82
        bit 0,(hl)
        jp z,show2
        ld l,$a5
        ld (hl),{FLAME}
        jp show2
"""

# Two bombs in the mouth finish a Dodongo, as on the NES; the spikes it had to be
# thrown on are gone. It snaps up bombs in its path at any time.
DODONGO = """
do_ahead:                        ; is there floor ahead, short of the doorways?
        ld a,c
        sub $10
        cp $d0
        jr nc,do_no
        ld a,b
        sub $10
        cp $90
        jr nc,do_no
        call collisions_at
        scf
        ret z
do_no:  or a
        ret
do_walk:
        ld c,3                   ; the first bomb, then the second
        call find_item
        jr nz,do_none
        call $69b9
        jr z,do_eat
        call next_item
        jr nz,do_none
        call $69b9
        jr z,do_eat
do_none:
        jp dec2
do_eat: pop bc
        jp $6999
do_full:
        call dec2
        ret nz
        ld a,$63
        call sound
        ld h,d
        ld l,$b4
        inc (hl)
        ld a,(hl)
        cp 2
        jp c,$68eb               ; back on its feet
        ld l,$a9
        ld (hl),0
        ld l,$a4
        ld (hl),$79
        ret
"""

# Without all four heads Manhandla is dead; its core takes the body along.
MANHANDLA = """
ma_dead:
        ld l,$b1
        ld h,(hl)
        ld l,$a9
        ld (hl),0
        ret
"""


# -- ids below 8 ---------------------------------------------------------------

GLEEOK = f"""
; subid $10+n: the body, with n heads; $80+k: head k; $c0: a piece of neck.
; Body: b0 heads left. Head: b0 body, b1 its middle, b2 swing, b3 which way it swings,
; b4 height.
; Neck: b0 body, b1 head, b2 how far up (of 128).
gle:    ld b,a
        ld e,$82
        ld a,(de)
        cp $c0
        jp z,gl_neck
        rlca
        jp c,gl_head
        ld a,b
        cp 3
        jp z,boss_dead
        ld e,$84
        ld a,(de)
        sub 8
        jp nc,gl_go

        ld b,12
        call slots
        ret nz
        ld a,$06
        ld b,$87
        call boss_init
        ld h,d
        ld l,$84
        ld (hl),8
        ld l,$a5
        ld (hl),{HARD}
        inc l
        ld (hl),$0c
        inc l
        ld (hl),$0e
        ld l,$8b
        ld (hl),$28
        ld l,$8d
        ld (hl),$78
        ld l,$82
        ld a,(hl)
        and 7
        ld l,$b0
        ld (hl),a
        ld c,a                   ; heads to make
gl_make:
        dec c
        call spawn_uncounted
        ld (hl),$06
        inc l
        ld a,c
        or $80
        ld (hl),a
        ld l,$b0
        ld (hl),d
        ld a,c
        swap a
        add a
        ld l,$b2
        ld (hl),a                ; each at another point of its swing
        ld l,$b3
        ld a,c
        and 1
        ld (hl),a
        ld e,$b0                 ; where it hangs: 24 pixels apart, or 20
        ld a,(de)
        ld b,a
        push hl
        ld hl,gl_middles-1
        add l
        ld l,a
        jr nc,gl_m1
        inc h
gl_m1:  ld a,(hl)
        add l
        ld l,a
        jr nc,gl_m2
        inc h
gl_m2:  ld a,c
        add l
        ld l,a
        jr nc,gl_m3
        inc h
gl_m3:  ld a,(hl)
        pop hl
        ld l,$b1
        ld (hl),a
        ld a,b
        cp 4
        ld b,32                  ; three pieces of neck, or two if there are four heads
        ld a,$58
        jr nz,gl_n1
        ld b,43
        ld a,$4e
gl_n1:  ld l,$b4                 ; how low the head hangs
        ld (hl),a
         ld a,b
gl_nk:  push bc
        push af
        ld b,h
        call spawn_uncounted
        ld (hl),$06
        inc l
        ld (hl),$c0
        ld l,$b0
        ld (hl),d
        inc l
        ld (hl),b
        inc l
        pop af
        ld (hl),a
        ld h,b
        pop bc
        add b
        cp 120
        jr c,gl_nk
        ld a,c
        or a
        jr nz,gl_make
        ld a,3
        call animation
        jp show3
gl_middles:                      ; offsets to the rows, then the rows
        db gl_r1-gl_middles,gl_r2-gl_middles-1,gl_r3-gl_middles-2,gl_r4-gl_middles-3
gl_r1:  db $78
gl_r2:  db $6a,$86
gl_r3:  db $5e,$78,$92
gl_r4:  db $54,$6c,$84,$9c

gl_go:  db $c7
        dw wait,gl_body

gl_body:
        ld e,$b0
        ld a,(de)
        or a
        jp nz,animate
        ld h,d                   ; all heads are off
        ld l,$a9
        ld (hl),0
        jp boss_dead

; h = the body; deletes this piece if there is none, or if it is dying
gl_owner:
        ld e,$b0
        ld a,(de)
        ld h,a
        ld l,$81
        ld a,(hl)
        cp $06
        jr nz,gl_lost
        ld l,$a9
        ld a,(hl)
        or a
        ret nz
gl_lost:
        pop hl
        call puff
        jp delete

gl_head:
        call gl_owner
        ld e,$84
        ld a,(de)
        cp 11
        jp z,gl_loose
        cp 9
        jr z,gl_alive
        ld a,9
        ld (de),a
        ld h,d
        ld l,$a5
        ld (hl),{SOFT}
        inc l
        ld (hl),7
        inc l
        ld (hl),6
        inc l
        ld (hl),$fc
        inc l
        ld (hl),16
        call random
        ld e,$86
        ld (de),a
        call show1
        call gl_owner            ; h and b have been used for other things since
        ld b,0
gl_alive:
        ld a,b
        cp 3
        jr z,gl_off
        ld l,$84                 ; keep still until the fight begins
        ld a,(hl)
        cp 9
        jr nz,gl_sway
        ld h,d
        ld l,$b3
        ld a,(hl)
        ld l,$b2
        add a
        dec a                    ; one step this way or that
        cpl
        inc a
        add (hl)
        ld (hl),a
        ld l,$b0
        ld h,(hl)
gl_sway:
        ld e,$b2
        ld a,(de)
        and $7f
        ld c,a
        ld b,20
        call sine
        ld h,d
        ld l,$b1
        add (hl)
        ld l,$8d
        ld (hl),a
        ld a,c
        add a
        and $7f
        ld c,a
        ld b,12
        call sine
        ld h,d
        ld l,$b4
        add (hl)
        ld l,$8b
        ld (hl),a
        call dec1
        jr z,gl_breath
        ld a,(hl)
        cp 20
        ret nz
        xor a                    ; shut the mouth
        jp animation
gl_breath:
        call random
        and $7f
        add 90
        ld e,$86
        ld (de),a
        ld b,{SPIT}
        call projectile
        ld a,1
        call animation
        ld h,d
        ld l,$86
        ld a,(hl)
        and $e0
        add 45                   ; open for some 25 frames
        ld (hl),a
        ret

gl_off: ld l,$b0                 ; the head comes off and flies about
        dec (hl)
        ld h,d
        ld l,$84
        ld (hl),11
        ld l,$a9
        ld (hl),$7f
        ld l,$a5
        ld (hl),{FLAME}
        ld l,$a4
        set 7,(hl)
        ld l,$90
        ld (hl),$28
        ld l,$86
        ld (hl),60
        ld a,$67
        call sound
        call any_angle
        ld a,1
        call animation
        jp show0
gl_loose:
        call dec1
        jr nz,gl_fly
        ld (hl),80
        call any_angle
        ld b,{SPIT}
        call projectile
gl_fly: call inside
        call apply_speed
        jp animate

gl_neck:
        call gl_owner
        ld e,$b1
        ld a,(de)
        ld h,a
        ld l,$84
        ld a,(hl)
        cp 11
        jp z,delete              ; its head is off
        ld e,$84
        ld a,(de)
        cp 9
        jr z,gl_bend
        ld a,9
        ld (de),a
        ld e,$a5
        ld a,{FLAME}
        ld (de),a
        ld a,2
        call animation
        call show2
        ld e,$b1
        ld a,(de)
        ld h,a
gl_bend:
        ld e,$b2
        ld a,(de)
        ld b,a
        ld l,$8b
        ld a,(hl)
        sub $30
        call scale
        add $30
        ld e,$8b
        ld (de),a
        ld e,$b2
        ld a,(de)
        ld b,a
        ld l,$8d
        ld a,(hl)
        sub $78
        call scale
        add $78
        ld e,$8d
        ld (de),a
        ret
"""

GANON = f"""
; Unseen, he roams and shoots; a blow shows him for a moment. When he has had
; enough he turns brown, and only a silver arrow ends it. If none comes he recovers.
gan:    jr z,ga_ok
        ld b,a
        ld e,$84
        ld a,(de)
        cp 11
        jr z,ga_weak
        ld a,b
        cp 3
        jp z,ga_brown
        cp 4
        jr nz,ga_ok
        ld e,$aa
        ld a,(de)
        and $7f
        cp 4
        jr c,ga_ok               ; only touched him
        ld b,60
        jp ga_show
ga_weak:
        ld h,d
        ld l,$b0
        ld a,(hl)
        or a
        jp nz,boss_dead
        ld l,$aa
        ld a,(hl)
        cp ${0x80 | SILVER_ARROW:02x}
        jr nz,ga_ok
        ld l,$b0
        ld (hl),1
        ld l,$a9
        ld (hl),0
        ld l,$9d                 ; the beaten pose is in the graphics slot before
        ld a,(hl)
        sub $20
        ld (hl),a
        ld a,$0e
        call animation
        ld a,$67
        call sound
        jp boss_dead
ga_ok:  ld h,d
        ld l,$84
        ld a,(hl)
        sub 8
        jr nc,ga_go
        ld a,$04
        ld b,$81
        call boss_init
        ld h,d
        ld l,$84
        ld (hl),8
        ld l,$90
        ld (hl),$1e
        ld l,$a5
        ld (hl),{HARD}
        inc l
        ld (hl),$0c
        inc l
        ld (hl),$0c
        inc l
        ld (hl),$f8
        inc l
        ld (hl),20
        ld a,2
        call animation
        jp show2
ga_go:  db $c7
        dw ga_wait,ga_roam,ga_seen,ga_dying

ga_wait:
        ld a,(doors)
        or a
        ret nz
        ld a,$34
        ld (music),a
        call sound
        ld b,120
ga_show:                         ; stand in sight for b frames
        ld h,d
        ld l,$84
        ld (hl),10
        ld l,$86
        ld (hl),b
        ld l,$a5
        ld (hl),{FLAME}
        ld a,2
        call animation
        jp show2
ga_seen:
        call dec1
        jr z,ga_fade
        ld a,(hl)
        cp 20
        jp nc,animate
        jp flicker
ga_fade:
        ld (hl),1
        inc l
        ld (hl),60
        ld l,$84
        ld (hl),9
        ld l,$a5
        ld (hl),{SOFT}
        ld a,$8d
        call sound
        jp hide

ga_roam:
        call dec1
        jr nz,ga_r1
        call random
        and $1f
        add 24
        ld e,$86
        ld (de),a
        call random
        and $1c
        ld e,$89
        ld (de),a
ga_r1:  call dec2
        jr nz,ga_r2
        ld (hl),64
        ld b,{SPIT}
        call projectile
ga_r2:  call inside
        jp apply_speed

ga_brown:
        ld h,d
        ld l,$84
        ld (hl),11
        ld l,$86
        ld (hl),240
        ld l,$a9
        ld (hl),$7f
        ld l,$a4
        set 7,(hl)
        inc l
        ld (hl),{SILVER}
        ld l,$9b
        ld a,6
        ld (hl+),a
        ld (hl),a
        ld a,2
        call animation
        jp show2
ga_dying:
        ld a,(frame)
        rrca
        ret c
        call dec1
        jp nz,animate
        ld l,$a9
        ld (hl),8
        ld l,$9b
        ld a,1
        ld (hl+),a
        ld (hl),a
        ld b,30
        jp ga_show
"""
