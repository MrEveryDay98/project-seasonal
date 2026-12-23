"""Zelda 1's own sprites in the running game, when the setting `options.LOOK` asks for them.

As on the NES, the whole of its sprite table is in video memory at once: 256 tiles, just the
room Seasons gives to the sheets of its objects. Which 256 depends on the level. So with
this look no sheet is loaded and no object has a tile of its own any more; a picture names
the NES's tiles itself (nespictures.py). Nothing but looks is touched: every object keeps
its code, its timing and its size, and all that is asked here is which picture a frame of
its animation stands for.

The game draws dozens of objects in a frame and has no time to spare, so with its own look
the drawing has to go on exactly as before. That is why our pictures look like empty ones to
it: each has an address of its own in a row of zeros in bank $15 (`EMPTY`). Only what the
game does with a picture of no sprites is changed: there we look up what it stands for.

No memory is used but what the engine has for the same purpose anyway.
"""
from . import nescolors, nespictures as pictures, nestiles, options
from .asm import assemble
from .sprites import from_nes

BANK, TILE_BANK = 0x44, 0x45
PAGES = {"interactions": 0x40, "enemies": 0x42, "parts": 0x43, "items": 0x44, "rooms": 0x45}
CODE_AT = 0x4700                           # after those tables; and then the pictures
PLACES = 0x7C00                            # where each of them is
STEP = 0x200                               # as much as the engine copies in a frame
LEVELS = range(10)                         # 0 is the overworld and its caves
DUNGEON, GROUP, ROOM, FRAME = 0xCC55, 0xCC49, 0xCC4C, 0xCC00
KEESE = {0x1B: pictures.BLUE, 0x1C: pictures.RED, 0x1D: pictures.LEVEL}
# Where the NES has the monsters with a row of their own, which, and Ganon's colours
BOSS_ROWS, BOSS_KINDS, TRANSFERS, GANON_COLOURS = 0xEA59, 0xEA62, 0xA000, 0xAF64

# class: (page of our table, the site that asks "which picture is frame bc/2 of object de?",
# the engine's table of pictures, the bank that is in)
LOOKUPS = {"interactions": (0, 0x25CB, 0x54F5, 0x14), "enemies": (0, 0x2772, 0x6EF7, 0x0C),
           "parts": (0, 0x28CF, 0x7237, 0x15), "items": (7, 0x49CA, 0x6461, 7)}
ASK, DRAW, SHADOW, DYE, GRASS = 0x0020, 0x3EDD, 0x3EF1, 0x3F64, 0x00E8     # free in bank 0
OBJECT, AIM = 0x3F33, 0x3FAD                                               # the same
EMPTY = 0x15, 0x7B00                       # as many zeros as we have pictures, at most 512
LINK_STUB, LOAD_STUB, ROOM_STUB, COMMON_STUB = 0x78B6, 0x714B, 0x717B, 0x75BB   # banks 6, $3F, $3F, 2
REFRESH, UNUSED = 0x4154, 0x4327       # in bank $3F: what a scroll ends with, and its first step


def word(n):
    return n.to_bytes(2, "little")


# -- tiles and colours ---------------------------------------------------------

def tile_sets(rom):
    """The pieces of the NES's sprite table: {name: (first tile, tiles)}, and what each
    level's table is made of."""
    def piece(first, bank, pointer, length):
        return first, from_nes(rom.read(bank, rom.word(bank, pointer), length))
    sets = {"common": piece(0, 2, 0x8000, 0x700), "more": piece(0x70, 1, 0x8D3B, 0x1E0),
            "overworld": piece(0x8E, 3, 0x802E, 0x720), "levels": piece(0x8E, 3, 0x802A, 0x100)}
    use = {0: ("common", "more", "overworld")}
    for level in LEVELS[1:]:
        names = []
        for first, table, length in (0x9E, 0x8000, 0x220), (0xC0, 0x8014, 0x400):
            name = f"{first:x}-{rom.word(3, table + 2 * level):x}"
            sets[name] = piece(first, 3, table + 2 * level, length)
            names.append(name)
        use[level] = ("common", "more", "levels", *names)
    return sets, use


def table(rom, level):
    """All 256 tiles as they are in video memory."""
    sets, use = tile_sets(rom)
    out = bytearray(0x1000)
    for name in use[level]:
        first, tiles = sets[name]
        out[16 * first:16 * first + len(tiles)] = tiles
    return bytes(out)


def dots(tiles):
    return [[(tiles[i] >> b & 1) | (tiles[i + 1] >> b & 1) << 1 for b in range(7, -1, -1)]
            for i in range(0, len(tiles), 2)]


def undots(rows):
    return b"".join(bytes(sum((d >> plane & 1) << 7 - i for i, d in enumerate(row)) for plane in (0, 1))
                    for row in rows)


def slanted(tile):
    """An upright picture of 8x16 turned an eighth to the right, as 16x16 in two halves.

    Each new dot takes the commonest of the nine colours that fall into it."""
    rows, fine, out = dots(tile), (-1 / 3, 0, 1 / 3), []
    for y in range(16):
        line = []
        for x in range(16):
            seen = []
            for dy in fine:
                for dx in fine:
                    a, b = x - 7.5 + dx, y - 7.5 + dy
                    i, j = round((a + b) * 0.7071 + 3.5), round((b - a) * 0.7071 + 7.5)
                    seen.append(rows[j][i] if 0 <= i < 8 and 0 <= j < 16 else 0)
            line.append(max((1, 2, 3, 0), key=seen.count))
        out.append(line)
    return undots(row[:8] for row in out) + undots(row[8:] for row in out)


def extras(rom):
    common = from_nes(rom.read(2, rom.word(2, 0x8000), 0x700))
    heart = from_nes(rom.read(2, rom.word(2, 0x8004), 0x20))
    ground = nestiles.patterns(rom, True), nestiles.patterns(rom, False)
    pushed = [ground[first == 0xB0][first:first + 4] for first in pictures.PUSHED]
    return (heart + slanted(common[16 * 0x20:16 * 0x22]) + slanted(common[16 * 0x4A:16 * 0x4C])
            + b"".join(t for tiles in pushed for t in tiles))


def palettes(rom, level, last=None):
    """The level's four rows, and Link's again with the blue and with the red ring. `last` is
    another fourth row."""
    info = rom.word(6, 0x8014 + 2 * level)
    rows = rom.read(6, info + 0x13, 16)
    rows = [rows[i:i + 4] for i in range(0, 16, 4)]
    rows[3] = last or rows[3]
    cloth = 0x32, 0x16
    return b"".join(map(nescolors.words, rows + [bytes([rows[0][0], c]) + rows[0][2:] for c in cloth]))


# The fourth row changes from room to room. In a level it goes with the first monster if that
# is one of nine; outdoors with the thing that can be pushed there. These are the numbers the
# NES has for the pieces of data that change it.
ROCK_EVEN, ROCK_ODD, GRAVE, NO_ROCK = 0x22, 0x24, 0x20, 0x7A
GANON = 0x3E


def fourth_row(rom, number):
    at = rom.word(6, TRANSFERS + number)
    return rom.read(6, at + 3, 4)                  # after the address and the length


def row_of_room(rom, level, monsters):
    """None for the level's own."""
    if monsters and monsters[0] == GANON:          # his own two come besides; this is his ashes'
        return bytes([0x0F]) + rom.read(4, GANON_COLOURS + 6, 3)
    kinds = rom.read(7, BOSS_KINDS, 9)
    if monsters and monsters[0] in kinds:
        return fourth_row(rom, rom.read(7, BOSS_ROWS, 9)[kinds.index(monsters[0])])
    return None


def row_outdoors(rom, room):
    """`room` as in world.py. The last thing counts, as the NES goes over the squares."""
    thing = room["special"][-1][2] if room["special"] else None
    odd = room["palette_inner"] & 1
    return fourth_row(rom, {"push gravestone": GRAVE, "push rock": ROCK_ODD if odd else ROCK_EVEN}
                      .get(thing, NO_ROCK))


def ganon(rom):
    """Blue, and brown."""
    colours = rom.read(4, GANON_COLOURS, 6)
    return b"".join(nescolors.words(b"\x0F" + c) for c in (colours[3:], colours[:3]))


# What a picture starts with: a kind of palette and the number of sprites, or a choice
FIXED, OF_ITS_OWN, OF_LINK, TIMED, TESTED = 0x50, 0x60, 0x70, 0x80, 0x90


# -- pictures as data ----------------------------------------------------------

class Data:
    """Collects bytes in our bank, everything only once."""

    def __init__(self, at):
        self.at, self.out, self.known, self.places = at, bytearray(), {}, []

    def add(self, data):
        if data not in self.known:
            self.known[data] = self.at + len(self.out)
            self.out += data
        return self.known[data]

    def picture(self, p):
        if isinstance(p, pictures.Timed):
            return self.add(bytes([TIMED, p.mask]) + word(self.picture(p.later)) + word(self.picture(p.first)))
        if isinstance(p, pictures.If):
            return self.add(bytes([TESTED]) + word(p.where) + bytes([p.value]) + word(self.picture(p.then))
                            + word(self.picture(p.other)))
        kinds = {OF_ITS_OWN if s.look & pictures.OWN else FIXED if s.look & 7 else OF_LINK for s in p.sprites}
        if len(kinds) > 1 and not p.mode:
            raise ValueError("a picture has one kind of palette")
        out = bytes([(p.mode << 4 or max(kinds, default=FIXED)) | len(p.sprites)])
        for s in p.sprites:
            out += bytes([s.y + 16 & 255, s.x + 8 & 255, s.tile, s.look & ~pictures.OWN & 255])
        return self.add(out)

    def pointer(self, p):
        """What an object gets as the address of its picture: one of the zeros. The upper two
        bits say bank $15."""
        at = self.picture(p)
        if at not in self.places:
            self.places.append(at)
        return word(EMPTY[1] + self.places.index(at) | 0xC000)

    def frames(self, what):
        if what == pictures.KEEP:
            return self.add(b"\xFE")
        if isinstance(what, pictures.Subids):
            entries = [(255 if k is None else k, v) for k, v in what.items()]
            entries.sort(key=lambda e: e[0])
            if entries[-1][0] != 255:
                entries.append((255, [pictures.NOTHING]))
            return self.add(b"\xFF" + b"".join(bytes([k]) + word(self.frames(v)) for k, v in entries))
        return self.add(bytes([len(what)]) + b"".join(map(self.pointer, what)))


# -- code ----------------------------------------------------------------------

CODE = """
; ---- which picture: hl = the engine's table, de = the object's id, bc = twice the frame
look:
    ld a,l
    push af
    ld h,interactions
    cp $F5
    jr z,table
    ld h,enemies
    cp $F7
    jr z,table
    ld h,parts
    cp $37
    jr z,table
    ld h,items
table:
    ld a,(de)
    add a,a
    ld l,a
    jr nc,near
    inc h
near:
    call follow
entry:
    ld a,(hl)
    cp $FE
    jr z,leave              ; keep the picture it has
    jr c,frames
    inc hl                  ; by subid
    inc e
    ld a,(de)
    dec e
    push bc
    ld b,a
subid:
    ld a,(hl+)
    cp $FF
    jr z,found
    cp b
    jr z,found
    inc hl
    inc hl
    jr subid
found:
    pop bc
    call follow
    jr entry
frames:
    add a,a
    dec a
    cp c
    jr nc,known
    ld c,0                  ; a frame nobody uses
known:
    inc hl
    add hl,bc
    call follow
    ld a,e
    and $C0
    add a,$1E
    ld e,a
    ld a,l
    ld (de),a
    inc e
    ld a,h
    ld (de),a
leave:                      ; end as the engine's routine would have
    pop af
    pop hl
    cp $37
    jp z,partend
    cp $61
    jp nz,usualend
    ld a,7
    jp setbank
follow:
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    ret

; ---- Link: c = the frame he should show
link:
    ld hl,poses
    ld b,0
    add hl,bc
    ld l,(hl)
    ld h,0
    add hl,hl
    ld bc,small
    ld a,(shield)
    cp 2
    jr c,arm
    ld bc,magic
arm:
    add hl,bc
    ld a,(hl+)
    ld e,$1E
    ld (de),a
    inc e
    ld a,(hl)
    ld (de),a
    ret

; ---- draw an object: hl = its $xB. This stands for what the engine does before it draws, and
; for the drawing, and leaves the engine nothing to do. It runs for every object in every frame,
; so it is long rather than slow.
object:
    ldh a,($AA)             ; the camera
    ld c,a
    ldh a,($A8)
    ld b,a
    ld a,(hl+)
    sub b
    add a,$10
    ld b,a
    inc l
    ld a,(hl+)
    sub c
    ldh ($8D),a
    inc l
    ld a,(hl)               ; the height
    add a,b
    ldh ($8C),a
    ld a,l
    add a,$0B
    ld l,a
    ld a,(hl+)
    rlca
    ret nc                  ; not to be seen
    ld a,(hl+)              ; the palette it has by nature
    ld c,a
    ld a,(hl+)              ; and the one it shows
    ldh ($8F),a
    inc l
    ld e,(hl)
    inc l
    ld a,(hl)
    sub emptyhigh
    cp 2
    jr nc,foreign
    push hl
    ld h,a
    ld l,e
    add hl,hl
    ld de,places
    add hl,de
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    pop de
    jr painted
foreign:                    ; a picture of the game's own
    ld a,l
    sub $14
    ld l,a
    jp $0F50

; ---- the same while the screen scrolls: the engine has done the first part, and hl is one
; after the zero. On the stack is the object's place in the list of them all.
draw:
    dec hl
    ld a,h
    sub emptypage
    cp 2
    jr nc,gone              ; really empty
    ld h,a
    add hl,hl
    ld bc,places
    add hl,bc
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    pop bc
    push bc
    ld a,(bc)               ; the object's $xB
    ld e,a
    inc c
    ld a,(bc)
    ld d,a
    set 4,e
    ld a,(de)
    ld c,a
    call painted
gone:
    pop hl
    ld (hl),0
    ret

; ---- hl = the picture, de = somewhere in the object from $x8 on, c = its natural palette
painted:
    ldh a,($8F)
    xor c
    and 7
    jr z,steady
    ldh a,($8F)
    and 7
    cp 5
    jr z,hurt
steady:
    ld a,e
    cp $C0
    jr nc,calm              ; a part
    cp $80
    jr c,friend
living:                     ; a monster, or Link: hurt?
    ld a,e
    and $C0
    add a,$2B
    ld e,a
    ld a,(de)
    dec a
    cp $7F
    jr nc,calm
hurt:
    ld a,(frame)
    and 3
    or $80
    ld c,a
    jr set
friend:
    ld a,d
    cp $D0
    jr nz,calm
    bit 6,e
    jr z,living
calm:
    res 7,c
set:
    ld a,c
    ldh ($8E),a             ; bit 7: this palette for every sprite, whatever it says itself
walk:
    ld a,(hl)
    cp $80
    jr c,list
    inc hl
    cp $90
    jr nc,test
    ld a,(frame)
    and (hl)
    inc hl
    jr z,other
take:
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    jr walk
other:
    inc hl
    inc hl
    jr take
test:
    ld a,(hl+)
    ld c,a
    ld a,(hl+)
    ld b,a
    or a
    jr nz,anywhere
    ld a,e
    and $C0
    add a,c
    ld c,a
    ld b,d
anywhere:
    ld a,(bc)
    cp (hl)
    inc hl
    jr nz,other
    jr take

list:                       ; how the palettes come about, and the number of sprites
    ld c,a
    and $0F
    jp z,end
    ldh a,($8E)
    ld b,a
    rlca
    jp c,same
    ld a,c
    and $F0
    cp fixed
    jp c,moody
    jr z,none
    cp own
    ld a,b
    jr z,add
ring:                       ; Link's row goes with his ring
    ld a,($D01B)
    and 3
    jr z,add
    add a,3
    jr add
none:
    xor a
add:                        ; b: what is added to each sprite's own bits
    and 7
    ld b,a
    ldh a,($8F)
    and $80
    or b
    ld b,a
    ld a,c
    and $0F
    ld c,a
    inc hl
    ldh a,($9D)
    ld e,a
    cp $A0
    jp nc,end
    ld d,$CB
quick:
    ldh a,($8C)
    add a,(hl)
    inc hl
    cp $A0
    jr nc,unseen
    ld (de),a
    ldh a,($8D)
    add a,(hl)
    cp $A8
    jr nc,unseen
    inc e
    ld (de),a
    inc hl
    inc e
    ld a,(hl+)
    ld (de),a
    inc e
    ld a,(hl+)
    or b
    ld (de),a
    inc e
    ld a,e
    cp $A0
    jr z,full
    dec c
    jr nz,quick
full:
    ld a,e
    ldh ($9D),a
end:
    or a                    ; no carry: the engine need not draw
    ret
unseen:
    inc hl
    inc hl
    inc hl
    dec c
    jr nz,quick
    jr full

moody:                      ; it changes with the time or the room
    cp $20
    jr z,blink
    jr nc,byroom
    ld a,(frame)
    and 3
    jr all
blink:
    ld a,(frame)
    rrca
    rrca
    rrca
    and 1
    inc a
    jr all
byroom:
    push hl
    call inroom
    pop hl
all:
    ld b,a
same:                       ; all sprites have the palette in b
    ld a,b
    and 7
    ld b,a
    ldh a,($8F)
    and $80
    or b
    ld b,a
    ld a,c
    and $0F
    ld c,a
    inc hl
    ldh a,($9D)
    ld e,a
    cp $A0
    jr nc,end
    ld d,$CB
slow:
    ldh a,($8C)
    add a,(hl)
    inc hl
    cp $A0
    jr nc,hidden
    ld (de),a
    ldh a,($8D)
    add a,(hl)
    cp $A8
    jr nc,hidden
    inc e
    ld (de),a
    inc hl
    inc e
    ld a,(hl+)
    ld (de),a
    inc e
    ld a,(hl+)
    and $68
    or b
    ld (de),a
    inc e
    ld a,e
    cp $A0
    jr z,full
    dec c
    jr nz,slow
    jr full
hidden:
    inc hl
    inc hl
    inc hl
    dec c
    jr nz,slow
    jr full

; ---- palettes: hl = the game's data, de = where to, b = how many. Carry must stay.
dye:
    ld a,d
    cp $DE
    jr nz,usual
    ld a,e
    cp $C0
    jr z,first
    cp $F0
    jr nz,usual
    ld a,(dungeon)          ; Ganon has two of his own
    cp 9
    jr nz,usual
    ldh a,($A5)
    or $C0
    ldh ($A5),a
    ld b,2
    ld hl,ganon
    pop af
    ret
usual:
    jp dyeusual
first:
    ld a,h
    cp $48
    jr nz,usual
    ld a,l
    cp $40
    jr nz,usual
    call colourset
    pop af
    ret
inroom:                     ; what is noted for this room: colours, and in the lower bits Keese
    ld a,(group)
    and 1
    add a,rooms
    ld h,a
    ld a,(room)
    ld l,a
    ld a,(hl)
    ret
colourset:                  ; hl = the colours for this room
    call inroom
    rrca
    rrca
    rrca
    and $1F
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    push de
    ld d,h
    ld e,l
    add hl,hl
    add hl,de
    ld de,colour
    add hl,de
    pop de
    ret
palette:                     ; now that the room is known: on a warp it was not, above
    call colourset
    ldh a,($70)
    push af
    ld a,2
    ldh ($70),a
    ld de,$DEC0
    ld b,48
copy:
    ld a,(hl+)
    ld (de),a
    inc e
    dec b
    jr nz,copy
    ldh a,($A5)
    or $3F
    ldh ($A5),a
    pop af
    ldh ($70),a
    ret
level:
    ld a,(dungeon)
    cp 10
    ret c
    xor a
    ret

; ---- tiles: all of the level's. With the screen on that takes some frames.
load:
    call palette
    call level
    add a,a
    ld hl,sets
    ld e,a
    ld d,0
    add hl,de
    call follow
piece:
    ld a,(hl+)
    or a
    ret z
    dec a
    ld b,a
    ld a,(hl+)
    ld e,a
    ld a,(hl+)
    ld d,a
    ld a,(hl+)
    push hl
    ld h,(hl)
    ld l,a
    ld c,tilebank
    call $0566              ; queueDmaTransfer
    ldh a,($40)
    rlca
    call c,$08C7            ; wait for it
    pop hl
    inc hl
    jr piece
"""


def install(gb, world, rooms=()):
    """`rooms`: (group, room, level, its monsters by their NES numbers) of the levels."""
    rom = world.rom
    places = _tiles(gb, rom)
    # The code comes first, so that it does not move; what it refers to is found on a second go
    names = {**PAGES, "fixed": FIXED, "own": OF_ITS_OWN, "shield": 0xC6A9, "frame": FRAME, "room": ROOM, "group": GROUP, "dungeon": DUNGEON,
             "tilebank": TILE_BANK, "emptypage": EMPTY[1] >> 8, "emptyhigh": EMPTY[1] >> 8 | 0xC0, "places": PLACES, **_bank_0(gb)}
    unknown = dict.fromkeys(("poses", "small", "magic", "ganon", "colour", "sets"), 0)
    data = Data(CODE_AT + len(assemble(CODE, CODE_AT, {**names, **unknown})[0]))
    frames, small, magic = pictures.link()
    lists = [data.add(b"".join(places[n] for n in (*tile_sets(rom)[1][level], "extras")) + b"\0")
             for level in LEVELS]
    notes, colours = _colours(world, rooms)
    code, labels = assemble(CODE, CODE_AT, {
        **names, "ganon": data.add(ganon(rom)), "sets": data.add(b"".join(map(word, lists))),
        "colour": data.add(colours),
        "poses": data.add(bytes(frames)), "small": data.add(b"".join(map(data.pointer, small))),
        "magic": data.add(b"".join(map(data.pointer, magic)))})
    gb.write(BANK, CODE_AT, code)
    _classes(gb, data, world.quest)
    gb.write(BANK, PAGES["rooms"] << 8, notes)
    if data.at + len(data.out) > PLACES or len(data.places) > 512:
        raise ValueError("the NES pictures do not fit in their bank")
    gb.write(BANK, data.at, bytes(data.out))
    gb.write(BANK, PLACES, b"".join(map(word, data.places)))
    gb.write_free(*EMPTY, bytes(len(data.places)))
    _hooks(gb, labels)


def _tiles(gb, rom):
    """Writes them, and gives for each set the pieces to load: (sixteenths, where to, from)."""
    at, places = 0x4000, {}
    sets = {name: (0x8000 + 16 * first, tiles) for name, (first, tiles) in tile_sets(rom)[0].items()}
    sets["extras"] = 0x8001, extras(rom)               # bit 0: the other bank of video memory
    for name, (to, tiles) in sets.items():
        gb.write(TILE_BANK, at, tiles)
        places[name] = b"".join(bytes([min(len(tiles) - i, STEP) // 16]) + word(to + i) + word(at + i)
                                for i in range(0, len(tiles), STEP))
        at += len(tiles)
    return places


def _classes(gb, data, quest):
    known = {"interactions": pictures.INTERACTIONS,
             "enemies": {**pictures.ENEMIES, 0x10: pictures.rope(pictures.CYCLE if quest == 2 else 0)},
             "parts": pictures.PARTS,
             "items": pictures.ITEMS}
    nothing = data.frames([pictures.NOTHING])
    for name in LOOKUPS:
        out = b""
        for i in range(256 if name == "interactions" else 128):
            what = known[name].get(i)
            out += word(nothing if what is None else data.frames(what))
        gb.write(BANK, PAGES[name] << 8, out)


def _colours(world, rooms):
    """A byte for every room, and the sets of colours. In the byte is the number of the set,
    times eight, plus the row of its Keese: they are blue, red or black by the room."""
    rom, sets = world.rom, []
    def note(level, last):
        colours = palettes(rom, level, last)
        if colours not in sets:
            sets.append(colours)
        return sets.index(colours) << 3 | pictures.BLUE
    out = bytearray([note(0, fourth_row(rom, NO_ROCK))]) * 512
    for room in range(0x80):
        out[room] = note(0, row_outdoors(rom, world.overworld_room(room)))
    for group, room, level, monsters in rooms:
        at = (group & 1) << 8 | room
        out[at] = note(level, row_of_room(rom, level, monsters))
        for kind, row in KEESE.items():
            if kind in monsters:
                out[at] = out[at] & 0xF8 | row
    if len(sets) > 32:
        raise ValueError("too many sets of colours")
    return bytes(out), b"".join(sets)


def _bank_0(gb):
    """What has to be reachable from everywhere. The addresses of the code in our bank are
    filled in at the end, so here they are only counted."""
    end = gb.read(0, LOOKUPS["parts"][1], 0x60)
    setbank = b"\xE0\x97\xEA\x22\x22\xC9"             # setrombank; ret
    at = LOOKUPS["parts"][1] + end.index(b"\x3E\x10" + setbank)
    usual = LOOKUPS["enemies"][1]
    usual += gb.read(0, usual, 0x60).index(b"\xF1" + setbank)
    return {"partend": at, "setbank": at + 2, "usualend": usual, "dyeusual": DYE + 7}


def _hooks(gb, labels):
    def stub(bank, at, source):
        code, own = assemble(source.replace("OURS", f"ld a,{BANK}\n ldh ($97),a\n ld ($2222),a"), at,
                             {**labels, "look_is": options.LOOK, "ourbank": BANK, "trees": _trees(gb)})
        gb.write_free(bank, at, code)
        return own

    def call(at, length):
        return b"\xCD" + word(at) + bytes(length - 3)
    stub(0, ASK, """
        ld a,(look_is)
        or a
        jr nz,nes
        ld a,(de)
        db $DF                  ; as it was: rst addDoubleIndex, and get the picture
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        add hl,bc
        ret
    nes:
        OURS
        jp look""")
    for bank, site, table, _ in LOOKUPS.values():
        old = b"\x1A\x21" + word(table) + b"\xDF\x2A\x66\x6F\x09"
        at = site + gb.read(bank, site, 0x60).index(old)
        gb.write(bank, at, b"\x21" + word(table) + bytes([0xC7 | ASK, 0x18, 3, 0, 0, 0]))   # rst, jr
    stub(0, DRAW, """
        ld a,(look_is)
        or a
        jr nz,nes
        pop hl                  ; as it was
        ld (hl),0
        ret
    nes:
        OURS
        jp draw""")
    # Before the engine draws it writes a jump into memory, to what it asks for each object's
    # place. We answer that
    stub(0, OBJECT, """
        OURS
        jp object""")
    stub(0, AIM, f"""
        ld (hl),$50             ; as it was
        inc l
        ld (hl),$0F
        ld a,(look_is)
        or a
        ret z
        ld (hl),{OBJECT >> 8}
        dec l
        ld (hl),{OBJECT & 255}
        inc l
        ret""")
    gb.write(0, 0x0DBF, call(AIM, 5), expect=bytes.fromhex("3E5022360F"))
    # Two ends of the loop over an object's sprites are made one. That leaves room for a jump
    # to us, for pictures of no sprites
    gb.write(0, 0x0E9C, b"\x23\x23\x23\x18\xF1\xC3" + word(DRAW), expect=bytes.fromhex("2323230D20CD18F1"))
    gb.write(0, 0x0E5F, b"\x28\x40", expect=b"\x28\x37")
    at = stub(0, DYE, """
        push af
        ld a,(look_is)
        or a
        jr nz,nes
    dyeusual_:
        ld a,$16
        ldh ($97),a
        ld ($2222),a
        pop af
        ret
    nes:
        OURS
        jp dye""")
    assert at["dyeusual_"] == labels["dyeusual"]
    gb.write(0, 0x0545, call(DYE, 7), expect=bytes.fromhex("3E16E097EA2222"))
    # No shadows, no grass around the feet
    stub(0, SHADOW, """
        ld a,(look_is)
        or a
        ret nz
        ld a,($CC00)
        xor h
        rrca
        ret""")
    gb.write(0, 0x0EE0, call(SHADOW, 3) + b"\xD0\0\0", expect=bytes.fromhex("FA00CCAC0FD0"))
    stub(0, GRASS, """
        cp $FD
        ret nc                  ; no carry: nothing
        ld b,a
        ld a,(look_is)
        or a
        ret nz
        ld a,b
        cp $FA
        sbc a,a
        scf                     ; carry: something, and grass if not zero
        ret""")
    at = 0x0E28 + gb.read(0, 0x0E28, 0x158).index(bytes.fromhex("FEFD3022FEFA3809"))
    gb.write(0, at, call(GRASS, 3) + b"\x30\x21\x20\x0A\0")
    # Link's pictures are copied to video memory one by one; there is nothing to copy now
    stub(6, LINK_STUB, """
        ld c,a
        ld a,(look_is)
        or a
        ld a,c
        jr nz,nes
        ld b,0
        jp $450F
    nes:
        ld d,h
        ld hl,link
        ld e,ourbank
        call $008A              ; interBankCall
        xor a
        ret""")
    gb.write(6, 0x450C, b"\xC3" + word(LINK_STUB), expect=b"\x4F\x06\x00")
    # Sheets of objects and weapons stay where they are; the table takes their place
    at = stub(0x3F, LOAD_STUB, """
    again:                      ; everything has to be loaded once more
        ld a,(look_is)
        or a
        jr nz,nes
        ld a,($CC1A)
        jp $4128
    nes:
        ld hl,load
        ld e,ourbank
        call $008A
        jp trees
    sheet:                      ; b = where to: trees and the digits of prices go to $92
        ld a,b
        cp $92
        jp z,$1670
        ld a,(look_is)
        or a
        ret nz
        jp $1670
    weapon:
        ld a,(look_is)
        or a
        ret nz
        ld hl,$CC1A
        jp $445E""")
    gb.write(0x3F, 0x4125, b"\xC3" + word(at["again"]), expect=b"\xFA\x1A\xCC")
    gb.write(0x3F, 0x4307, b"\xCD" + word(at["sheet"]), expect=b"\xCD\x70\x16")
    gb.write(0x3F, 0x445B, b"\xC3" + word(at["weapon"]), expect=b"\x21\x1A\xCC")
    # At the end of a scroll nothing is loaded, but the colours can change
    stub(0x3F, ROOM_STUB, """
        push af
        ld a,(look_is)
        or a
        jr z,done
        push bc
        push de
        push hl
        ld hl,palette
        ld e,ourbank
        call $008A
        pop hl
        pop de
        pop bc
    done:
        pop af
        jp $4327""")
    gb.write(0x3F, REFRESH, b"\xCD" + word(ROOM_STUB), expect=b"\xCD" + word(UNUSED))
    # The sprites that Seasons has everywhere lie over some of ours, so ours come once more
    stub(2, COMMON_STUB, """
        ld a,$83
        call $0602              ; loadGfxHeader
        ld a,(look_is)
        or a
        ret z
        ld hl,load
        ld e,ourbank
        jp $008A""")
    gb.write(2, 0x512F, call(COMMON_STUB, 5), expect=bytes.fromhex("3E83CD0206"))


def _trees(gb):
    """Where the engine goes on after the objects' sheets."""
    code = gb.read(0x3F, 0x4125, 0x60)
    return 0x4125 + code.index(b"\x5E\x36\x00") - 3
