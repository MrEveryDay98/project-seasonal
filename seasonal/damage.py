"""What each monster and each shot takes from Link: the numbers of the NES game.

The NES has one number for every kind, monsters and shots alike, and it is read from there.
A monster's is looked up when it hits Link. The same shot may come from several monsters, and
then it is not always as strong; so a shot gets its number when it appears, from whoever has
just fired it. The rings come after this, see items.py.

What cannot hurt him now (a damage of 0) stays harmless. Like Likes and Wallmasters hurt when
they take hold of him; in Seasons they only hold him.
"""
from . import enemies, foes
from .asm import assemble

CODE, HIT = 0x7B60, 0x47D7                        # bank 7: where Link loses what has hit him
SHOT, BORN = 0x7F40, 0x43F0                      # bank $3F: where a shot gets its numbers
HAND, CLOSES = 0x6150, 0x7F60                    # bank $0C: where a Wallmaster has him
LETS_GO, RELEASE, DRAGGED = 0x7F40, 0x5DE6, 0x628E
READER = 0xB3B2                                  # in the NES game, bank 1: `lda table,y`
READER_RUNS_AT = 0x7B42                          # which it copies to RAM first
KINDS = 0x5D
HURT, PLAY = 0x5F, 0x0C74
RINGS, APPLY = 0x4647, 0x29FE                    # bank 6 and 0: what the rings leave, and Link loses it
LIKE_LIKE, WALLMASTER = 0x17, 0x27               # NES numbers from here
ZORA, ARMOS, BOULDER = 0x11, 0x1E, 0x20
ROCK, FIREBALL, BIG_FIREBALL, SWORD_BEAM = 0x53, 0x55, 0x56, 0x57
BLUE_MAGIC, RED_MAGIC, ARROW, BOOMERANG = 0x58, 0x59, 0x5B, 0x5C
RED_DARKNUT, BLUE_DARKNUT = 0x0B, 0x0C
ANY = 0xFF

# Seasons' shot, who fires it (a Seasons enemy, and which kind of it), the NES one. The first
# that fits counts.
SHOTS = (
    (0x18, ANY, ANY, ROCK), (0x19, ANY, ANY, FIREBALL), (0x1A, ANY, ANY, ARROW), (0x1B, ANY, ANY, SWORD_BEAM),
    (0x1C, ANY, ANY, SWORD_BEAM),                # a Stalfos: bones here, but swords there
    (0x1D, 0x48, 0, RED_DARKNUT), (0x1D, 0x48, 1, BLUE_DARKNUT),       # the sword it holds
    (0x1F, 0x40, 2, BLUE_MAGIC), (0x1F, ANY, ANY, RED_MAGIC), (0x21, ANY, ANY, BOOMERANG),
    (0x31, foes.STATUE, ANY, FIREBALL), (0x31, ANY, ANY, BIG_FIREBALL),
    (0x40, ANY, ANY, FIREBALL), (enemies.ROCK, ANY, ANY, BOULDER),
)


def table(rom):
    """For each NES number what it takes, in eighths of a heart."""
    code = rom.read(1, READER, 8)
    if code[0] != 0xB9 or code[3:] != b"\x48\x29\x0F\x85\x0D":
        raise ValueError("the damage of the NES game is not where it should be")
    at = int.from_bytes(code[1:3], "little") + READER - READER_RUNS_AT
    # whole hearts in the low half; the high half is a fraction, in sixteenths
    return [(b & 15) * 8 + (b >> 4) // 2 for b in rom.read(1, at, KINDS)]


def monsters():
    """{(Seasons enemy, kind of it): NES number}"""
    out = {(k.id, k.subid): n for n, k in foes.DUNGEON_KINDS.items() if n != foes.ZELDA}
    out |= {where: n for n, where in enemies.KINDS.items()}
    return out | {(enemies.ZORA, 0): ZORA, (enemies.STATUE, 0): ARMOS}


def install(gb, rom):
    harm = table(rom)
    usual, others = bytearray(0x80), b""
    for (enemy, kind), n in sorted(monsters().items()):
        loss = -harm[n] & 0xFF
        if not usual[enemy]:
            usual[enemy] = loss
        elif loss != usual[enemy]:
            others += bytes([enemy, kind, loss])
    grabs = foes.DUNGEON_KINDS[LIKE_LIKE].id

    def data(values):
        return "db " + ",".join(map(str, values))
    code, _ = assemble(f"""
    ldh a,($AC)             ; hActiveObjectType
    add a,$28
    ld e,a
    ld a,(de)               ; what Seasons would take
    or a
    jr z,known
    ld a,e
    cp $A8
    ld a,(de)
    jr nz,known             ; a shot knows
    push hl
    push bc
    ld e,$82
    ld a,(de)
    ld b,a
    dec e
    ld a,(de)
    ld c,a
    ld hl,others
find:
    ld a,(hl+)
    or a
    jr z,usually
    cp c
    ld a,(hl+)
    jr nz,next
    cp b
    jr z,found
next:
    inc hl
    jr find
usually:
    ld a,c
    ld hl,usual
    db $D7                  ; rst $10: hl += a
found:
    ld a,(hl)
    or a
    jr nz,ours
    ld e,$A8
    ld a,(de)
ours:
    ld e,a
    ld a,c
    pop bc
    pop hl
    cp {grabs}
    jr z,grabs
    ld a,e
known:
    bit 7,(hl)
    ret z
    ld c,$25                ; damageToApply
    ld (bc),a
    ret
grabs:
    ldh a,($90)             ; what it has touched: Link himself?
    or a
    ld a,e
    jr nz,known
    ld c,$25
    ld (bc),a
    push hl
    push bc
    ld a,{HURT}
    call {PLAY}
    pop bc
    pop hl
    ret
others:
    {data(others + bytes(1))}
usual:
    {data(usual)}""", CODE)
    gb.write_free(7, CODE, code)
    gb.write(7, HIT, b"\xCD" + CODE.to_bytes(2, "little") + bytes(10),
             expect=bytes.fromhex("CB7E2809F0ACC6285F1A0E2502"))

    shots = b"".join(bytes([part, enemy, kind, -harm[n] & 0xFF]) for part, enemy, kind, n in SHOTS)
    code, _ = assemble(f"""
    inc e                   ; as here before: its damage
    ld a,(hl+)
    ld (de),a
    or a
    ret z
    push hl
    push bc
    ld l,e
    ld h,d
    push hl
    ld bc,0
    ld e,$D6                ; relatedObj1: a monster?
    ld a,(de)
    cp $80
    jr nz,nobody
    inc e
    ld a,(de)
    ld h,a
    ld l,$81
    ld b,(hl)
    inc l
    ld c,(hl)
nobody:
    ld e,$C1
    ld a,(de)
    ld e,a
    ld hl,shots
look:
    ld a,(hl+)
    or a
    jr z,done
    cp e
    jr nz,skip3
    ld a,(hl+)
    cp {ANY}
    jr z,who
    cp b
    jr nz,skip2
who:
    ld a,(hl+)
    cp {ANY}
    jr z,this
    cp c
    jr nz,skip1
this:
    ld a,(hl)
    pop hl
    ld (hl),a
    push hl
done:
    pop de
    pop bc
    pop hl
    ret
skip3:
    inc hl
skip2:
    inc hl
skip1:
    inc hl
    jr look
shots:
    {data(shots + bytes(1))}""", SHOT)
    if SHOT + len(code) > 0x7FF0:
        raise ValueError("the shots do not fit")
    gb.write_free(0x3F, SHOT, code)
    gb.write(0x3F, BORN, b"\xCD" + SHOT.to_bytes(2, "little"), expect=b"\x1C\x2A\x12")

    # A Wallmaster's hand does not count as a hit: it hurts where it closes, and at once, for
    # what is still to come is forgotten when Link is put back at the entrance
    code, _ = assemble(f"""
    ld l,$B0                ; as here before
    ld (hl),1
    ld a,{-harm[WALLMASTER] & 0xFF}
    ld ($D025),a            ; damageToApply
    push de
    push hl
    ld d,$D0
    ld hl,{RINGS}
    ld e,6
    call $008A              ; interBankCall
    call {APPLY}
    ld a,{HURT}
    call {PLAY}
    pop hl
    pop de
    ret""", CLOSES)
    if gb.read(6, RINGS, 5) != b"\x1E\x25\x1A\xB7\xC8" or gb.read(0, APPLY, 6) != b"\xD5\xF0\x97\xF5\x16\xD0":
        raise ValueError("what takes hearts from Link has moved")
    gb.write_free(0x0C, CLOSES, code)
    gb.write(0x0C, HAND, b"\xCD" + CLOSES.to_bytes(2, "little") + b"\0", expect=b"\x2E\xB0\x36\x01")

    # Nor may either let go of him if that was the end of him: he would never finish dying
    code, at = assemble("""
    released:
        ld hl,$D004             ; what Link does: is he held?
        ld a,(hl+)
        cp $0D
        ret nz
        ld (hl),4
        ret
    dragged:
        ld hl,$D004
        ld a,(hl+)
        cp $0C
        ret nz
        ld (hl),2
        ret""", LETS_GO)
    gb.write_free(0x0C, LETS_GO, code)
    gb.write(0x0C, RELEASE, b"\xCD" + at["released"].to_bytes(2, "little") + b"\0\0", expect=b"\x21\x05\xD0\x36\x04")
    gb.write(0x0C, DRAGGED, b"\xCD" + at["dragged"].to_bytes(2, "little") + b"\0\0", expect=b"\x3E\x02\xEA\x05\xD0")
