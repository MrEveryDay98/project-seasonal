"""Caves: the rooms behind the overworld's cave mouths.

The cave of overworld room R is room R of group 5, so every screen's cave has its
own "item taken" flag, as on the NES. All caves share one room layout, drawn with
the tileset of Seasons' own fairy cave.

People and wares are Seasons' own characters and treasures. Each one is an entry
in a table here: a script in the game's script language, plus what to draw. What
they say, sell and charge is read from the NES ROM.
"""
import re
import textwrap

from . import items
from .asm import assemble
from .items import ITEMS
from .tileset import DOORS, DROP, FIRST_CAVE, ROWS, STAIRS as OPENED_STAIRS, compress_layouts

GROUP, OVERWORLD_GROUP = 5, 4
LAYOUT_BANK = 0x43
TILESET, FAIRY_TILESET = 0x1E, 0x4F
MUS_CAVE = 0x0F
ITEM_FLAG = 0x20                  # room flag set when a treasure is picked up

# Seasons' ids. The people below are only met in rooms that this game cannot
# reach, so their code is free to be replaced.
TREASURE = 0x60
OLD_MAN, OLD_WOMAN, WITCH, MERCHANT, MOBLIN = 0x99, 0x9D, 0x43, 0x46, 0x96
WARE = 0x47                       # an item for sale, or free to take
PERSON_AT, ITEM_AT = (0x58, 0x78), (0x78, 0x78)

# The NES cave numbers of each kind.
SWORD, TAKE_ONE, ROADS, DOOR_REPAIR, LETTER = 0x10, 0x11, 0x14, 0x17, 0x18
MASTERS = {0x12: 5, 0x13: 12}      # heart containers they ask for
GAME, HINTS, MEDICINE, ADVICE = 0x16, (0x15, 0x19), 0x1A, (0x1B, 0x1C)
SHOPS, GIFTS = range(0x1D, 0x21), range(0x21, 0x24)
PEOPLE = {0x19: OLD_WOMAN, MEDICINE: WITCH, **dict.fromkeys(ADVICE, OLD_WOMAN),
          **dict.fromkeys(SHOPS, MERCHANT), **dict.fromkeys(GIFTS, MOBLIN)}

# Metatiles of the fairy cave: a7 solid rock, b0-bb walls, e0/e6/e1 the way out,
# 09 a lit brazier, ac paving. ".." is bare earth, filled in by _layout.
ROOM = """
a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7
a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7
a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7 a7
a7 a7 a7 a7 b8 b0 b0 b0 b0 b0 b9 a7 a7 a7 a7
a7 a7 a7 b8 b7 ac ac ac ac ac b6 b9 a7 a7 a7
a7 a7 a7 b3 .. 09 ac ac ac 09 .. b1 a7 a7 a7
a7 a7 a7 b3 .. ac ac ac ac ac .. b1 a7 a7 a7
a7 a7 a7 b3 .. ac ac ac ac ac .. b1 a7 a7 a7
a7 a7 a7 b3 .. .. .. .. .. .. .. b1 a7 a7 a7
a7 a7 a7 ba b5 .. .. .. .. .. b4 bb a7 a7 a7
a7 a7 a7 a7 ba b2 e0 e6 e1 b2 bb a7 a7 a7 a7
"""
EARTH, PEBBLES, STAIRS = 0xEF, 0xA1, 0x45
ROAD_STAIRS = (5, 7), (7, 7), (9, 7)       # the caves that lead to one another


def ptr(addr):
    return addr.to_bytes(2, "little")


def layout(stairs=()):
    out = bytearray()
    for y, row in enumerate(ROOM.split("\n")[1:-1]):
        for x, m in enumerate(row.split()):
            out.append(int(m, 16) if m != ".." else PEBBLES if (x * 3 + y * 5) % 7 == 0 else EARTH)
        out.append(0)
    for x, y in stairs:
        out[y * 16 + x] = STAIRS
    return bytes(out)


def entrances(world):
    """Overworld room -> (cave number, kind, square, exit) for every cave and level of
    the first quest. `kind` is "open" for a mouth in plain view, else what hides it;
    `square` is where the mouth or stairs are or will appear, and `exit` where Link
    stands when he comes out, both in our cropped rooms. The warps of all the caves
    exist from the start, so opening a secret only takes a door square on the map."""
    out = {}
    for r in range(0x80):
        e = world.entrance(r)
        if e:
            kind, square, exit = e
            out[r] = (world.overworld_room(r)["cave"], kind,
                      *((x - DROP - 1, y) for x, y in (square, exit)))
    return out


def game_text(line):
    """An all-capitals NES line as Seasons text: sentence case, 16 letters wide."""
    text, start = "", True
    for c in line.lower():
        text += c.upper() if start else c
        start = c in ".!?" or start and not c.isalpha()
    text = re.sub(r"\b(i|link|zelda|ganon|hyrule)\b", lambda m: m[0].capitalize(), text, flags=re.I)
    text = re.sub(r",(?=\S)", ", ", text)
    return "\x01".join(textwrap.wrap(text, 16)).encode("ascii")


def write_layouts(gb, group, bank, dictionary, streams, first=0):
    """Point one of the game's large-room layout groups at our own data, which
    starts with room `first`."""
    base = 0x4000 + 0x1000 + 0x200
    table, data = bytearray(0x200), bytearray()
    for r, s in enumerate(streams, first):
        table[r * 2:r * 2 + 2] = ptr(0x200 + len(data))
        data += s
    blob = dictionary + table + data
    if len(blob) > 2 * 0x4000:
        raise ValueError("room layouts need more than two banks")
    for i in range(0, len(blob), 0x4000):
        gb.write(bank + i // 0x4000, 0x4000, blob[i:i + 0x4000])
    # roomLayoutGroupTable: large-room format, table and data pointers.
    gb.write(4, 0x4C4C + 8 * group,
             bytes([0, bank]) + ptr(0x4000) + bytes([bank]) + ptr(base) + b"\0")


def install(gb, world, ts):
    caves = {r: e for r, e in entrances(world).items() if e[0] >= FIRST_CAVE}
    roads = world.roads()
    _rooms(gb, caves, roads)
    _warps(gb, caves, roads)
    cast = Cast(gb)
    objects = {n: cast.cave(n, world) for n in sorted({e[0] for e in caves.values()})}
    _objects(gb, {r: objects[e[0]] for r, e in caves.items()})
    _price_tags(gb, [r for r, e in caves.items() if e[0] in cast.priced_caves])
    cast.write()


def _rooms(gb, caves, roads):
    dictionary, streams = compress_layouts([layout(), layout(ROAD_STAIRS)])
    write_layouts(gb, GROUP, LAYOUT_BANK, dictionary, streams)
    table = gb.offset(LAYOUT_BANK, 0x5000)
    common, forked = gb.data[table:table + 2], gb.data[table + 2:table + 4]
    gb.data[table:table + 0x200] = b"".join(
        forked if r in roads else common for r in range(0x100))
    tileset = bytearray(gb.read(4, 0x4C84 + 8 * FAIRY_TILESET, 8))
    tileset[6] = GROUP                                        # layout group
    gb.write(4, 0x4C84 + 8 * TILESET, tileset)
    for r in caves:
        gb.write(4, 0x564C + r, bytes([TILESET]))
        gb.write(4, 0x4B4C + r, bytes([MUS_CAVE]))
        gb.write(1, 0x4E41 + r, b"\0")                        # dungeon properties
    gb.write(4, 0x6083, b"\0\0")                              # single tile changes
    gb.write(4, 0x616E, b"\0")                                # room tile changers


def _warps(gb, caves, roads):
    """Mouths lead to the bottom of the cave; walking out leads back outside."""
    enter, leave, inside, outside = bytearray(), bytearray(), bytearray(), bytearray()
    for n, (r, (_, _, _, (x, y))) in enumerate(caves.items()):
        enter += bytes([0x00, r, n, GROUP << 4 | 4])             # stepping on a door
        leave += bytes([0x0C, r, n, OVERWORLD_GROUP << 4 | 3])   # off the bottom edge
        inside += bytes([r, 0xFF, 0x93])                         # walk in, facing up
        outside += bytes([r, y << 4 | x, 0x01])                  # stand in the mouth
    # Each of three stairs comes out by one of the other three screens' stairs.
    order, stairs, at = list(caves), bytearray(), 0x7D00
    for i, r in enumerate(roads):
        leave += bytes([0x40, r]) + ptr(at + len(stairs))
        for k, (x, y) in enumerate(ROAD_STAIRS):
            to = order.index(roads[(i + k + 1) % 4])
            stairs += bytes([0x80 if k == 2 else 0, y << 4 | x, to, OVERWORLD_GROUP << 4 | 4])
    end = b"\x80\0\0\0"
    if len(outside) > 0x117 or len(enter + end) > 0x180 or 0x7A87 + len(leave + end) > at:
        raise ValueError("too many caves for the warp tables")
    gb.write(4, 0x7907, enter + end)
    gb.write(4, 0x7A87, leave + end)
    gb.write(4, at, stairs)
    gb.write(4, 0x70DF, outside)
    gb.write(4, 0x71F6, inside)


def _price_tags(gb, rooms):
    """Have the game load its price digits in these rooms, as in its shops."""
    at = 0x672A                       # over the list for the original overworld
    data = b"".join(bytes([r, 0x04]) for r in rooms) + b"\0"
    if at + len(data) > 0x6765:
        raise ValueError("too many rooms with prices")
    gb.write(4, at, data, expect=b"\x98\x03")
    gb.write(4, 0x671A + 2 * GROUP, ptr(at))


def _objects(gb, lists):
    """Object lists for the caves, over the lists of the original rooms."""
    at, end = 0x634B, 0x6800
    where, empty = {}, at
    gb.write(0x11, at, b"\xFF")
    at += 1
    for r, things in lists.items():
        if things not in where:
            data = b"\xF2" + b"".join(bytes(t) for t in things) + b"\xFF"
            if at + len(data) > end:
                raise ValueError("no room for the caves' object lists")
            gb.write(0x11, at, data)
            where[things] = at
            at += len(data)
    gb.write(0x11, 0x5F4B, ptr(empty) * 0x80)
    gb.write(0x11, 0x614B, b"".join(ptr(where[lists[r]] if r in lists else empty)
                                    for r in range(0x80)))


# --- code --------------------------------------------------------------------

CODE_BANK = 0x48
STUB_ROOM = {OLD_MAN: (0x0A, 0x5850), OLD_WOMAN: (0x0A, 0x5D2E), WITCH: (0x08, 0x6D18),
             MERCHANT: (0x08, 0x47B0), MOBLIN: (0x0A, 0x55C5), WARE: (0x08, 0x4AC1)}
STUB = f"ld hl,$4000\n ld e,${CODE_BANK:x}\n jp $008A"            # interBankCall

REPAIR_CHARGE = 20
ONCE, SOLID = 1, 2                # flags of a cast member

# Script-callable routines live in CODE_BANK; bank 0 only has the way in.
CALLS = "charge", "fine", "price", "hearts", "heal", "play"
TRAMPOLINE = 0x3F80
CODE = f"""
main:                       ; every person and ware; de = $Dx40
    ld e,$44                ; state
    ld a,(de)
    or a
    jr nz,run
    inc a
    ld (de),a
    call record
    ld a,(hl+)              ; script
    ld c,a
    ld a,(hl+)
    ld b,a
    push bc
    ld c,(hl)               ; treasure to look like, or 0
    inc hl
    ld a,(hl)
    ld e,$78
    ld (de),a               ; flags
    ld a,c
    or a
    jr z,person
    ld h,d                  ; borrow the treasure's id to load its picture
    ld l,$42
    ld b,(hl)
    ld (hl),a
    dec l
    ld (hl),${TREASURE:x}
    push bc
    call $15E9              ; interactionInitGraphics
    pop bc
    ld h,d
    ld l,$41
    ld (hl),${WARE:x}
    inc l
    ld (hl),b
    call $1E03              ; objectSetVisiblec2
    jr script
person:
    call $15E9
script:
    pop hl
    call $24FE              ; interactionSetScript
    ld a,$1F
    call $24F5              ; interactionSetHighTextIndex
run:
    ld e,$78
    ld a,(de)
    ld b,a
    bit 0,b
    jr z,stay
    ld e,$79                ; this is the one that was taken
    ld a,(de)
    or a
    jr nz,stay
    ld a,($CCEA)            ; bit 6: the game or the advice is over
    bit 6,a
    jr nz,vanish
    push bc
    call $1956              ; getThisRoomFlags
    pop bc
    and ${ITEM_FLAG:x}
    jr nz,vanish
stay:
    push bc
    call $250C              ; interactionRunScript
    pop bc
    jp c,$3AD9              ; interactionDelete
    ld e,$41
    ld a,(de)
    cp ${WARE:x}
    jr z,ware
    cp ${WITCH:x}
    jp z,$2686              ; interactionAnimateAsNpc
    jp $2646                ; npcFaceLinkAndAnimate
ware:
    bit 1,b
    ret z
    jp $261D                ; objectPreventLinkFromPassing
vanish:
    ld e,$4B                ; redraw the floor where the price was
    ld a,(de)
    sub $10
    and $F0
    ld c,a
    ld e,$4D
    ld a,(de)
    swap a
    and $0F
    or c
    ld c,a
    ld b,$CF                ; wRoomLayout
    ld a,(bc)
    call $3A52              ; setTile
    call $24AD              ; objectCreatePuff
    jp $3AD9

record:                     ; hl = this subid's entry in the table
    ld e,$42
    ld a,(de)
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    ld bc,records
    add hl,bc
    ret

answer:                     ; what the script reads next
    ld e,$7F
    ld (de),a
    ret

charge:                     ; answer 0 and take c rupees, or answer 1
    ld a,c
    push bc
    call $1739              ; cpRupeeValue
    pop bc
    ld e,$7F
    ld (de),a
    or a
    ret nz
    ld a,c
    jp $1751                ; removeRupeeValue

fine:
    ld a,c
    jp $1751

hearts:                     ; answer 1 if Link has fewer than c quarters
    ld a,($C6A3)
    cp c
    ld a,0
    adc a,0
    jr answer

heal:
    ld a,$29                ; TREASURE_HEART_REFILL, c quarters
    jp $16EB                ; giveTreasure

play:                       ; answer 0 for a loss, 1 for a win, 2 if Link cannot pay
    ld a,c
    call $1739
    or a
    ld a,2
    jr nz,answer
roll:
    call $041A              ; getRandomNumber
    and 7
    cp 6
    jr nc,roll
    add a,a
    ld c,a
    ld b,0
    ld hl,outcomes
    add hl,bc
    ld a,(hl+)
    ld b,a
    ld a,(hl)
    push af
    push bc
    ld a,b
    call $175A              ; getRupeeValue
    ld hl,$CBA8             ; the number shown in the text
    ld (hl),c
    inc hl
    ld (hl),b
    pop bc
    pop af
    ld c,b
    call answer
    or a
    ld a,$28                ; TREASURE_RUPEES
    jp nz,$16EB
    ld a,c
    jp $1751

price:                      ; write price c above the ware
    ld a,c
    call $175A              ; bc = the price in decimal
    ld e,$4D
    ld a,(de)               ; x, in tiles
    srl a
    srl a
    srl a
    dec a
    add a,$A0
    ld l,a
    ld h,$D9                ; w3VramTiles, row 13
    push de
    ldh a,($70)
    push af
    ld a,3
    ldh ($70),a
    ld a,b
    or a
    call nz,digit
    ld a,c
    swap a
    call digit
    ld a,c
    call digit
    pop af
    ldh ($70),a
    ld hl,$D9A0
    ld de,$99A0
    ld bc,$0103
    call $0566              ; queueDmaTransfer
    ld hl,$DDA0
    ld de,$99A1
    ld bc,$0103
    call $0566
    pop de
    ret
digit:
    and $0F
    add a,$30
    ld (hl),a
    set 2,h                 ; attributes
    ld (hl),$03
    res 2,h
    inc l
    ret

outcomes:                   ; six equal chances: money code, won?
    db OUTCOMES
records:
"""
# The three rupees of the money game hold -10 or -40, -10, and +20 or +50, so a pick
# is one of these with equal chances.
OUTCOMES = (10, 0), (40, 0), (10, 0), (10, 0), (20, 1), (50, 1)


# --- what the game calls things ------------------------------------------------

OK_NO = b"\x01\x02\x00"           # "OK / No thanks", from the game's dictionary

# NES item ids with rules of their own. Keys are left out of the shops: a key belongs
# to one level in this engine, so one bought outside has nowhere to go.
BOMBS, LETTER_ITEM = 0x00, 0x15
KEY, HEART_CONTAINER, RED_POTION, HEART = 0x19, 0x1A, 0x20, 0x22
SWORD_ITEM, RUPEES, ONE_HEART = 0x05, 0x28, 0x6E  # treasures, and an unused picture
GIFTS_OF = {10: 2, 30: 4, 100: 6}                 # rupees -> subid of the treasure
RUPEE_PICTURES = {5: 0x29, 10: 0x2A, 20: 0x2B, 30: 0x2B, 50: 0x2C, 100: 0x2D}


def script_bytes(items, at):
    """Resolve a script: numbers, "name:" labels, and references to them as
    "name" (little-endian, for conditions) or "goto name"."""
    size, labels = 0, {}
    for i in items:
        if isinstance(i, str) and i.endswith(":"):
            labels[i[:-1]] = at + size
        else:
            size += {str: 3 if str(i).startswith("goto ") else 2}.get(type(i), 1)
    out = bytearray()
    for i in items:
        if isinstance(i, int):
            out.append(i)
        elif i.startswith("goto "):
            out += b"\xF0" + labels[i[5:]].to_bytes(2, "big")       # and wait a frame
        elif not i.endswith(":"):
            out += ptr(labels[i])
    return bytes(out)


class Cast:
    """Collects people, wares, their scripts and their lines, then writes them."""

    SCRIPTS = 0x67A1, 0x7472          # bank 0B: scripts of unreachable people
    LINES = 0x7B1DD, 0x7BDA4          # file offsets: texts of unreachable people
    LINE_TABLE, TEXT_BASE = 0x72A5E, 0x73382

    def __init__(self, gb):
        self.gb = gb
        self.records = []
        self.script_at = self.SCRIPTS[0]
        self.lines, self.text_at = {}, self.LINES[0]
        self.priced_caves = set()
        self.spare_values = [0x12, 0x11, 0x0E, 0x10, 0x0F, 0x09, 0x0A]    # 900 ... 25
        self._code()
        # A single heart, and rupees that lie on the floor instead of leaving a chest.
        gb.write(0x3F, 0x66DC + 3 * ONE_HEART, b"\x5C\x02\x50", expect=b"\0\0\0")
        for subid in GIFTS_OF.values():
            gb.write(0x15, self.treasure_at(RUPEES, subid), b"\x0A")
        if not hasattr(items, "install"):
            self._stand_ins()

    # -- building blocks
    def _code(self):
        outcomes = ",".join(f"{self.value(n)},{won}" for n, won in OUTCOMES)
        code, labels = assemble(CODE.replace("OUTCOMES", outcomes), 0x4000)
        self.gb.write(CODE_BANK, 0x4000, code)
        self.records_at = labels["records"]
        for bank, addr in STUB_ROOM.values():
            self.gb.write(bank, addr, assemble(STUB, addr)[0])
        ways = "".join(f"{n}:\n ld hl,{labels[n]}\n jr go\n" for n in CALLS)
        ways += f"go:\n ld c,a\n ld e,${CODE_BANK:x}\n jp $008A\n"
        # Link often comes out right beside a door. The game would take the two squares
        # for one wide door, and not let him in again until he had walked away.
        ways += f"single:\n cp ${DOORS[0]:x}\n ret z\n cp ${OPENED_STAIRS:x}\n ret z\n jp $60E2"      # checkTileIsWarpTile
        code, self.calls = assemble(ways, TRAMPOLINE)
        self.gb.write_free(0, TRAMPOLINE, code)
        self.gb.write(1, 0x60C3, b"\xCD" + ptr(self.calls["single"]), expect=b"\xCD\xE2\x60")

    def value(self, rupees):
        """The game's code for an amount of money; amounts it lacks replace others."""
        table = 0x176A
        want = ptr(int(str(rupees), 16))
        for i in range(0x15):
            if self.gb.read(0, table + 2 * i, 2) == want:
                return i
        i = self.spare_values.pop(0)
        self.gb.write(0, table + 2 * i, want)
        return i

    def call(self, name, arg=0):
        return [0xE1, *ptr(self.calls[name]), arg]

    def line(self, text):
        """The index of a line of speech, stored once."""
        # $0C $22: box at the bottom of the screen, so it does not cover anyone.
        data = b"\x0C\x22" + text + b"\0"
        if data not in self.lines:
            if self.text_at + len(data) > self.LINES[1]:
                raise ValueError("too much text in the caves")
            n = self.lines[data] = len(self.lines)
            self._point(self.LINE_TABLE + 2 * n, data)
        return self.lines[data]

    def _point(self, entry, data):
        self.gb.data[self.text_at:self.text_at + len(data)] = data
        self.gb.data[entry:entry + 2] = ptr(self.text_at - self.TEXT_BASE)
        self.text_at += len(data)

    def add(self, who, at, script, picture=0, flags=0):
        """Returns an object list entry."""
        data = script_bytes(script, self.script_at)
        if self.script_at + len(data) > self.SCRIPTS[1]:
            raise ValueError("too many scripts in the caves")
        self.gb.write(0x0B, self.script_at, data)
        self.records.append(ptr(self.script_at) + bytes([picture, flags]))
        self.script_at += len(data)
        return who, len(self.records) - 1, *at

    # -- treasures
    def treasure_at(self, treasure, subid):
        """Where in bank 15 the game describes a treasure object."""
        at = 0x5129 + 4 * treasure
        entry = self.gb.read(0x15, at, 4)
        return int.from_bytes(entry[1:3], "little") + 4 * subid if entry[0] & 0x80 else at

    def _stand_ins(self):
        """Objects for the items the caves use, until items.py installs its own."""
        used = [i for i in ITEMS.values() if i in map(ITEMS.get, (
            0x00, 0x04, 0x06, 0x08, 0x12, 0x15, 0x1A, 0x1C, 0x1F, 0x02))]
        for n, item in enumerate(used):
            base = 0x7930 + 12 * n
            for i in ITEMS.values():
                if i.treasure == item.treasure:
                    text = 0x5A + n
                    self._point(0x724C8 + 2 * text, b"You got the\x01\x09\x01%s\x09\0!\0"
                                % item.name.encode())
                    self.gb.write_free(0x15, base + 4 * i.subid, bytes(
                        [i.grab | 8, i.param, text, i.picture]))
            if item.treasure == SWORD_ITEM:
                self.gb.write_free(0x15, base, b"\x09\x01\x1C\x10")
            self.gb.write(0x15, 0x5129 + 4 * item.treasure, b"\x80" + ptr(base) + b"\0")
        for n, look in (0x6C, b"\x5D\0\x23"), (0x6D, b"\x5D\0\x13"):
            self.gb.write(0x3F, 0x66DC + 3 * n, look)

    # -- scripts
    def person(self, cave, line, sword=False, once=False, then=()):
        """Says their line as soon as Link is inside, and again when asked. With
        `once`, they are gone for good after the room has been marked, by something
        that was taken or otherwise. `then` follows the first telling. The sword lies
        there as the game's own treasure object."""
        n = self.line(line)
        return self.add(PEOPLE.get(cave, OLD_MAN), PERSON_AT, [
            *([0xB0, ITEM_FLAG, "gone"] if once else []),
            0xEB,                                                 # initcollisions
            *([0x84, TREASURE, SWORD_ITEM, *ITEM_AT] if sword else []),
            0xD1, 0xF7,                                           # faded in; wait 40
            0x98, n,                                              # show the text
            0xF0, *then,
            "loop:", *([0xB0, ITEM_FLAG, "taken"] if once and not then else []),
            0xCC, 0x71, 0x01, "talk",                             # A pressed near them
            "goto loop",
            "talk:", 0x8E, 0x71, 0x00,                            # forget the press
            0x98, n, "goto loop",
            "taken:", 0x99, 0xE2,                                 # text closed; puff
            "gone:", 0x00])

    def free(self, x, treasure, subid, picture, weak=None):
        """Something to take by touching it. `weak` is (hearts needed, line)."""
        return self.add(WARE, (ITEM_AT[0], x), [
            0xB0, ITEM_FLAG, "gone",
            0x8D, 6, 6,                                           # collision radii
            "wait:", 0xD0,                                        # until Link is on it
            *([*self.call("hearts", weak[0] * 4), 0xCC, 0x7F, 1, "weak"] if weak else []),
            0x8E, 0x79, 0x01, 0x8E, 0x5A, 0x00,                   # taken; hide this one
            0xDE, treasure, subid, 0xB1, ITEM_FLAG,       # give it, mark the room
            "gone:", 0x00,
            *(["weak:", 0x98, weak[1], 0xD6, "goto wait"] if weak else []),
        ], picture, ONCE)

    def free_item(self, x, item, weak=None):
        i = ITEMS[item]
        return self.free(x, i.treasure, i.subid, i.picture, weak)

    def priced(self, slot, price, picture, name, sell, before=(), flags=SOLID):
        """Something to pay for: look at it, press A, and agree. `sell` is the script
        that takes the money and hands it over; it ends with "goto done"."""
        x = (0x58, 0x78, 0x98)[slot]
        if price > 99:                # centre it below three digits
            x += -4 if slot == 0 else 4
        ask = self.line(b"\x09\x01" + name + b"\x09\0\x01%d Rupees." % price + OK_NO)
        return self.add(WARE, (ITEM_AT[0], x), [
            *before,
            *self.call("price", self.value(price)),
            0xEB,
            "loop:", 0x9E,                                        # wait for A
            0xBD, 0x98, ask, 0xF0,                                # hold Link; ask
            0xC3, 1, "done",                                      # "No thanks"
            *sell,
            "poor:", 0x98, self.line(b"You need more\x01Rupees!"), 0xF0,
            "done:", 0xBE, "goto loop"], picture, flags)

    def pay(self, price):
        return [*self.call("charge", self.value(price)), 0xCC, 0x7F, 1, "poor"]

    # -- the caves
    def cave(self, n, world):
        """The object list for one of the NES's caves."""
        line = game_text(world.cave_text(n))
        wares = [(slot, item, price) for slot, (item, price) in enumerate(world.cave_wares(n))
                 if item is not None]
        if n == SWORD:
            return self.person(n, line, sword=True, once=True),
        if n == LETTER:
            return self.person(n, line, once=True), self.free_item(0x78, LETTER_ITEM)
        if n in GIFTS:
            price = wares[0][2]
            return (self.person(n, line, once=True),
                    self.free(0x78, RUPEES, GIFTS_OF[price], RUPEE_PICTURES[price]))
        if n == ROADS or n in HINTS:
            return self.person(n, line),
        if n == DOOR_REPAIR:
            return self.person(n, line, once=True, then=[
                *self.call("fine", self.value(REPAIR_CHARGE)), 0xB1, ITEM_FLAG]),
        if n == TAKE_ONE:
            return (self.person(n, line, once=True),
                    self.free_item(0x58, RED_POTION), self.free_item(0x98, HEART_CONTAINER))
        if n in MASTERS:
            return (self.person(n, line, once=True),
                    self.free_item(0x78, wares[0][1], (MASTERS[n], self.line(line))))
        self.priced_caves.add(n)
        if n == MEDICINE:
            return self._medicine(line, wares)
        if n in ADVICE:
            return self.person(n, line), *(
                self._advice(slot, price, reply)
                for (slot, _, price), reply in zip(wares, world.cave_replies(n)))
        if n == GAME:
            return self.person(n, line), *(self._game(slot, price) for slot, _, price in wares)
        if n in SHOPS:
            return self.person(n, line), *(self._shop(*w) for w in wares if w[1] != KEY)
        raise ValueError(f"cave {n:02x} has not been built")

    def _shop(self, slot, item, price, before=()):
        if item == HEART:
            return self.priced(slot, price, ONE_HEART, b"Heart", [
                *self.pay(price), *self.call("heal", 4),
                0x98, self.line(b"One heart is\x01full again!"), 0xF0, "goto done"], before)
        i = ITEMS[item]
        sell = [*self.pay(price), 0xDE, i.treasure, i.subid, 0xF6, "goto done"]
        if item != BOMBS:
            # A red potion is two doses, so only the second one fills Link's bag.
            has = items.SECOND_DOSE if item == RED_POTION else i.treasure
            sell = [0xDF, has, "owned", *sell,
                    "owned:", 0x98, self.line(b"You have one\x01already."), 0xF0, "goto done"]
        return self.priced(slot, price, i.picture, i.name.encode(), sell, before)

    def _medicine(self, line, wares):
        """The witch only sells to those who show the letter."""
        letter = [0xDF, ITEMS[LETTER_ITEM].treasure, "open"]
        n = self.line(line)
        out = [self.add(WITCH, PERSON_AT, [
            0xEB, *letter,
            "wait:", 0x9E, 0x98, self.line(b"..."), "goto wait",
            "open:", 0xD1, 0xF7, 0x98, n,
            "talk:", 0x9E, 0x98, n, "goto talk"])]
        return *out, *(self._shop(*w, [*letter, 0x00, "open:"]) for w in wares)

    CLOSE = [0x92, 0xEA, 0xCC, 0x40, 0xF0, "goto done"]       # the wares all vanish

    def _advice(self, slot, price, reply):
        return self.priced(slot, price, RUPEE_PICTURES[price], b"My advice", [
            *self.pay(price), 0xF6, 0x98, self.line(game_text(reply)), 0xF0, *self.CLOSE],
            flags=SOLID | ONCE)

    def _game(self, slot, price):
        return self.priced(slot, price, RUPEE_PICTURES[price], b"Play the game", [
            *self.call("play", self.value(price)),
            0xCC, 0x7F, 2, "poor", 0xF4,
            0xCC, 0x7F, 1, "won",
            0x98, self.line(b"You lose\x01\x0C\x08 Rupees."), 0xF0, *self.CLOSE,
            "won:", 0x98, self.line(b"You win\x01\x0C\x08 Rupees!"), 0xF0, *self.CLOSE],
            flags=SOLID | ONCE)

    def write(self):
        self.gb.write(CODE_BANK, self.records_at, b"".join(self.records))
