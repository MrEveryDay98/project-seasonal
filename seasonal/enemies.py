"""Overworld monsters: Seasons' own versions of the creatures on each NES screen.

The NES tells us which monsters a screen has and how many. Each becomes one
entry in a Seasons object list, and the game finds an open square for it, away
from the side the player comes in from.
"""
from .asm import assemble
from .tileset import ARMOS, GROUNDS, ROWS, SAND, W, WATERS

OBJECT_BANK, LISTS, LISTS_END = 0x11, 0x6800, 0x6B00
POINTERS = 0x5F4B              # object list per room of group 4

# NES monster number -> (id, subid) of a Seasons enemy
KINDS = {
    0x01: (0x0D, 1),           # blue Lynel
    0x02: (0x0D, 0),           # red Lynel
    0x03: (0x0C, 1),           # blue Moblin
    0x04: (0x0C, 0),           # red Moblin
    0x07: (0x09, 0),           # red Octorok, slow and fast
    0x08: (0x09, 1),
    0x09: (0x09, 2),           # blue Octorok, slow and fast
    0x0A: (0x09, 3),
    0x0D: (0x30, 1),           # blue Tektite
    0x0E: (0x30, 0),           # red Tektite
    0x0F: (0x0B, 1),           # blue Leever
    0x10: (0x0B, 0),           # red Leever
    0x1A: (0x3E, 0),           # Peahat
    0x21: (0x17, 0),           # Ghini; the gravestones wake more
}
BOULDERS, POND_FAIRY = 0x1F, 0x2F

ZORA, STATUE, FAIRY = 0x08, 0x1D, 0x38
MAKE_ALL, MAKE_ALL_END = 0x593A, 0x5955    # bank $0C: made an Armos of each statue
WATCH, WATCH_END = 0x59C0, 0x5A34          # and the other kind of Armos, which we do not use
RIVER = 0x08                   # screen attribute: a Zora lives in the water

ROCK, TUMBLING = 0x48, 6       # the boulders of a late boss fight, and our addition to them
FAIRY_AT = (0x60, 0x70)        # near enough to the shore for the fairy to notice


def install(gb, world, ts):
    lists = [room_objects(world, ts, r) for r in range(0x80)]
    where, at = {}, LISTS
    for data in lists:
        if data not in where:
            where[data] = at
            at += len(data)
    if at > LISTS_END:
        raise ValueError("the monsters do not fit in their bank")
    gb.write(OBJECT_BANK, LISTS, b"".join(where))
    gb.write(OBJECT_BANK, POINTERS, b"".join(where[d].to_bytes(2, "little") for d in lists))
    _armos(gb)
    _moldorm(gb)
    _leevers(gb)
    _tumbling_rocks(gb)


def room_objects(world, ts, room):
    out = bytearray()
    monsters = world.overworld_room(room)["monsters"]
    for kind in dict.fromkeys(monsters):       # each once, in order
        n = monsters.count(kind)
        if kind == BOULDERS:
            out += bytes([0xF8]) + bytes([ROCK, TUMBLING, 0x07]) * 3
        elif kind == POND_FAIRY:
            out += bytes([0xF7, 0, FAIRY, 0, *FAIRY_AT])
        else:
            out += bytes([0xF6, n << 5, *KINDS[kind]])

    squares = [(x, y) for y in range(ROWS) for x in range(W)]
    nes = {s: ts.at(room % 16 * W + s[0], room // 16 * ROWS + s[1]) for s in squares}
    tile = {(x, y): ts.layouts[room][y * 16 + x] for x, y in squares}
    if world.attrs(0, room)[0] & RIVER and any(s in WATERS for s in nes.values()):
        # It dives about by itself, always comes back, and does not count
        # towards clearing the screen.
        out += bytes([0xF7, 3, ZORA, 0, 0, 0])
    statues = {tile[s] for s in squares if nes[s] in ARMOS}
    if statues:
        # One object watches every statue on the screen: see _armos. It needs to
        # know the statue's tile and what to leave in its place.
        ground = [tile[s] for s in squares if nes[s] in GROUNDS | {SAND}]
        plain = max(sorted(set(ground)), key=ground.count)
        for t in sorted(statues):
            out += bytes([0xF7, 1, STATUE, 0, t, plain])
    return bytes(out) + b"\xFF"


def _armos(gb):
    """Statues are scenery until Link touches one, and the sword cuts an Armos.

    Seasons made each statue on the screen a monster of its own that waited for Link. That is
    slow with a dozen of them, and there is only room for sixteen. Here the object that used
    to make them stays, and makes an Armos only from the statue Link is touching.
    """
    start, _ = assemble(f"""
    ld h,a                  ; what happened to it, if this is an Armos
    ld e,$82
    ld a,(de)
    rlca
    ld a,h
    jp c,$4051              ; ecom_checkHazards
    pop hl
    ld e,$84
    ld a,(de)
    or a
    jp nz,{WATCH}
    inc a
    ld (de),a
    ld e,$A4                ; nothing can touch the watcher, and it does not count
    xor a
    ld (de),a
    jp $249F                ; decNumEnemies""", MAKE_ALL)
    watch, _ = assemble("""
    ld a,($D00B)            ; the squares within 12 pixels of Link: two rows and two columns,
    sub 3                   ; which may be the same one twice
    ld b,a
    call row
    ld a,b
    add a,9
row:
    and $F0
    ld l,a
    ld a,($D00D)
    sub 5
    call square
    add a,9
square:
    push af
    swap a
    xor l
    and $0F
    xor l
    ld l,a
    ld h,$CF
    cp $B0                  ; below the room
    jr nc,no
    ld e,$8B
    ld a,(de)
    cp (hl)
    call z,touched
no:
    pop af
    ret
touched:
    push bc
    push hl
    ld b,l
    ld hl,$D081
other:                      ; has this statue woken already?
    ld a,(hl)
    cp $1D
    jr nz,next
    inc l
    bit 7,(hl)
    jr z,next
    ld l,$84
    ld a,(hl)
    cp $0B                  ; one that walks has left its square
    jr nc,next
    ld l,$8B
    ld a,(hl)
    swap a
    ld l,$8D
    xor (hl)
    and $0F
    xor (hl)
    swap a
    cp b
    jr z,wake
next:
    ld l,$81
    inc h
    ld a,h
    cp $E0
    jr nz,other
    ld l,b
    call $5A34              ; armos_spawnArmosAtPosition
    jr done
wake:                       ; as soon as it stands ready, even if Link was only just hurt
    ld l,$84
    ld a,(hl)
    cp 8
    jr nz,done
    inc (hl)
done:
    pop hl
    pop bc
    ret""", WATCH)
    if len(start) > MAKE_ALL_END - MAKE_ALL or len(watch) > WATCH_END - WATCH:
        raise ValueError("the code for the statues does not fit")
    gb.write(0x0C, 0x58CB, b"\xCD" + MAKE_ALL.to_bytes(2, "little"), expect=b"\xCD\x51\x40")
    gb.write(0x0C, MAKE_ALL, start, expect=b"\x1E\x8B\x1A\x47\x21\x00\xCF")
    gb.write(0x0C, WATCH, watch, expect=b"\x1A\xD6\x08\xC7")
    # The sword bounced off this kind. Now it is hurt like any other monster, and takes
    # three hits of the first sword, two of the second or one of the third, as on the NES.
    gb.write(0x0C, 0x5992, b"\x3E\x10", expect=b"\x3E\x1D")
    gb.write(0x0C, 0x5928, bytes(2), expect=b"\x28\x03")          # the other kind's extra health


def _moldorm(gb):
    """A Moldorm turned back at walls only, so it could fly into an open doorway and get
    caught there, out of sight. Now it comes straight back from beyond the floor, and does
    not bounce off anything on the way."""
    turn, _ = assemble("""
        ld h,d
        ld l,$8B                ; Enemy.yh
        ld a,(hl)
        ld b,$10                ; down
        cp $14
        jr c,back
        ld b,$00                ; up
        cp $9D
        jr nc,back
        ld l,$8D                ; Enemy.xh
        ld a,(hl)
        ld b,$08                ; right
        cp $14
        jr c,back
        ld b,$18                ; left
        cp $DD
        jr nc,back
        jp $42DE                ; ecom_bounceOffWallsAndHoles
    back:
        ld l,$89                ; Enemy.angle
        ld (hl),b
        or d                    ; it looks another way now
        ret""", 0x7F00)
    gb.write_free(0x0D, 0x7F00, turn)
    gb.write(0x0D, 0x6260, b"\xCD\x00\x7F", expect=b"\xCD\xDE\x42")


def _leevers(gb):
    """Leevers only knew the size of a small room, so they kept to one corner."""
    gb.write(0x0C, 0x4935, b"\xB0", expect=b"\x80")       # rows
    gb.write(0x0C, 0x493C, b"\x0F", expect=b"\x0A")       # columns
    pick = bytes([
        0xCD, 0x2F, 0x04,          # again: call getRandomNumber_noPreserveVars
        0xFE, 0xB0, 0x30, 0xF9,    # cp ROWS * 16; jr nc,again
        0xC9,                      # ret
    ])
    gb.write_free(0, 0x3F40, pick)
    # The 16th column of a room's collision data is unused, so it is ruled out here.
    gb.write_free(0, 0x3F48, bytes([
        0xCD, 0x40, 0x3F,          # again: call pick
        0x4F, 0xE6, 0x0F,          # ld c,a; and $0f
        0xFE, 0x0F, 0x28, 0xF6,    # cp 15; jr z,again
        0x79, 0xC9,                # ld a,c; ret
    ]))
    gb.write(0x0C, 0x4956, b"\xCD\x48\x3F\x00\x00", expect=b"\xCD\x2F\x04\xE6\x77")


def _tumbling_rocks(gb):
    """Another kind of falling boulder: it bounces down the whole screen, over and over."""
    at = 0x7E80
    code = bytearray()
    labels, jumps = {}, []

    def op(*b):
        code.extend(b)

    def jr(opcode, name):
        code.extend((opcode, 0))
        jumps.append((len(code), name))

    def label(name):
        labels[name] = len(code)

    def call(addr):
        op(0xCD, *addr.to_bytes(2, "little"))
    random, animate, animation = 0x042F, 0x28BF, 0x28CF
    fall, move, show, hide = 0x1F04, 0x1FDB, 0x1E1E, 0x1E39
    # The original jump table for the other kinds
    op(0x1E, 0xC2, 0x1A)                      # ld e,Part.subid; ld a,(de)
    op(0xFE, TUMBLING)
    jr(0x28, "ours")
    op(0x1E, 0xC4, 0xC3, 0xAA, 0x77)          # ld e,Part.state; jp the table
    label("ours")
    op(0x1E, 0xC4, 0x1A, 0xB7)                # ld a,(state); or a
    jr(0x28, "rest")
    op(0x3D)
    jr(0x28, "waiting")

    label("falling")
    call(animate)
    op(0x0E, 0x20)                            # ld c,gravity
    call(fall)
    jr(0x20, "move")
    label("bounce")
    call(random)                              # a new way down, left or right
    op(0xE6, 0x0F, 0xC6, 0x08, 0x1E, 0xC9, 0x12)       # angle = 8 + (a & 15)
    op(0x62, 0x2E, 0xD4, 0x36, 0x40, 0x2C, 0x36, 0xFE)  # speedZ = -$1c0
    label("move")
    call(move)
    op(0x62, 0x2E, 0xCB, 0x7E, 0xFE, 0xB4, 0xD8)       # ret while y < $b4

    label("rest")
    op(0x62, 0x2E, 0xE4, 0xCB, 0xBE)          # cannot hurt while waiting
    op(0x2E, 0xC4, 0x36, 0x01)                # state = 1
    call(random)
    op(0xE6, 0x3F, 0xC6, 0x10, 0x1E, 0xC6, 0x12)       # counter1 = 16-79 frames
    op(0xC3, *hide.to_bytes(2, "little"))

    label("waiting")
    op(0x62, 0x2E, 0xC6, 0x35, 0xC0)          # dec (counter1); ret nz
    op(0x2E, 0xC4, 0x36, 0x02)                # state = 2
    op(0x2E, 0xE4, 0xCB, 0xFE)                # set 7,(collisionType)
    op(0x2E, 0xE6, 0x36, 0x06, 0x2C, 0x36, 0x06)       # radius 6
    op(0x2C, 0x36, 0xFE)                      # damage: half a heart
    op(0x2E, 0xCB, 0x36, 0x02)                # y = 2
    op(0x2E, 0xCE, 0xAF, 0x22, 0x77)          # z = 0
    op(0x2E, 0xD0, 0x36, 0x28)                # speed = 1
    label("column")
    call(random)
    op(0xFE, 0xE0)
    jr(0x30, "column")
    op(0xC6, 0x08, 0x1E, 0xCD, 0x12)          # x = 8-231
    op(0xAF)
    call(animation)
    call(show)
    jr(0x18, "bounce")

    for pos, name in jumps:
        code[pos - 1] = labels[name] - pos & 0xFF
    gb.write_free(0x10, at, code)
    gb.write(0x10, 0x77A5, bytes([0xC3]) + at.to_bytes(2, "little"), expect=b"\x1E\xC2\x1A\x1E\xC4\xC7")
