"""What we add to Seasons' sound engine: other pieces for its numbers, and a plainer
kind of music data.

The engine (bank $39) plays lists of commands. Its own ones think in notes with a fixed
set of envelopes, which is too coarse for music that was written for other machines. So its
command $F1, which Seasons does not use, now stands for one of ours:

    F1, op | frames (1-63), data        frames 0: a longer wait in the next byte
        op 00    go on as it is
        op 40    env                    another volume
        op 80    freq (2 bytes)         another pitch, without a new start
        op C0    env, freq, duty        a new tone
    F1 00 00     once, at the start of a voice

For squares freq and duty are NR13/NR14 with the duty in the top two bits. For the wave
channel env is NR32 plus the number of a waveform, or plus $80 if 16 bytes of waveform
follow. Noise has NR42, NR43 and a length in 1/256 s (0: none). Jumps and the end are
the engine's own FE and FF. The volume of the music, and sound effects that borrow a
channel, are treated the way the engine does it.

The other patch is where the engine looks up a sound by its number: `choose` first looks
whether the settings want another piece for it. If they do not, nothing is different.
All of this runs inside the timer interrupt. State: LAST and PIECE, two bytes that Seasons
does not use, and else the engine's own.
"""
from .asm import assemble
from .options import MUSIC, SOUND

BANK, CODE = 0x64, 0x4000
ENGINE = 0x39
STUB = 0x3FD8                                 # in bank 0, free
LAST, PIECE = 0xC085, 0xC086                  # the last music asked for, and which of our pieces it is
MUSIC_NUMBERS = 0x4C                          # numbers below are music, the others sounds
NUMBERS = 0xD5
STOP = 0xDE                                   # what the engine makes of "stop the music"
SEASONS, KEEP = 0, 0xFF                       # instead of a piece: leave it to Seasons; play the room's
LAST_FANFARE = 0xD6                           # our number: the fanfare in the last level
ESSENCE = 0x10                                # and Seasons' number for it
TRIANGLE = 0x16                               # waveform of the engine

SOURCE = """
    jp decode
    jp choose

; --- one command of a voice ----------------------------------------------------------

decode:
    ld a,own
    ldh ($D9),a             ; where the reader at $C000 returns to
    call read_on
    ld a,engine
    ldh ($D9),a
    ret

read_on:
    ld a,($C01A)            ; wSoundChannel
    ld e,a
    ld d,0
    add a,a
    add a,$E2               ; hSoundChannelAddresses
    ld c,a
    ldh a,(c)
    ld l,a
    inc c
    ldh a,(c)
    ld h,a
more:
    call get
    ld b,a
    and $3F
    jr nz,known
    call get
    or a
    jr z,setup
known:
    dec a
    push hl
    ld hl,$C075             ; wChannelWaitCounters
    add hl,de
    ld (hl),a
    pop hl
    ld a,b
    and $C0
    jp z,save
    ld b,a
    ld a,e
    cp 4
    jp c,square
    cp 6
    jp c,wave
    jp noise

setup:                      ; what the engine does by itself in every frame, it leaves alone
    ld a,e
    cp 6
    jr nc,su_end
    push hl
    cp 4
    jr nc,su_wave
    ld hl,$C039             ; wChannelFrequencyModeAndLengthTimerEnabled
    add hl,de
    ld (hl),$41
    ld hl,$C05D             ; wChannelEnvelopeStates: no fade that outlives the voice
    add hl,de
    ld (hl),2
    jr su_done
su_wave:
    ld hl,$C057             ; wChannelDutyCycles: loaded again after a sound effect
    add hl,de
    ld (hl),triangle
su_done:
    pop hl
su_end:
    call get                ; the F1 of what comes next
    jr more

get:                        ; a = the next byte at hl
    push bc
    ld a,e
    add a,$DA               ; hSoundChannelBanks
    ld c,a
    ldh a,(c)
    call $C000
    pop bc
    ret

save:                       ; hl is how far we are
    push bc
    ld b,h
    ld a,e
    add a,a
    add a,$E2
    ld c,a
    ld a,l
    ldh (c),a
    inc c
    ld a,b
    ldh (c),a
    pop bc
    ret

data:                       ; what the operation in b brings along
    bit 6,b
    jr z,da_1
    call get
    ld ($C01D),a            ; wSoundCmd
da_1:
    bit 7,b
    ret z
    ld a,e
    add a,a
    add a,$F2               ; hSoundData3
    ld c,a
    call get
    ldh (c),a
    inc c
    call get
    ldh (c),a
    ret

freq:                       ; hl = the pitch of the channel
    ld a,e
    add a,a
    add a,$F2
    ld c,a
    ldh a,(c)
    ld l,a
    inc c
    ldh a,(c)
    ld h,a
    ret

loud:                       ; NR12 or NR42 for a, as loud as the music may be
    ld b,a
    ld a,e
    cp 2
    jr c,lo_music
    cp 6
    jr nz,lo_full
lo_music:
    ld a,($C022)            ; wMusicVolume
    or a
    ret z                   ; not at all
    cp 3
    jr nc,lo_full
    ld d,b
    srl d
    cp 2
    jr z,lo_half
    srl d
lo_half:
    ld a,d
    and $F0
    ld d,a
    ld a,b
    and $0F
    or d
    ld b,a
lo_full:
    ld a,b
    and $F8
    ld a,b
    ret nz
    ld a,8                  ; silent, but without switching the channel off
    or a
    ret

square:
    call data
    call save
    ld a,e
    cp 2
    jr nc,sq_free
    ld hl,$C06F             ; wChannelsEnabled of the sound effects
    add hl,de
    ld a,(hl)
    or a
    ret nz
sq_free:
    call freq
    ld c,$11
    ld a,e
    and 1
    jr z,sq_1
    ld c,$16
sq_1:
    bit 6,b
    jr z,sq_pitch
    ld a,($C01D)
    call loud
    ret z
    ld b,a
    ld a,e
    and 1
    jr nz,sq_2
    ld a,8
    ldh ($10),a
sq_2:
    ld a,h
    and $C0
    ldh (c),a
    inc c
    ld a,b
    ldh (c),a
    inc c
    ld a,l
    ldh (c),a
    inc c
    ld a,h
    and 7
    or $80
    ldh (c),a
    ret
sq_pitch:
    inc c
    inc c
    ld a,l
    ldh (c),a
    inc c
    ld a,h
    and 7
    ldh (c),a
    ret

wave:
    call data
    ld a,b
    cp $C0
    jr nz,wa_save
    ld a,($C01D)
    bit 7,a
    jr z,wa_save
    xor a                   ; a waveform of its own; only sound effects have that
    ldh ($1A),a
    dec a
    ld ($C021),a            ; wWaveformIndex: none that anyone knows
    ld c,$30
wa_in:
    call get
    ldh (c),a
    inc c
    bit 6,c
    jr z,wa_in
wa_save:
    call save
    bit 6,b
    jr z,wa_free            ; a pitch: h does not matter
    ld a,($C01D)
    and $60
    ld h,a
    ld a,e
    cp 5
    jr z,wa_free
    ld a,h                  ; tell the engine whether this is a rest, and how loud not
    or a
    ld a,1
    jr z,wa_1
    xor a
wa_1:
    ld ($C031),a            ; wChannelIsPlayingRest
    ld a,($C022)
    or a
    jr z,wa_mute
    ld l,a
    ld a,4
    sub l
    swap a
    add a,a                 ; $20, $40 or $60
    ld l,a
    ld a,h
    or a
    jr z,wa_mute
    ld a,l
    ld ($C029),a            ; wWaveChannelVolume
    add a,h
    sub $20
    cp $61
    jr c,wa_2
    ld a,$60
wa_2:
    ld h,a
    jr wa_free
wa_mute:
    ld h,0
    ld a,h
    ld ($C029),a
wa_free:
    ld a,e
    cp 5
    jr z,wa_play
    ld a,($C072)            ; does a sound effect have the channel?
    or a
    ret nz
    ld a,($C023)            ; wMusicMuted
    cp 2
    ret z
wa_play:
    bit 7,b
    jr z,wa_volume
    bit 6,b
    jr z,wa_pitch
    ld a,($C01D)
    bit 7,a
    jr nz,wa_start
    and $1F
    add a,$40               ; ours are numbered from there for the engine
    ld c,a
    ld a,($C021)
    cp c
    jr z,wa_start
    ld a,c
    ld ($C021),a
    push hl
    sub $40
    swap a
    ld l,a
    and $0F
    ld h,a
    ld a,l
    and $F0
    ld l,a
    push de
    ld de,waveforms
    add hl,de
    pop de
    xor a
    ldh ($1A),a
    ld c,$30
wa_copy:
    ld a,(hl+)
    ldh (c),a
    inc c
    bit 6,c
    jr z,wa_copy
    pop hl
wa_start:
    ld a,$80
    ldh ($1A),a
    ld a,h
    ldh ($1C),a
    xor a
    ldh ($1B),a
    call freq
    ld a,l
    ldh ($1D),a
    ld a,h
    or $80
    ldh ($1E),a
    ret
wa_volume:
    ld a,h
    ldh ($1C),a
    ret
wa_pitch:
    call freq
    ld a,l
    ldh ($1D),a
    ld a,h
    ldh ($1E),a
    ret

noise:
    call get
    ld ($C01D),a
    bit 7,b
    jr z,no_1
    call get
    ld ($C01F),a
    call get
    ld ($C020),a
no_1:
    call save
    ld a,e
    cp 7
    jr z,no_free
    ld a,($C074)
    or a
    ret nz
no_free:
    ld c,b
    ld a,($C01D)
    call loud
    ret z
    ld b,a
    bit 7,c
    jr z,no_volume
    ld a,($C020)
    or a
    jr z,no_2
    cpl
    inc a
    and $3F
no_2:
    ldh ($20),a
    ld a,b
    ldh ($21),a
    ld a,($C01F)
    ldh ($22),a
    ld a,($C020)
    or a
    ld a,$80
    jr z,no_3
    ld a,$C0
no_3:
    ldh ($23),a
    ret
no_volume:
    ld a,b
    ldh ($21),a
    ld a,$80
    ldh ($23),a
    ret

; --- which piece for a number --------------------------------------------------------

choose:                     ; for the number in $C018; carry: it is taken care of
    ld a,($C018)
    cp last_fanfare
    jr nz,ch_1
    ld a,(sound_setting)
    dec a
    ld a,last_piece
    jr z,play
    ld a,essence            ; for everyone else the same as the other one
    ld ($C018),a
ch_1:
    cp stop
    jr nz,ch_2
    xor a
    ld (last),a
    ret
ch_2:
    cp numbers
    jr nc,ch_own
    ld c,a
    cp music_numbers
    jr nc,ch_3
    ld (last),a
ch_3:
    push bc
    call lookup
    pop bc
    or a
    jr nz,play
    ld a,c
    cp music_numbers
    jr nc,ch_own
    xor a
    ld (piece),a
ch_own:
    or a                    ; no carry
    ret

lookup:                     ; a = the piece for number c, or 0
    ld b,0
    ld a,(sound_setting)
    dec a
    jr nz,lk_music
    ld hl,sounds
    add hl,bc
    ld a,(hl)
    or a
    ret nz
lk_music:
    ld a,c
    cp music_numbers
    jr nc,lk_none
    ld a,(music_setting)
    or a
    ret z
    ld hl,songs
    ld de,music_numbers
lk_1:
    dec a
    jr z,lk_2
    add hl,de
    jr lk_1
lk_2:
    push hl
    add hl,bc
    ld a,(hl)
    pop hl
    inc a                   ; keep: whatever belongs to the room
    jr z,lk_room
    dec a
    ret
lk_room:
    ld a,($CC62)            ; wActiveMusic2
    cp music_numbers
    jr nc,lk_none
    ld c,a
    add hl,bc
    ld a,(hl)
    inc a
    ret z
    dec a
    ret
lk_none:
    xor a
    ret

play:                       ; piece a
    ld l,a
    ld h,0
    add hl,hl
    ld de,pieces-2
    add hl,de
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld h,d
    ld l,e
    ld c,a
    ld a,(hl+)              ; 0 a sound, 1 music, 2 music that goes round
    or a
    jr z,pl_start
    ld b,a
    ld a,(piece)
    cp c
    ld a,c
    ld (piece),a
    jr nz,pl_start
    dec b
    jr z,pl_start
    call playing            ; the same one again: let it play on
    scf
    ret nz
pl_start:
    ld a,(hl+)
    cp $FF
    scf
    ret z
    ld b,a
    and $0F
    ld e,a
    ld d,0
    ld a,b
    swap a
    and $0F
    inc a
    ld b,a                  ; how important it is
    push hl
    ld hl,$C06D             ; wChannelsEnabled
    add hl,de
    ld a,b
    cp (hl)
    jr nc,pl_take
    pop hl
    inc hl
    inc hl
    inc hl
    jr pl_start
pl_take:
    ld (hl),b
    ld hl,$C07D             ; wChannelVolumes
    add hl,de
    ld (hl),8
    ld hl,$C075
    call clear
    ld a,e
    cp 6
    jr nc,pl_where
    ld hl,$C033             ; what the engine clears as well
    call clear
    ld hl,$C039
    call clear
    ld hl,$C03F
    call clear
    ld hl,$C04B
    call clear
    ld a,e
    cp 4
    jr nc,pl_where
    ld hl,$C057
    call clear
    ld hl,$C065
    call clear
    ld hl,$C069
    call clear
pl_where:
    pop hl
    ld a,e
    add a,$DA
    ld c,a
    ld a,(hl+)
    ldh (c),a
    ld a,e
    add a,a
    add a,$E2
    ld c,a
    ld a,(hl+)
    ldh (c),a
    inc c
    ld a,(hl+)
    ldh (c),a
    jr pl_start

clear:
    add hl,de
    ld (hl),0
    ret

playing:                    ; nz if there is music
    push hl
    ld hl,$C06D
    ld a,(hl+)
    or (hl)
    ld l,$71
    or (hl)
    ld l,$73
    or (hl)
    pop hl
    ret

; --- for the settings screen ---------------------------------------------------------

refresh:                    ; call after a change: starts the music again if it is another now
    call playing
    ret z
    ld a,(last)
    or a
    ret z
    ld c,a
    call lookup
    ld b,a
    ld a,(piece)
    cp b
    ret z
    ld a,(last)
    push af
    ld a,$F0
    call $0C74              ; playSound: stop
    pop af
    jp $0C74
"""


def names():
    return dict(own=BANK, engine=ENGINE, triangle=TRIANGLE, last_fanfare=LAST_FANFARE, essence=ESSENCE,
                stop=STOP, numbers=NUMBERS, music_numbers=MUSIC_NUMBERS, last=LAST, piece=PIECE,
                sound_setting=SOUND, music_setting=MUSIC)


def code(last_piece, tables):
    """The routines and, after them, tables: {name: bytes}, or a function of the address."""
    known = dict(names(), last_piece=last_piece, **{name: CODE for name in tables})
    at = CODE + len(assemble(SOURCE, CODE, known)[0])
    data = b""
    for name, table in tables.items():
        known[name] = at + len(data)
        data += table(known[name]) if callable(table) else table
    out, labels = assemble(SOURCE, CODE, known)
    return out + data, labels


def patch(gb, labels):
    """Lead the engine to our code."""
    jump = gb.read(0, 0, 0x4000).index(b"\x69\x60\xE9")    # jpBc
    stub, at = assemble(f"""
decode:
    ld bc,{labels['decode']}
there:
    ld a,{BANK}
    ldh ($D8),a             ; first, for the interrupt of the screen
    ld ($2222),a
    call {jump}
    ld a,{ENGINE}
    ldh ($D8),a
    ld ($2222),a
    ret
choose:
    ld bc,{labels['choose']}
    call there
    ld a,($C018)
    ret nc
    pop hl
    jp $4D10                ; the end of the engine's playSound
""", STUB)
    gb.write_free(0, STUB, stub)
    gb.write(ENGINE, 0x43E2, b"\xC3" + at["decode"].to_bytes(2, "little"), expect=b"\xC3\x96\x43")
    gb.write(ENGINE, 0x4BEA, b"\xCD" + at["choose"].to_bytes(2, "little"), expect=b"\xFA\x18\xC0")
