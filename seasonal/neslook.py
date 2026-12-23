"""The NES look: with options.LOOK at 1, everything behind the sprites is drawn with the
NES's own tiles and colours.

Only what is loaded differs. Rooms keep their squares and what those do; for each room
there is a list of which NES picture stands for which square, laid over the game's table of
squares when the room is loaded. A square that needs more than one picture in a room, such
as a piece of wall, is in a second list that goes by the place as well.

This module has the hooks and the tables they read. What is drawn comes from nesrooms.py
(the overworld, caves and levels), nesmenus.py and nestitle.py.
"""
from collections import Counter

from . import options
from .asm import assemble
from .nescolors import words

FRONT = 0x72                              # headers for graphics and palettes
ROOMS = {(4, 0): 0x73, (4, 1): 0x74, (5, 0): 0x75, (5, 1): 0x76}      # group, upper half
STORE, STORE_END = 0x77, 0x7D             # tiles and screens; after them story, title, letters
OWN = 0xC0                                # headers from here on are not in the game's tables
AT4 = 0x7E02                              # a free place in bank 4
FOUND = 0xCEC0                            # eight bytes the game uses while it draws a square

HEADERS = f"""
    ld e,a                  ; stands for the start of the game's three loaders of headers
    ld l,a
    ld a,({options.LOOK})
    or a
    jr nz,ours
    ldh a,($70)
    ret
ours:
    pop hl
    ld b,l                  ; tells which of them it was
    ld c,e
    ld hl,$4000
    ld e,{FRONT}
    call $008A
    ld a,b
    cp $EB
    ret nz
    pop de                  ; which the one for palettes had put away
    ret
"""
LOADERS = {"gfx": 0x0602, "screens": 0x05B6, "palettes": 0x04E8}

FRONT_CODE = """
    push bc                 ; b: which loader, c: number of the header
    ld a,b
    cp $EB
    jr z,palettes
    ld hl,gfx
    cp $05
    jr z,tiles
    ld hl,screens
tiles:
    call find
    push hl
    bit 7,d
    jr nz,tiles_ours        ; what the game had is not wanted
    ld e,c
    ld a,b
    cp $05
    jr nz,tiles_plain
    ldh a,($70)
    call $0605
    jr tiles_ours
tiles_plain:
    ldh a,($70)
    call $05B9
tiles_ours:
    pop hl
    ld a,h
    or a
    call nz,copy
    pop bc
    ret

find:                       ; hl: table; hl = the header's list or 0, d = its flags
    ld a,(hl+)
    or a
    jr z,find_none
    cp c
    jr z,find_it
    inc hl
    inc hl
    inc hl
    jr find
find_it:
    ld d,(hl)
    inc hl
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    ret
find_none:
    ld h,a
    ld l,a
    ld d,a
    ret

copy:                       ; bank, amount, target, source
    ldh a,($70)
    push af
copy_next:
    ld a,(hl+)
    or a
    jr z,copy_done
    ld c,a
    ld b,(hl)
    inc hl
    ld e,(hl)
    inc hl
    ld d,(hl)
    inc hl
    ld a,(hl+)
    push hl
    ld h,(hl)
    ld l,a
    ld a,d
    cp $C0
    jr nc,copy_rows
    call $0566              ; queueDmaTransfer
    jr copy_then
copy_rows:                  ; to work memory, in rows of 32 bytes
    ld a,e
    and $0F
    ldh ($70),a
    xor e
    ld e,a
copy_row:
    push bc
    ld b,c
    call $1A49              ; copy20BytesFromBank
    pop bc
    dec b
    jr nz,copy_row
copy_then:
    pop hl
    inc hl
    jr copy_next
copy_done:
    pop af
    ldh ($70),a
    ret

palettes:
    ld hl,colours
    call find
    push hl
    bit 7,d
    call z,palettes_plain
    pop hl
    ld a,h
    or a
    jr z,palettes_none
    ldh a,($70)
    push af
    ld a,2
    ldh ($70),a
palettes_next:              ; target, bytes, which are changed, colours
    ld a,(hl+)
    or a
    jr z,palettes_done
    ld e,a
    ld d,$DE
    ld b,(hl)
    inc hl
    ld c,$A4                ; hDirtyBgPalettes, or the one for sprites
    cp $C0
    jr c,palettes_mark
    inc c
palettes_mark:
    db $F2                  ; ld a,(c)
    or (hl)
    inc hl
    db $E2                  ; ld (c),a
palettes_byte:
    ld a,(hl+)
    ld (de),a
    inc e
    dec b
    jr nz,palettes_byte
    jr palettes_next
palettes_done:
    pop af
    ldh ($70),a
palettes_none:
    pop bc
    ret
palettes_plain:
    push de                 ; the game takes it back at the end
    ld l,c
    ldh a,($70)
    jp $04EB
"""

BANK4_CODE = f"""
tileset:                    ; the room's tileset has just been looked up
    call which
    ld hl,$4000
    call z,$008A
    ld a,($CC49)
    ret
draw:                       ; the squares of a room are about to be drawn
    call which
    ld hl,$4003
    call z,$008A
    ld a,3
    ldh ($70),a
    call $6AE8
    call which
    ld hl,$4006
    jp z,$008A
    ret
square:                     ; a: a square that appears at hFF8C; hl = its eight bytes
    ld b,a
    push de
    push bc
    call which
    ld hl,$4009
    call z,$008A
    ld a,b                  ; 0 if it was found
    pop bc
    pop de
    inc a
    dec a
    ld hl,{FOUND}
    ret z
    ld a,b
    jp $3A4A
digits:                     ; for the prices in the caves; a: the header Seasons has for them
    ld e,a
    ld a,({options.LOOK})
    or a
    ld a,e
    jp z,$1646              ; loadTreeGfx
    ld a,DIGITS
    jp $0602
which:                      ; z if there is a list for this room, e = the bank it is in
    ld a,({options.LOOK})
    dec a
    ret nz
    ld a,($CC49)
    ld e,a
    and $FE
    cp 4
    ret nz
    ld a,($CC4C)
    rlca
    and 1
    rr e
    jr nc,which_even
    add a,2
which_even:
    add a,{ROOMS[4, 0]}
    ld e,a
    xor a
    ret
"""

ROOM_CODE = f"""
    jp tileset
    jp before
    jp after
    jp square

record:                     ; hl = this room's record; z if it has none
    ld a,($CC4C)
    and $7F
    ld l,a
    ld h,0
    add hl,hl
    ld de,rooms
    add hl,de
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    or h
    ret

tileset:
    call record
    ret z
    ld a,(hl+)
    ld ($CD21),a            ; wTilesetGfx
    ld a,(hl)
    ld ($CD22),a            ; wTilesetPalette
    xor a
    ld ($CD20),a            ; wTilesetUniqueGfx
    dec a
    ld ($CD25),a            ; wTilesetAnimation
    ret

before:                     ; pictures by the number of the square
    call record
    ret z
    inc hl
    inc hl
    ld a,3
    ldh ($70),a
    ld a,(hl+)
    push hl
    ld h,a
    ld l,0
    ld de,$D000             ; w3TileMappingData
    ld bc,$0800
    call $0472              ; copyMemoryBc
    pop hl
    inc hl
    inc hl
    ld b,(hl)
    inc hl
    inc b
    jr before_check
before_next:
    ld a,(hl+)
    push hl
    push bc
    ld c,(hl)
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld de,$D000
    add hl,de
    ld d,h
    ld e,l
    call picture
    ld b,8
before_byte:
    ld a,(hl+)
    ld (de),a
    inc e
    dec b
    jr nz,before_byte
    pop bc
    pop hl
    inc hl
before_check:
    dec b
    jr nz,before_next
    ret

picture:                    ; hl = drawing c
    ld l,c
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld bc,drawings
    add hl,bc
    ret

places:                     ; hl = the list of places; z if there is none
    call record
    ret z
    inc hl
    inc hl
    inc hl
follow:
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    or h
    ret

after:                      ; pictures by place
    call places
    ret z
after_list:
    ld b,(hl)
    inc hl
    inc b
    jr after_check
after_next:
    ld e,(hl)
    inc hl
    ld d,$CF                ; wRoomLayout
    ld a,(de)
    cp (hl)
    inc hl
    jr nz,after_skip
    push hl
    push bc
    ld c,(hl)
    ld a,e
    and $F0
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    ld a,e
    and $0F
    add a,a
    add a,l
    ld e,a
    ld a,h
    add a,$D8               ; w3VramTiles
    ld d,a
    call picture
    push de
    call four
    pop de
    set 2,d
    call four
    pop bc
    pop hl
after_skip:
    inc hl
after_check:
    dec b
    jr nz,after_next
    call follow
    jr nz,after_list
    ret
four:
    call two
    ld a,e
    add a,$1E
    ld e,a
two:
    ld a,(hl+)
    ld (de),a
    inc e
    ld a,(hl+)
    ld (de),a
    inc e
    ret

square:                     ; b: a square, hFF8C: its place; b = 0 if it is in the list
    call places
    jr z,square_none
square_list:
    ld c,(hl)
    inc hl
    inc c
    jr square_check
square_next:
    ldh a,($8C)
    cp (hl)
    inc hl
    ld a,(hl+)
    jr nz,square_skip
    cp b
    jr z,square_found
square_skip:
    inc hl
square_check:
    dec c
    jr nz,square_next
    call follow
    jr nz,square_list
square_none:
    ld b,1
    ret
square_found:
    ld c,(hl)
    call picture
    ld de,{FOUND}
    ld b,8
square_byte:
    ld a,(hl+)
    ld (de),a
    inc e
    dec b
    jr nz,square_byte
    ret
"""


class Look:
    """Collects everything that is drawn, then writes it with the code that loads it."""

    def __init__(self, gb):
        self.gb = gb
        self.bank, self.at = STORE, 0x4000
        self.stored = {}
        self.lists = {"gfx": {}, "screens": {}, "colours": {}}
        self.banks = {bank: Rooms() for bank in ROOMS.values()}
        self.next = {"gfx": OWN, "colours": OWN}

    # --- data and headers ---------------------------------------------------------------

    def store(self, data):
        """Keep data that has to start at a multiple of 16; returns its bank and address."""
        if data in self.stored:
            return self.stored[data]
        if self.at + len(data) > 0x8000:
            self.bank, self.at = self.bank + 1, 0x4000
        if self.bank == STORE_END:
            raise ValueError("no room for the NES look")
        self.gb.write_new(self.bank, self.at, data)
        self.stored[data] = self.bank, self.at
        self.at += len(data) + 15 & ~15
        return self.stored[data]

    def tiles(self, sheet, header=None, keep=False, table="gfx"):
        """Load a sheet's tiles with a header: one of the game's, or a new one. `keep`:
        after what the game has there, not in place of it."""
        return self.header(table, [(at, sheet.bank, data) for at, data in sheet.runs()], header, keep)

    def header(self, table, parts, header=None, keep=False):
        """`parts`: (address, bank of video or work memory, data)"""
        if header is None:
            header = self.next[table]
            self.next[table] += 1
        entries = b""
        for at, bank, data in parts:
            unit = 32 if at >= 0xC000 else 16
            if len(data) % unit or len(data) > 128 * unit:
                raise ValueError(f"bad size for header {header:02x}")
            where, source = self.store(bytes(data))
            amount = len(data) // unit - (at < 0xC000)
            entries += bytes([where, amount]) + (at | bank).to_bytes(2, "little") + source.to_bytes(2, "little")
        old = self.lists[table].get(header, (keep, b""))
        self.lists[table][header] = old[0] and keep, old[1] + entries
        return header

    def palettes(self, palettes, header=None, sprites=False, keep=False):
        """`palettes`: number -> four NES colours, or eight bytes as they are."""
        if header is None:
            header = self.next["colours"]
            self.next["colours"] += 1
        entries = b""
        for n, colours in sorted(palettes.items()):
            entries += bytes([(0xC0 if sprites else 0x80) + 8 * n, 8, 1 << n])
            entries += colours if isinstance(colours, bytes) and len(colours) == 8 else words(colours)
        old = self.lists["colours"].get(header, (keep, b""))
        self.lists["colours"][header] = old[0] and keep, old[1] + entries
        return header

    def price_digits(self, header):
        self.digits = header

    def room(self, group, room, *what, **more):
        self.banks[ROOMS[group, room >> 7]].add(room & 0x7F, *what, **more)

    # --- writing ------------------------------------------------------------------------

    def write(self):
        gb = self.gb
        at, end = self.room_in_bank_0       # nesmenus.py has made it
        code, _ = assemble(HEADERS, at)
        if at + len(code) > end:
            raise ValueError("no room in bank 0")
        gb.write(0, at, code)
        call = b"\xCD" + at.to_bytes(2, "little")
        for name, at in LOADERS.items():
            gb.write(0, at, call, expect=b"\x6F\xF0\x70" if name == "palettes" else b"\x5F\xF0\x70")
        self._front()
        code, at = assemble(BANK4_CODE.replace("DIGITS", str(self.digits)), AT4)
        gb.write_free(4, AT4, code)

        def patch(where, name, expect, op=0xCD):
            gb.write(4, where, bytes([op]) + at[name].to_bytes(2, "little"), expect=expect)
        patch(0x6CCF, "tileset", b"\xFA\x49\xCC\xB7\xC0")
        patch(0x6AE4, "draw", b"\x3E\x03\xE0\x70", 0xC3)
        for spot in (0x6B62, 0x6BB1, 0x6BC1):
            patch(spot, "square", b"\xCD\x4A\x3A")
        patch(0x6AE1, "digits", b"\xC3\x46\x16", 0xC3)
        for bank, rooms in self.banks.items():
            rooms.write(gb, bank)

    def _front(self):
        names = dict.fromkeys(self.lists, 0)
        size = len(assemble(FRONT_CODE, 0x4000, names)[0])
        tables, lists, at = {}, b"", 0x4000 + size + sum(4 * len(t) + 1 for t in self.lists.values())
        for name, headers in self.lists.items():
            table = b""
            for n, (keep, entries) in sorted(headers.items()):
                table += bytes([n, 0 if keep else 0x80]) + (at + len(lists)).to_bytes(2, "little")
                lists += entries + b"\0"
            tables[name] = table + b"\0"
        place = 0x4000 + size
        for name, table in tables.items():
            names[name] = place
            place += len(table)
        code, _ = assemble(FRONT_CODE, 0x4000, names)
        self.gb.write_new(FRONT, 0x4000, code + b"".join(tables.values()) + lists)


class Rooms:
    """The records of the rooms in one bank.

    A record: graphics, palettes, table of squares; list of places; squares that differ
    from the table. A list of places: how many; place, square, drawing for each; the next
    list or 0."""

    def __init__(self):
        self.rooms, self.sheets = {}, []

    def add(self, room, kind, sheet, gfx, palette, squares, coming=(), places=()):
        """`squares`: place -> (square, drawing). `coming`: square -> drawing for those that
        can appear anywhere. `places`: (place, square, drawing) for those that appear in one
        spot. `kind`: rooms of one kind share a table of squares."""
        self.rooms[room] = kind, sheet, gfx, palette, dict(squares), dict(coming), list(places)

    def write(self, gb, bank):
        drawings, base = self._number()
        kinds = list(dict.fromkeys(r[0] for r in self.rooms.values()))
        names = dict(rooms=0, drawings=0)
        size = len(assemble(ROOM_CODE, 0x4000, names)[0])
        tables = 0x8000 - 0x800 * len(kinds)
        names["rooms"] = 0x4000 + size
        names["drawings"] = names["rooms"] + 0x100
        at = names["drawings"] + 8 * len(drawings)
        code, _ = assemble(ROOM_CODE, 0x4000, names)
        pointers, data, lists = bytearray(0x100), bytearray(), {}

        def keep(piece):
            if piece not in lists:
                lists[piece] = at + len(data)
                data.extend(piece)
            return lists[piece].to_bytes(2, "little")
        shared = self._shared()
        for room, (kind, sheet, gfx, palette, *_) in sorted(self.rooms.items()):
            usual, places = self.plans[room]
            differ = {i: d for i, d in usual.items() if base[kind].get(i) != d}
            common = shared.get(kind, set())
            follow = b"\0\0"
            if common and common <= places:
                follow = keep(_list(common, b"\0\0"))
                places = places - common
            where = keep(_list(places, follow)) if places else follow
            record = bytes([gfx, palette, (tables >> 8) + 8 * kinds.index(kind)]) + where
            record += bytes([len(differ)]) + b"".join(bytes(p) for p in sorted(differ.items()))
            pointers[2 * room:2 * room + 2] = keep(record)
        if at + len(data) > tables:
            raise ValueError(f"the rooms of bank {bank:02x} need {at + len(data) - tables} bytes more")
        gb.write_new(bank, 0x4000, code + bytes(pointers) + b"".join(drawings) + bytes(data))
        for i, kind in enumerate(kinds):
            usual = Counter(base[kind].values()).most_common(1)[0][0]
            gb.write_new(bank, tables + 0x800 * i, b"".join(
                drawings[base[kind].get(s, base[kind].get(None, usual))] for s in range(256)))

    def _number(self):
        """Give the drawings of all the sheets one numbering, and choose for each room and
        for each kind of room which drawing is the usual one for a square."""
        order = {}

        def number(sheet, drawing):
            return order.setdefault(sheet.drawings[drawing], len(order))
        votes, rooms = {}, {}
        for room, (kind, sheet, _, _, squares, coming, places) in self.rooms.items():
            seen = {}
            for square, drawing in squares.values():
                seen.setdefault(square, Counter())[number(sheet, drawing)] += 1
            coming = {s: number(sheet, d) for s, d in coming.items()}
            exact = {(p, s, number(sheet, d)) for p, (s, d) in squares.items()}
            exact |= {(p, s, number(sheet, d)) for p, s, d in places}
            rooms[room] = seen, coming, exact
            for s, count in seen.items():
                votes.setdefault(kind, {}).setdefault(s, Counter()).update(count)
            for s, d in coming.items():
                votes.setdefault(kind, {}).setdefault(s, Counter())[d] += 1
        if len(order) > 256:
            raise ValueError(f"{len(order)} drawings in one bank")
        base = {k: {s: c.most_common(1)[0][0] for s, c in v.items()} for k, v in votes.items()}
        self.plans = {}
        for room, (seen, coming, exact) in rooms.items():
            usual = {s: base[self.rooms[room][0]][s] for s in seen}
            usual = {s: d if seen[s][d] else seen[s].most_common(1)[0][0] for s, d in usual.items()}
            usual.update(coming)
            for _, s, d in sorted(exact):
                usual.setdefault(s, d)
            self.plans[room] = usual, {e for e in exact if usual[e[1]] != e[2]}
        return list(order), base

    def _shared(self):
        """Places that all but a few rooms of a kind have in common, such as the walls."""
        out = {}
        for kind in {r[0] for r in self.rooms.values()}:
            plans = [self.plans[r][1] for r, what in self.rooms.items() if what[0] == kind]
            count = Counter(p for plan in plans for p in plan)
            common = {p for p, n in count.items() if n > len(plans) * .9}
            out[kind] = common if len(plans) > 4 and len(common) > 4 else set()
        return out


def _list(places, follow):
    return bytes([len(places)]) + b"".join(bytes(p) for p in sorted(places)) + follow


def install(gb, world, ts, levels):
    from . import nesmenus, nesrooms, nestitle
    look = Look(gb)
    nesrooms.install(look, world, ts, levels)
    nesmenus.install(look, world)
    nestitle.install(look, world.rom)
    look.write()
    return look
