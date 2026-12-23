"""What items do to the overworld: secrets that open, the raft, the stepladder, the
whirlwind, the two mazes, and the treasures that lie about outdoors.

Which screens and squares are special comes from the NES ROM. One routine in our own
bank runs whenever the game is about to move Link, and looks at what he is doing; a
few more are called when a room is loaded, a square is blown up or burnt, and when
the recorder's tune ends.
"""
from . import items
from .asm import assemble
from .caves import ITEM_FLAG, TREASURE, entrances
from .items import ITEMS
from .tileset import DOORS, DROP, GROUNDS, ROWS, SAND, STAIRS, W, WATER_IDS

BANK, CODE = 0x60, 0x4000
CALLS = 0x3FC0                      # bank 0
OPENED = 0x40                       # room flag; $10 is "visited" and $20 "item taken"
GROUP = 4

BOMB, FIRE, ROCK, GRAVE, WOKEN, TUNE, LYING = range(1, 8)
KINDS = {"bombable wall": BOMB, "burnable tree": FIRE, "push rock": ROCK,
         "push gravestone": GRAVE, "armos": WOKEN, "flute": TUNE}

THING = 0x15                        # an interaction that only the Rod of Seasons used
RAFT, LADDER, WIND = range(3)       # its subids
SOLVED, RUMBLE, GALE = 0x4D, 0xB8, 0x90          # sounds

S = items.STATE
VARS = {"wGroup": S, "wRoom": S + 1, "wCandle": items.CANDLE_USED, "wRide": S + 3,
        "wDrain": S + 4, "wPush": S + 5, "wPushTo": S + 6, "wPushed": S + 7, "wShown": S + 8,
        "wLadder": S + 9, "wUnder": S + 10, "wUnderSolid": S + 11, "wFlight": S + 12,
        "wThrough": S + 13, "wScrollMode": 0xCD00}

ENGINE = {
    "wActiveGroup": 0xCC49, "wActiveRoom": 0xCC4C, "wFrame": 0xCC00, "wLinkAngle": 0xCC47,
    "wEssences": 0xC6BB, "linkY": 0xD00B, "linkX": 0xD00D, "linkDir": 0xD008,
    "farCall": 0x008A, "roomFlags": 0x1956, "has": 0x1717, "setTile": 0x3A52,
    "setTileInBuffer": 0x1414, "playSound": 0x0C74, "freeInteraction": 0x3AC6,
    "initGraphics": 0x15E9, "deleteSelf": 0x3AD9, "animate": 0x25B8, "setAnimation": 0x25CB,
}

SOURCE = f"""
; ---- a room's layout has just been read
room:
    push de
    ld a,$FF                    ; so that everything starts afresh
    ld (wGroup),a
    call find
    jr nc,roomdone
    push hl
    call roomFlags
    pop hl
    and {OPENED}
    jr z,roomdone
    ld a,(hl+)
    cp {ROCK}
    jr z,moved_on
    cp {GRAVE}
    jr z,moved_on
    cp {TUNE}
    jr nz,roomdoor
    push hl                     ; the pond stays empty
    inc hl
    inc hl
    inc hl
    ld c,(hl)
    ld hl,$CF00
empty:
    ld a,(hl)
    call iswater
    jr nz,notwet
    ld (hl),c
notwet:
    inc l
    ld a,l
    cp $B0
    jr nz,empty
    pop hl
    jr roomdoor
moved_on:                       ; what was pushed is not back in the way
    push hl
    ld c,(hl)
    inc hl
    inc hl
    inc hl
    ld b,$CF
    ld a,(bc)
    ld e,a
    ld a,(hl)
    ld (bc),a
    ld a,c
    sub $10
    ld c,a
    ld a,e
    ld (bc),a
    pop hl
roomdoor:
    inc hl
    ld c,(hl)
    inc hl
    ld a,(hl)
    ld b,$CF
    ld (bc),a
roomdone:
    pop de
    ret

find:                           ; carry, and hl = this room's secret without its room
    ld a,(wActiveGroup)
    cp {GROUP}
    jr nz,nosecret
    ld a,(wActiveRoom)
    ld b,a
    ld hl,secrets
    ld de,6
look:
    ld a,(hl+)
    cp $FF
    jr z,nosecret
    cp b
    scf
    ret z
    add hl,de
    jr look
nosecret:
    or a
    ret

iswater:
    cp {WATER_IDS[0]}
    ret z
    cp {WATER_IDS[1]}
    ret

closed:                         ; z and hl = the secret, if this room has one still shut
    call find
    jp nc,shut
    push hl
    call roomFlags
    pop hl
    and {OPENED}
    ret
shut:
    or 1
    ret

; ---- something has hit a square: b = 1 if that opened a secret
broken:
    ldh a,($8F)                 ; by what
    and $1F
    ld c,a
    push bc
    call closed
    pop bc
    ld b,0
    ret nz
    ld a,c
    cp 4                        ; a bomb
    ld a,{BOMB}
    ld e,6                      ; bits of rock
    jr z,how
    ld a,c
    cp $0C                      ; an ember
    ld a,{FIRE}
    ld e,1                      ; dead leaves
    ret nz
how:
    cp (hl)
    ret nz
    inc hl
    ldh a,($93)
    cp (hl)
    ret nz
    call open
    ld b,1
    ret

reveal:                         ; hl = the secret's first square
    ld e,5                      ; a puff of smoke
open:                           ; e = what is left flying about
    inc hl
    ld c,(hl)
    inc hl
    push bc
    push de
    ld a,(hl)
    call setTile
    call roomFlags
    set 6,(hl)
    pop de
    pop bc
    call puff
    ld a,{SOLVED}
    jp playSound

puff:                           ; object e at square c
    call freeInteraction        ; hl = its id
    ret nz
    ld (hl),e
place:                          ; put object h on square c
    ld l,$4B
    ld a,c
    and $F0
    add a,8
    ld (hl+),a
    inc l
    ld a,c
    swap a
    and $F0
    add a,8
    ld (hl),a
    ret

; ---- every frame, before Link moves: b = whether he is being carried
frame:
    push de
    call arrive
    call passages
    ld a,(wRide)
    or a
    jr z,afoot
    dec a
    call z,sailup
    ld a,(wRide)
    cp 2
    call z,saildown
    jr framedone
afoot:
    call clothes
    ld a,(wDrain)
    or a
    call nz,drain
    call ladder
    call dock
    call push
    call lying
framedone:
    ld a,(wRide)
    ld b,a
    pop de
    ret

arrive:                         ; start afresh in every room
    ld hl,wGroup
    ld a,(wActiveGroup)
    cp (hl)
    jr nz,new
    inc hl
    ld a,(wActiveRoom)
    cp (hl)
    ret z
new:
    ld hl,wGroup
    ld a,(wActiveGroup)
    ld (hl+),a
    ld a,(wActiveRoom)
    ld (hl+),a
    xor a
    ld b,7
wipe:
    ld (hl+),a
    dec b
    jr nz,wipe
    ld (wThrough),a
    dec a
    ld (hl),a                   ; wLadder
    ld a,(linkY)                ; coming in from the north, by water?
    cp $18
    ret nc
    call atdock
    ret nz
    ld a,2
    ld (linkDir),a
    jr embark

atdock:                         ; z if Link is in line with this room's dock
    ld a,(wActiveGroup)
    cp {GROUP}
    ret nz
    ld a,{items.RAFT}
    call has
    jp nc,shut
    ld a,(wActiveRoom)
    ld b,a
    ld hl,docks
nextdock:
    ld a,(hl+)
    cp $FF
    jp z,shut
    cp b
    ld a,(hl+)
    jr nz,nextdock
    ld b,a
    ld a,(linkX)
    sub b
    add a,5
    cp 11
    jp nc,shut
    ld a,b
    ld (linkX),a
    xor a
    ret

dock:
    ld a,(linkDir)
    ld b,a
    ld a,(wLinkAngle)
    or b
    ret nz
    ld a,(linkY)
    sub {{DOCK_ROW}}
    cp 16
    ret nc
    call atdock
    ret nz
    ld a,1
embark:
    ld (wRide),a
    ld bc,{RAFT}
    call thing
    ld a,{SOLVED}
    jp playSound

sailup:
    ld hl,linkY
    dec (hl)
    ld a,(hl)
    cp 7
    ret nc
    ld a,$80                    ; on to the next screen
    ld ($CD02),a
    ret
saildown:
    ld hl,linkY
    inc (hl)
    ld a,(hl)
    cp {{DOCK_ROW}}+6
    ret c
    xor a
    ld (wRide),a
    ret

thing:                          ; one of our objects, subid c, where Link is; hl = it
    call freeInteraction
    ret nz
    ld (hl),{THING}
    inc l
    ld (hl),c
    ld l,$4B
    ld a,(linkY)
    ld (hl+),a
    inc l
    ld a,(linkX)
    ld (hl),a
    xor a
    ret

; ---- the ring's colour
clothes:
    ld a,{items.RED_RING}
    call has
    ld b,2
    jr c,dress
    dec b
    ld a,{items.BLUE_RING}
    call has
    jr c,dress
    dec b
dress:
    ld hl,$D01B
    ld a,(hl)
    and $F8
    or b
    cp (hl)
    ret z
    ld (hl+),a
    ld (hl),a
    ret

; ---- the pond
drain:
    ld a,(wFrame)
    and 1
    ret nz
    ld a,(wDrain)
    ld l,a
    ld h,$CF
wet:
    ld a,(hl)
    call iswater
    jr z,dry
    inc l
    ld a,l
    cp $B0
    jr c,wet
    xor a
    ld (wDrain),a
    call closed
    ret nz
    inc hl
    jp reveal
dry:
    ld a,l
    ld (wDrain),a
    ld c,a
    push bc
    call find
    inc hl
    inc hl
    inc hl
    inc hl
    pop bc
    ld a,(hl)
    jp setTile

; ---- walls that let Link through, and no one else: only while he is there. This has to come
; before he moves, for he may arrive in the middle of one.
passages:
    ld a,(wScrollMode)
    rrca
    ret nc                      ; still on his way in
    ld a,(wActiveGroup)
    sub {GROUP}
    cp 2
    ret nc
    rrca
    ld b,a
    ld a,(wActiveRoom)
    bit 7,a
    ret z
    and $7F
    or b
    ld b,a
    ld e,0                      ; not in any
    ld hl,falsewalls
seekwall:
    ld a,(hl+)
    cp $FF
    jr z,through
    cp b
    ld a,(hl+)
    ld c,(hl)                   ; 1: this one only lets him in
    inc hl
    jr nz,seekwall
    push hl
    ld h,$CE                    ; wRoomCollisions
    ld l,a
    and $F0
    add a,8
    ld d,a
    ld a,(linkY)
    call far
    jr nc,shutwall
    ld d,a
    push de
    ld a,l
    swap a
    and $F0
    add a,8
    ld d,a
    ld a,(linkX)
    call far
    pop de
    jr nc,shutwall
    add a,d
    bit 0,c
    jr z,openwall
    cp 16                       ; clear of it: there is no way back
    jr nc,shutwall
    ld d,a
    ld a,(wThrough)
    or a
    ld a,d
    jr z,openwall               ; he has just come in
    ld a,(hl)
    or a
    jr nz,nextwall
openwall:
    ld (hl),0
    bit 0,c
    jr nz,nextwall
    cp 12
    jr nc,nextwall
    inc e
    jr nextwall
shutwall:
    ld (hl),$0F
nextwall:
    pop hl
    jr seekwall
far:                            ; a = how far it is from d, and carry if that is less than 28
    sub d
    jr nc,ahead_of
    cpl
    inc a
ahead_of:
    cp 28
    ret
through:                        ; the tune when he goes in, not when he comes out of one
    dec e
    ld a,1
    jr nz,outside
    ld a,(wThrough)
    dec a
    ret nz
    ld a,{SOLVED}
    call playSound
    ld a,2
outside:
    ld (wThrough),a
    ret

; ---- the stepladder
ladder:
    ld a,(wLadder)
    cp $FF
    jr z,span
    ld c,a
    and $F0
    add a,8
    ld b,a
    ld a,(linkY)
    call apart
    jr nc,fold
    ld a,c
    swap a
    and $F0
    add a,8
    ld b,a
    ld a,(linkX)
    call apart
    ret c
fold:
    call ahead                  ; unless he is about to step on
    cp c
    ret z
    ld b,$CF
    ld a,(wUnder)
    ld (bc),a
    dec b
    ld a,(wUnderSolid)
    ld (bc),a
    ld a,$FF
    ld (wLadder),a
    ret
apart:                          ; carry if a and b are less than 15 apart
    sub b
    add a,14
    cp 29
    ret

span:
    ld a,{items.LADDER}
    call has
    ret nc
    ld a,(wActiveRoom)
    ld b,a
    ld a,(wActiveGroup)
    cp {GROUP}
    jr z,outdoors
    cp {GROUP + 1}
    ret nz
    bit 7,b
    jr nz,maybe                 ; any dungeon
    ret
outdoors:
    bit 7,b
    jr nz,maybe
    ld hl,narrows
narrow:
    ld a,(hl+)
    cp $FF
    ret z
    cp b
    jr nz,narrow
maybe:
    call ahead
    ret nz
    cp $B0
    ret nc
    ld c,a
    ld b,$CF
    ld a,(bc)
    ld (wUnder),a
    ld e,a
    call iswater
    jr z,cross
    push bc
    ld a,e
    ld hl,$23C3                 ; hazardCollisionTable
    call $1DDD
    pop bc
    ret nc
    and 5                       ; water or lava, not a pit
    ret z
cross:
    call here
    ld b,$CF
    ld e,c
    ld c,a
    ld a,(bc)                   ; it counts as more of the ground he stands on
    ld c,e
    ld (bc),a
    dec b
    ld a,(bc)
    ld (wUnderSolid),a
    xor a
    ld (bc),a
    ld a,c
    ld (wLadder),a
    push bc
    ld bc,{LADDER}
    call thing
    pop bc
    ret nz
    jp place

here:                           ; a = the square under Link
    ld a,(linkX)
    swap a
    and $0F
    ld b,a
    ld a,(linkY)
    and $F0
    or b
    ret

ahead:                          ; z and a = the square Link walks into; else nz
    ld a,(linkDir)
    ld b,a
    add a,a
    ld l,a
    add a,a
    add a,a
    ld h,a                      ; his direction as an angle
    ld a,(wLinkAngle)
    cp h
    jr nz,aside
    ld h,0
    ld de,reach
    add hl,de
    ld a,(linkX)
    add a,(hl)
    swap a
    and $0F
    ld b,a
    inc hl
    ld a,(linkY)
    add a,(hl)
    and $F0
    or b
    ld b,a
    xor a
    ld a,b
    ret
aside:
    ld a,$FF
    or a
    ret
reach:
    db 0,-10,10,0,0,10,-10,0

; ---- marked rocks and the marked grave
push:
    ld a,(wPushTo)
    or a
    jp nz,sliding
    call closed
    jp nz,relax
    ld a,(hl+)
    ld c,30
    cp {ROCK}
    jr z,heavy
    ld c,14
    cp {GRAVE}
    jr z,lean
    jp relax
heavy:
    push hl
    ld a,{items.BRACELET}
    call has
    pop hl
    jp nc,relax
lean:
    push hl
    call ahead
    pop hl
    jp nz,relax
    cp (hl)
    jp nz,relax
    ld a,(linkDir)              ; they only give way up or down
    rrca
    jp c,relax
    ld a,(wPush)
    inc a
    ld (wPush),a
    cp c
    ret c
    ld a,(linkDir)              ; is there room behind it?
    ld e,a
    ld d,0
    push hl
    ld hl,steps
    add hl,de
    ld a,(hl)
    pop hl
    add a,(hl)
    inc hl
    cp (hl)                     ; not on top of what it hides
    dec hl
    jp z,relax
    ld c,a
    ld b,$CE
    ld a,(bc)
    or a
    jp nz,relax
    ld a,c
    ld (wPushTo),a
    ld c,(hl)                   ; where it was
    inc b
    ld a,(bc)
    ld (wPushed),a
    inc hl
    inc hl
    inc hl
    push bc
    ld b,(hl)
    call setTileInBuffer
    pop bc
    ld hl,$D140                 ; the game's own pushed block
    ld (hl),1
    inc l
    ld (hl),$14
    ld l,$49
    ld a,(linkDir)
    add a,a
    add a,a
    add a,a
    ld (hl),a
    ld l,$70
    ld (hl),c
    call place
    ld l,$4B
    dec (hl)
    dec (hl)
relax:
    xor a
    ld (wPush),a
    ret
steps:
    db $F0,$01,$10,$FF
sliding:
    ld a,($D140)
    or a
    ret nz
    ld a,(wPushTo)
    ld c,a
    xor a
    ld (wPushTo),a
    ld a,(wPushed)
    call setTile
    call closed
    ret nz
    inc hl
    jp reveal

; ---- what a statue stood on, and treasures that lie in the open
lying:
    call closed
    ret nz
    ld a,(hl+)
    cp {WOKEN}
    jr z,stood
    cp {LYING}
    ret nz
    push hl
    call roomFlags
    pop hl
    and {ITEM_FLAG}
    ret nz
    ld a,(wShown)
    or a
    ret nz
    call moved
    ret z
    ld (wShown),a
    ld c,(hl)
    inc hl
    inc hl
    push hl
    call freeInteraction
    ld d,h
    ld e,l
    pop hl
    ret nz
    ld a,{TREASURE}
    ld (de),a
    inc e
    ld a,(hl+)
    ld (de),a
    inc e
    ld a,(hl)
    ld (de),a
    ld h,d
    jp place
stood:
    call moved
    ret z
    jp reveal
moved:                          ; nz if the statue has left the square at hl
    push hl
    ld c,(hl)
    ld b,$CF
    ld a,(bc)
    inc hl
    inc hl
    inc hl
    inc hl
    cp (hl)
    pop hl
    ret

; ---- the last note of the recorder
tune:
    push de
    call song
    pop de
    ret
song:
    ld a,(wActiveGroup)
    cp {GROUP}
    ret nz
    ld a,(wActiveRoom)
    bit 7,a
    ret nz
    call closed
    jr nz,wind
    ld a,(hl)
    cp {TUNE}
    jr nz,wind
    ld a,1
    ld (wDrain),a
    ld a,{RUMBLE}
    jp playSound
wind:
    ld a,(wEssences)
    or a
    ret z                       ; no level is finished yet
    ld c,a
    ld a,(linkDir)              ; up and right: the next one; down and left: the last
    ld b,1
    cp 2
    jr c,seek
    ld b,$FF
seek:
    ld a,(wFlight)
    add a,b
    and 7
    ld (wFlight),a
    ld e,a
    ld a,c
    inc e
bitof:
    dec e
    jr z,test
    rrca
    jr bitof
test:
    and 1
    jr z,seek
    ld bc,{WIND}
    call thing
    ret nz
    ld l,$4D
    ld (hl),2
    ld a,{GALE}
    jp playSound

; ---- our objects; d = the object
objects:
    ld e,$44
    ld a,(de)
    or a
    jr nz,living
    inc a
    ld (de),a
    call initGraphics
    ld e,$42
    ld a,(de)
    cp {WIND}
    jp nz,$1E30                 ; objectSetVisible83
    ld h,d
    ld l,$5B
    ld (hl),9
    inc l
    ld (hl),9
    inc l
    ld (hl),$28                 ; always in video memory
    ld a,1
    call setAnimation
    jp $1E15                    ; objectSetVisible80
living:
    ld e,$42
    ld a,(de)
    or a
    jr z,raft
    dec a
    jr z,plank
; the whirlwind
    call animate
    ld h,d
    ld l,$4D
    inc (hl)
    inc (hl)
    ld a,(wRide)
    cp 3
    jr z,aloft
    ld a,(hl)
    cp $F0
    jp nc,deleteSelf
    ld a,(linkX)
    sub (hl)
    add a,6
    cp 13
    ret nc
    ld a,3
    ld (wRide),a
    ret
aloft:
    ld a,(hl)
    ld (linkX),a
    ld b,a
    ld a,(wFrame)
    rrca
    rrca
    and 3
    ld (linkDir),a
    ld a,b
    cp $E8
    ret c
    ld a,(wFlight)
    ld c,a
    ld b,0
    ld hl,landings
    add hl,bc
    add hl,bc
    ld a,(hl+)
    ld c,(hl)
    ld hl,$CC63
    ld (hl),{0x80 | GROUP}
    inc l
    ld (hl+),a
    ld (hl),5                   ; dropped from above
    inc l
    ld (hl),c
    inc l
    ld (hl),3
    xor a
    ld (wRide),a
    jp deleteSelf
raft:
    ld a,(wRide)
    or a
    jp z,deleteSelf
    ld h,d
    ld l,$4B
    ld a,(linkY)
    add a,5
    ld (hl+),a
    inc l
    ld a,(linkX)
    ld (hl),a
    ret
plank:
    ld a,(wLadder)
    inc a
    ret nz
    jp deleteSelf
"""


# NES addresses, the same in both revisions we accept: rooms where the ladder works
# outdoors, and the ways through the two mazes.
LADDER_ROOMS = (7, 0xF20D, 6)
WIND_FROM = 1, 0xA010               # the rooms west of where the whirlwind stops, by level
MAZE_STEPS = (1, 0xAD97, 8)
FOREST, MOUNTAIN = 0x61, 0x1B
DOCKS = (0x55, 0x80), (0x3F, 0x60)  # NES rooms and columns
DOCK_ROW = 0x40
COAST, COAST_HEART = 0x5F, (11, 5)  # a heart container beyond the reach of Link's feet


def install(gb, world, ts):
    from . import dungeons                  # which needs this module
    records = [bytes(r) for r in secrets(world, ts)]
    tables = {
        "secrets": b"".join(records) + b"\xFF",
        "docks": b"".join(bytes([r, x - 16 * (DROP + 1) + 8]) for r, x in DOCKS) + b"\xFF",
        "narrows": bytes(world.rom.read(*LADDER_ROOMS)) + b"\xFF",
        "falsewalls": b"".join(bytes([group - GROUP << 7 | room & 0x7F, at, in_only])
                               for group, room, at, in_only in dungeons.passages(world)) + b"\xFF",
        "landings": b"".join(bytes(landing(world, ts, n)) for n in range(1, 9))}
    source = SOURCE.format(DOCK_ROW=DOCK_ROW)
    names = {**VARS, **ENGINE, **dict.fromkeys(tables, 0)}
    end = CODE + len(assemble(source, CODE, names)[0])
    for name, data in tables.items():
        names[name] = end
        end += len(data)
    code, at = assemble(source, CODE, names)
    gb.write(BANK, CODE, code + b"".join(tables.values()))
    _hooks(gb, at)
    _things(gb, at)
    _mazes(gb, world)


def secrets(world, ts):
    """(room, kind, what to act on, what appears, its tile, the ground there, statue)
    for each secret; squares as the game counts them, 16 to a row."""
    out = []
    for r, (_, kind, _, _) in entrances(world).items():
        if kind == "open":
            continue
        x, y = ts.reveal(r)
        at = {k: (sy << 4 | sx - DROP - 1) for sx, sy, k in world.overworld_room(r)["special"]}
        spot = y << 4 | x
        rock = at.get("push rock")
        out.append((r, KINDS[kind], at.get(kind, spot), spot,
                    DOORS[0] if kind == "bombable wall" else STAIRS,
                    ts.layouts[r][rock - 16] if rock else ground(ts, r), ts.layouts[r][spot]))
    ids, columns = world.rom.read(4, 0x8CB2, 7), world.rom.read(4, 0x8CB9, 7)
    bracelet, heart = ITEMS[0x14], ITEMS[0x1A]
    for r, at, item in ((0x24, 0x40 | (columns[ids.index(0x24)] >> 4) - DROP - 1, bracelet),
                        (COAST, COAST_HEART[1] << 4 | COAST_HEART[0], heart)):
        statue = ts.layouts[r][at] if item is bracelet else 0
        out.append((r, LYING, at, at, item.treasure, item.subid, statue))
    return out


def ground(ts, room):
    """The commonest plain ground on a screen."""
    tiles = [ts.layouts[room][y * 16 + x] for y in range(ROWS) for x in range(W)
             if ts.at(room % 16 * W + x, room // 16 * ROWS + y) in GROUNDS | {SAND}]
    return max(sorted(set(tiles)), key=tiles.count)


def landing(world, ts, level):
    """Where the whirlwind puts Link down: by the mouth of the level, not in it. In the second
    quest most levels have moved, but as on the NES the wind still goes where they were."""
    r, mouths = world.rom.read(*WIND_FROM, 8)[level - 1] + 1, entrances(world)
    x, y = mouths[r][3] if r in mouths and mouths[r][0] == level else (W // 2, ROWS // 2)
    solid = ts.collision[ts.regions[r]]
    free = [(abs(sx - x) + abs(sy - y - 1), sy, sx) for sy in range(1, ROWS - 1)
            for sx in range(1, W - 1) if not solid[ts.layouts[r][sy * 16 + sx]]
            and ts.at(r % 16 * W + sx, r // 16 * ROWS + sy) in GROUNDS | {SAND}]
    _, y, x = min(free)
    return r, y << 4 | x


def _hooks(gb, at):
    def word(a):
        return a.to_bytes(2, "little")

    def far(name):
        return f"ld e,{BANK}\n ld hl,{at[name]}\n call $008A\n"
    code, _ = assemble(f"call $5FDA\n ld e,{BANK}\n ld hl,{at['room']}\n jp $008A", CALLS)
    gb.write_free(0, CALLS, code)
    gb.write(4, 0x5D94, b"\xCD" + word(CALLS), expect=b"\xCD\xDA\x5F")

    # Link's own update, once nothing else holds him.
    code, _ = assemble(f"""
        call $2B04              ; decPegasusSeedCounter
        {far("frame")}
        ld a,b
        or a
        ret z
        pop hl                  ; carried: he does nothing else
        jp $5BAE                ; animateLinkStanding""", 0x7F80)
    gb.write_free(5, 0x7F80, code)
    gb.write(5, 0x54AB, b"\xCD\x80\x7F", expect=b"\xCD\x04\x2B")

    # tryToBreakTile, before it asks what the tile is.
    code, _ = assemble(f"""
        push de
        {far("broken")}
        pop de
        ld a,b
        or a
        ld hl,$75C0
        ret z
        pop hl
        scf
        ret""", 0x7F80)
    gb.write_free(6, 0x7F80, code)
    gb.write(6, 0x472A, b"\xCD\x80\x7F", expect=b"\x21\xC0\x75")

    code, _ = assemble(f"ld e,{BANK}\n ld hl,{at['tune']}\n jp $008A", 0x7FC0)
    gb.write_free(6, 0x7FC0, code)       # where the game called for one of the animals
    gb.write(6, 0x4D08, b"\xCD\xC0\x7F\0\0\0", expect=b"\x01\x80\x5F\xCD\xB1\x24")


def _things(gb, at):
    def word(a):
        return a.to_bytes(2, "little")
    code, _ = assemble(f"ld e,{BANK}\n ld hl,{at['objects']}\n jp $008A", 0)
    gb.write(8, 0x5138, code, expect=b"\xFA\x02\xCC")
    looks = 0x7F00
    raft, ladder = (bytes([items.SHEET, 2 * items.ICONS[n].slot, items.PALETTES[n] << 4])
                    for n in ("raft", "ladder"))
    gb.write_free(0x3F, looks, raft + ladder + bytes([0, 0x28, 0x11]))
    gb.write(0x3F, 0x6424 + 3 * THING, bytes([looks & 0xFF, 0x80, looks >> 8]),
             expect=b"\0\0\0")
    # Two 8x16 sprites side by side; the wind turns by swapping and mirroring them.
    flipped = bytes([2, 8, 0, 2, 0x20, 8, 8, 0, 0x20])
    gb.write_free(0x13, 0x7F00, flipped)
    lists = 0x7000
    still, turning = lists + 8, lists + 13
    gb.write_free(0x14, lists, word(still) + word(turning) + word(0x4130) + word(0x7F00) +
                  bytes([0x7F, 0, 0, 0xFF, 0xFC, 3, 0, 0, 3, 2, 0, 0xFF, 0xF9]))
    gb.write(0x14, 0x5325 + 2 * THING, word(lists))
    gb.write(0x14, 0x54F5 + 2 * THING, word(lists + 4))


def _mazes(gb, world):
    """The game's own maze in its woods, with the NES's two mazes instead."""
    way = {8: 0, 1: 1, 4: 2, 2: 3}                        # NES direction bits to ours
    steps = [way[b] for b in world.rom.read(*MAZE_STEPS)]
    start = 0x5DD3
    code, _ = assemble(f"""
        ld b,1                  ; the forest always lets him out to the east
        ld hl,forest
        ld a,(${ENGINE["wActiveRoom"]:x})
        cp {FOREST}
        jr z,which
        ld b,3                  ; and the mountain to the west
        ld hl,mountain
    which:
        ld a,($CC53)            ; steps he has got right
        ld e,a
        ld d,0
        add hl,de
        ld a,($CD02)
        and 3
        cp (hl)
        jr nz,wrong
        ld a,e
        cp 3
        jr nz,further
        ld a,{SOLVED}
        call $0C74
        jp $5DA5                ; screenTransitionStandard
    further:
        inc a
        jr again
    wrong:
        cp b
        jp z,$5DA5
        xor a
    again:                      ; the same screen once more
        ld ($CC53),a
        scf
        ret
    forest:
        db {",".join(map(str, steps[:4]))}
    mountain:
        db {",".join(map(str, steps[4:]))}""", start)
    if len(code) > 0x98:
        raise ValueError("the mazes do not fit")
    gb.write(1, start, code, expect=b"\xCD\xEF\x5D")
    gb.write(1, 0x5DB5, b"\xC9\x5D", expect=b"\xC5\x5D")        # nothing in group 0
    gb.write(1, 0x5DB5 + 2 * GROUP, b"\xC5\x5D", expect=b"\xC9\x5D")
    gb.write(1, 0x5DC5, bytes([FOREST, 0, MOUNTAIN, 0]), expect=b"\x40\0\xC9\x01")
