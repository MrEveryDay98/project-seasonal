"""The pause menu: two pages instead of Seasons' three.

The first page has what goes on the buttons. The second has all the rest: what Link
carries for good, the pieces of the Triforce and the way to save. Seasons spread these
over two pages, with rings, the season and pieces of heart that this game does not have.
"""
from .asm import assemble

BANK, CODE = 0x5D, 0x6000                  # shared with the settings
TOP = 3                                    # first row of the second page that we lay out
BLOCK, EDGE, PAPER = (0xE7, 1), (0xE6, 1), (0, 7)
SAVE = 0x60                                # first tile of the word
COLUMNS = 3, 6, 9, 12, 15                  # of the ten things to carry
PIECES = [(x, y) for y in (9, 12) for x in (2, 4, 6, 8)]
TRIFORCE, SAVING = 10, 11                  # places of the cursor after those ten
CURSOR = 0xCBD1
ADD_TO_HL = 0xD7                           # rst $10: hl += a


def slot(number):
    """The table's code for where a thing is drawn."""
    return number // 5 * 0x30 + COLUMNS[number % 5] - 2


def page():
    """Tiles and colours of rows 3 to 14."""
    rows = {y: [PAPER] * 20 for y in range(TOP, 15)}
    for y, row in rows.items():
        row[0] = row[19] = BLOCK
        if y in (8, 14):
            row[1:19] = [EDGE] * 18
        elif y > 8:
            row[12] = BLOCK
            if y < 12:
                row[13:19] = [BLOCK] * 6
            else:
                row[14:18] = [(SAVE + 2 * i + y - 12, 7) for i in range(4)]
    rows[14][12] = BLOCK
    rows[8][12:19] = [BLOCK] * 7
    return [b"".join(bytes(c[i] for c in rows[y]).ljust(32, b"\0") for y in sorted(rows)) for i in (0, 1)]


def steps():
    """For each place of the cursor, the next one to the right, left, up and down."""
    out = []
    for n in range(10):
        below = TRIFORCE if n % 5 < 3 else SAVING
        out.append([(n + 1) % 10, (n - 1) % 10, below if n < 5 else n - 5, n + 5 if n < 5 else below])
    return out + [[SAVING, SAVING, 6, 1], [TRIFORCE, TRIFORCE, 9, 4]]


def install(gb, things, look, texts, save_text=0x51):
    """`things`: (treasure, place 0-9). `look`: tile, palette, tile, palette of a piece.
    `texts`: what is said of 0 to 8 pieces."""
    tiles, colours = page()
    # where the brackets go: y and x of the left one, dots to the right one
    brackets = [(0x28 + 24 * r, 8 * x - 8, 24) for r in (0, 1) for x in COLUMNS]
    brackets += [(8 * 10 + 20, 8, 72), (8 * 12 + 16, 8 * 13, 40)]
    code, labels = assemble(f"""
paper:                      ; the empty page
    ld hl,tiles
    ld de,{0xD000 + 32 * TOP}
    ld bc,{len(tiles)}
    call $0472
    ld de,{0xD400 + 32 * TOP}
    ld bc,{len(colours)}
    jp $0472
cursor:
    ld a,({CURSOR})
    ld c,a
    add a,a
    add a,c
    ld c,a
    ld b,0
    ld hl,brackets
    add hl,bc
    ld a,(hl+)
    ld b,a
    ld a,(hl+)
    ld c,a
    ld e,(hl)
    push bc
    push de
    ld hl,left
    call $0D3D
    pop de
    pop bc
    ld a,c
    add a,e
    ld c,a
    ld hl,right
    jp $0D3D
left: db 1,0,8,$0C,$22
right: db 1,0,8,$0C,2
brackets: db {",".join(str(v) for b in brackets for v in b)}
tiles: db {",".join(map(str, tiles))}
colours: db {",".join(map(str, colours))}
""", CODE)
    gb.write(BANK, CODE, code)

    def far(name):
        return f"ld hl,{labels[name]}\n ld e,{BANK}"
    # all of this in bank 2, over what the pages did
    move, _ = assemble(f"""
    ld a,({CURSOR})
    add a,a
    add a,a
    ld hl,steps
    db {ADD_TO_HL}
    call $582F              ; carry and the entry, if there is a direction
    ret nc
    ld ({CURSOR}),a
    ld a,$84
    jp $0C74
steps: db {",".join(str(v) for s in steps() for v in s)}""", 0x5856)
    _over(gb, 0x5856, 0x58F0, move)
    chosen, _ = assemble(f"""
    ld a,({CURSOR})
    cp {SAVING}
    ret nz
    ld a,3                  ; the menu to save and quit
    ld ($CBCB),a
    ld a,$56
    call $0C74
    pop hl
    ld hl,$CBB3
    ld b,$10
    jp $044B""", 0x56A1)
    _over(gb, 0x56A1, 0x5704, chosen)
    cursor, at = assemble(f"""
    {far('cursor')}
    jp $008A
keys:                       ; the count of small keys on a level's map: a = how many
    ld hl,$D226
    ld bc,$9A90             ; the "x", and the first digit
    cp 10
    jr c,one
    ld b,c                  ; two digits take the place of the "x"
tens:
    inc b
    sub 10
    cp 10
    jr nc,tens
one:
    add a,c
    ld (hl-),a
    ld (hl),b
    ret""", 0x5940)
    gb.write(2, 0x5FD9, (b"\xC3" + at["keys"].to_bytes(2, "little")).ljust(10, b"\0"),
             expect=bytes.fromhex("2126D2C690323E9A77C9"))
    _over(gb, 0x5940, 0x59EF, cursor)
    empty, _ = assemble("call $5BC6\n jp $5B2B", 0x55A3)
    gb.write(2, 0x55A3, empty.ljust(8, b"\0"), expect=b"\x3E\x0A\xCD\x02\x06\xC3\x2B\x5B")
    paper, at = assemble(f"""
    {far('paper')}
    jp $008A
rest:                       ; the pieces, and what is said of them
    ld bc,$0800
each:
    push bc
    ld a,b
    dec a
    ld hl,$C6BB
    call $0205              ; does Link have it?
    pop bc
    jr z,next
    inc c
    push bc
    ld a,b
    dec a
    add a,a
    ld hl,places
    db {ADD_TO_HL}
    ld a,(hl+)
    ld d,(hl)
    ld e,a
    ld hl,look
    call $5CCF
    pop bc
next:
    dec b
    jr nz,each
    ld a,c
    ld hl,texts
    db {ADD_TO_HL}
    ld a,(hl)
    ld hl,$D3E0+{TRIFORCE}
    ld (hl+),a
    ld (hl),{save_text}
    ret
places: dw {",".join(str(0xD000 + 32 * y + x) for x, y in PIECES)}
look: db {",".join(map(str, look))},$FF
texts: db {",".join(map(str, texts))}""", 0x5BC6)
    _over(gb, 0x5BC6, 0x5CA8, paper)
    _over(gb, 0x5B58, 0x5BA7, b"\xC3" + at["rest"].to_bytes(2, "little"))
    listing = b"".join(bytes([t, slot(n), n]) for t, n in things) + b"\0"
    _over(gb, 0x5D70, 0x5DC2, listing)
    gb.write(2, 0x57E2, b"\xFE\x02", expect=b"\xFE\x03")              # pages


def _over(gb, start, end, data):
    if start + len(data) > end:
        raise ValueError(f"no room in bank 2 at {start:04x}")
    gb.write(2, start, data.ljust(end - start, b"\0"))
