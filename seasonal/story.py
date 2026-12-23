"""The story before the title: words that rise from behind the hills, up into the sky.

The place is from the opening of Seasons, without the rider and with more sky, so that it
fills the screen; the letters are the NES game's, white with a shadow. The words are those
that later releases of the game have. The Game Boy has one background and it is taken, so
the words are drawn into the sky, line by line: when a line moves up a dot, the two rows
of tiles it touches are put together again from the empty sky and the letters.
"""
from . import options
from .art import decompress
from .asm import assemble
from .title import _color, _dots, _rows, _tile, _word

BANK, CODE, DATA = 0x5C, 0x4000, 0x4400
NES_BANK = 0x7D                            # nestitle.py: the same in the NES look
W, H = 20, 18
SCENE, COLORS = 0x9B, 0x41F8               # Seasons' number for its picture; its colours, in bank $16
MORE_SKY = 3                               # rows more than Seasons shows
SKY = 14                                   # rows with sky in them, down to the feet of the hills
HILLS = 2                                  # the last of them, that hills stand in
FRAMES = 4                                 # for each dot the words rise
MUSIC = 0x3F                               # that of Seasons' opening

BLACK, WHITE = (0, 0, 0), (31, 31, 31)
CLOUD, BLUE = (28, 23, 28), (17, 15, 31)   # the upper sky; no cloud is as bright as the letters
PALE, DUSK = (26, 22, 29), (20, 18, 29)    # the lower sky
FAR, NEAR = (12, 16, 23), (3, 13, 13)      # hills
# Two of the four colours of a square are the letters' and their shadow's, so the sky has
# to do with fewer than in Seasons. Dots of two of them stand for one that lies between.
SHADOW, INK = 0, 3
SKIES = {0: [BLACK, CLOUD, BLUE, WHITE], 4: [BLACK, PALE, DUSK, WHITE], 5: [NEAR, PALE, FAR, WHITE]}
BECOMES = {0: ["11", "11", "12", "22"], 4: ["11", "11", "22", "22"], 5: ["11", "11", "22", "00"]}

STORY = """
LONG AGO, GANON,
PRINCE OF
DARKNESS, STOLE
THE TRIFORCE OF
POWER.

PRINCESS ZELDA OF
HYRULE BROKE THE
TRIFORCE OF WISDOM
INTO EIGHT PIECES
AND HID THEM FROM
GANON BEFORE SHE
WAS KIDNAPPED BY
GANON'S MINIONS.

LINK, YOU MUST
FIND THE PIECES
AND SAVE ZELDA.
""".strip().split("\n")


def scene(gb):
    """Seasons' picture as rows of (dots, palette)."""
    vram, maps = {}, {}
    at = int.from_bytes(gb.read(1, 0x6926 + 2 * SCENE, 2), "little")
    for _ in range(12):
        src, hi, lo, dhi, dlo, n = gb.read(1, at, 6)
        at += 6
        dest, bank = (dhi << 8 | dlo) & 0xFFF0, dlo & 15
        data = decompress(gb, src, hi << 8 | lo, ((n & 0x7F) + 1) * 16)
        for i in range(0, len(data), 16):
            (maps if dest >= 0x9800 else vram)[bank, dest + i] = data[i:i + 16]
        if not n & 0x80:
            break
    rows = []
    for y in range(8 - MORE_SKY, 8 - MORE_SKY + H):
        row = []
        for x in range(W):
            where = 0x9800 + max(y, 8) * 32 + x                # the first row is plain sky
            n, a = (maps[b, where & ~15][where & 15] for b in (0, 1))
            tile = _dots(vram[a >> 3 & 1, (0x9000 if n < 0x80 else 0x8000) + n * 16])
            tile = [r[::-1] if a & 0x20 else r for r in tile][::-1 if a & 0x40 else 1]
            row.append((tile, a & 7))
        rows.append(row)
    return rows


def compose(gb):
    """Tiles by row, attributes, what the hills leave free of the last two rows of sky."""
    rows, attrs, free = [], [], [b""] * HILLS
    for y, line in enumerate(scene(gb)):
        tiles = b""
        for tile, palette in line:
            open_ = [[palette in SKIES and (palette != 5 or c < 2) for c in row] for row in tile]
            if palette in SKIES:
                tile = [[int(BECOMES[palette][c][(i + j) % 2]) for i, c in enumerate(row)]
                        for j, row in enumerate(tile)]
            tiles += _tile(tile)
            attrs.append(palette | (8 if y >= SKY - HILLS else 0))
            if SKY - HILLS <= y < SKY:
                free[y - SKY] += bytes(sum(v << 7 - i for i, v in enumerate(row)) for row in open_)
        rows.append(tiles)
    return rows, attrs, b"".join(f.ljust(256, b"\0") for f in free)


def letters(rom):
    """For each line of a letter: its dots, and what its shadow leaves free; and the text."""
    font = rom.read(2, rom.word(2, 0x8002), 0x700)
    used = sorted(set("".join(STORY)) - {" "})
    shapes = bytearray(16)                 # 0 is a space
    for c in used:
        n = 10 + ord(c) - ord("A") if c.isalpha() else {",": 0x28, "'": 0x2A, ".": 0x2C}[c]
        above = 0
        for row in font[n * 16:n * 16 + 8]:
            shapes += bytes([row, ~(above >> 1) & ~row & 0xFF])
            above = row
    lines = b"".join(bytes(used.index(c) + 1 if c != " " else 0
                           for c in (" " * ((W - len(line)) // 2) + line).ljust(W)) for line in STORY)
    return bytes(shapes), lines


def install(gb, rom):
    rows, attrs, free = compose(gb)
    raw = gb.read(0x16, COLORS, 64)
    colors = b"".join(b"".join(map(_word, SKIES[p])) if p in SKIES else raw[8 * p:8 * p + 8] for p in range(8))
    write(gb, rom, BANK, rows, range(H), attrs, free, colors, f"""
    ld a,({options.LOOK})
    or a
    ld e,{NES_BANK}
    ld hl,{CODE}
    jp nz,$008A
""")
    hook, _ = assemble(f"ld e,{BANK}\n ld hl,{CODE}\n jp $008A", 0x4E98)
    gb.write(3, 0x4E98, hook, expect=b"\xFA\xE7\xC2\xC7")


def write(gb, rom, bank, rows, order, attrs, free, colors, before="", fade_in=0x315C, fade_out=0x3144,
          begun=""):
    """`rows` of tiles, the sky first; `order`: which of them each row of the screen shows."""
    shapes, lines = letters(rom)
    split = SKY - HILLS                    # rows from here on are in the other bank
    numbers = [((y if y < split else y - split) * W + x) & 0xFF ^ 0x80 for y in order for x in range(W)]
    blocks, at = {}, DATA
    for name, data in dict(shapes=shapes.ljust(512, b"\0"), free=free, colors=colors, lines=lines,
                           map0=_rows(numbers), map1=_rows(attrs),
                           sky=b"".join(rows[:split]), land=b"".join(rows[split:])).items():
        gb.write_new(bank, at, data)
        blocks[name], blocks["n_" + name] = at, len(data)
        at += len(data) + 15 & ~15
    # where each row of sky is in video memory; the lowest bit is the bank
    starts = [0x8800 + 320 * y if y < split else 0x8800 + 320 * (y - split) | 1 for y in range(SKY)]
    bottom = 8 * SKY
    end = FRAMES * (bottom + 16 * len(STORY) - 7)              # the last line is gone
    code, _ = assemble(before + CODE_TEXT.replace("BEGUN", begun) + "drawn_at: dw drawn\nstarts:\n" + "\n".join(f"dw {v}" for v in starts), CODE, dict(
        blocks, shapes_page=blocks["shapes"] >> 8, bottom=bottom, sky_rows=SKY, split=split,
        n_lines_of=len(STORY), music=MUSIC, own_bank=bank, fade_in=fade_in, fade_out=fade_out,
        free_page=blocks["free"] >> 8, end_high=end >> 8, end_low=end & 0xFF, above=0x10000 - bottom - 16))
    if CODE + len(code) > DATA:
        raise ValueError("the story's code is too long")
    gb.write_new(bank, CODE, code)


CODE_TEXT = """
    ld a,($C2E7)            ; how far the intro is
    or a
    jr z,load
    dec a
    jp z,rise
    ld a,($C4AB)            ; fading out: then to the title
    or a
    ret nz
    ld ($C2E7),a
    ld a,2
    ld ($CBB5),a
    ret

load:
    call $02C1              ; screen off
    call $047B
    ld hl,sky
    ld de,$8800
    ld bc,n_sky
    call $0472
    ld hl,map0
    ld de,$9800
    ld bc,n_map0
    call $0472
    ld a,1
    ldh ($4F),a
    ld hl,land
    ld de,$8800
    ld bc,n_land
    call $0472
    ld hl,map1
    ld de,$9800
    ld bc,n_map1
    call $0472
    xor a
    ldh ($4F),a
    ld ($CBB3),a            ; the time
    ld ($CBB4),a
    ld ($C4B5),a            ; no black bars here
    ldh ($A8),a
    ldh ($AA),a
    ld a,2
    ldh ($70),a
    ld hl,colors
    ld de,$DE80
    ld bc,64
    call $0472
    ld a,1
    ldh ($70),a
    ld a,$FF
    ldh ($A4),a
    ld a,1
    call $02EA              ; the whole screen, no window
    ld a,music
    call $0C74
    ld a,3
    call fade_in            ; slowly
next:
    ld hl,$C2E7
    inc (hl)
    ret

rise:
    ld a,($C4AB)            ; not before the picture is there
    or a
    ret nz
    ld hl,$CBB3
    BEGUN
    inc (hl)
    ld a,(hl+)
    jr nz,same
    inc (hl)
same:
    ld h,(hl)
    ld l,a
    ld a,h
    cp end_high
    jr c,going
    ld a,l
    cp end_low
    jr c,going
    call fade_out
    jr next
going:
    ld a,l                  ; two lines each frame; lines eight apart are never both seen
    and 3
    add a,a
    ld b,a
    srl h
    rr l
    srl h
    rr l
    ld a,4
    ldh ($70),a
    ld de,$D000
    push hl
    push bc
    call line
    pop bc
    pop hl
    inc b
    call line
    ld a,1
    ldh ($70),a
    ret

line:                       ; line b of eight; hl = how far it all has risen
    ld a,b
    swap a
    add a,bottom+16
    sub l
    and 127
    ld c,a                  ; c = its place, from 16 dots above the screen
    ld b,0                  ; which line of the text that is
    push bc
    add hl,bc
    ld bc,above
    add hl,bc
    pop bc
    bit 7,h
    ret nz
    add hl,hl               ; divided by 16
    add hl,hl
    add hl,hl
    add hl,hl
    ld a,h
    cp n_lines_of
    ret nc
    ld l,a                  ; its letters: 20 for each line
    ld h,0
    add hl,hl
    add hl,hl
    push de
    ld d,h
    ld e,l
    add hl,hl
    add hl,hl
    add hl,de
    ld de,lines
    add hl,de
    pop de
    ld a,l
    ldh ($8C),a
    ld a,h
    ldh ($8D),a

    ld a,c                  ; the upper row has the first 8-n dots of the letters
    and 7
    ldh ($8E),a             ; where they start in the tiles
    ld b,a
    ld a,8
    sub b
    ldh ($8F),a             ; how many
    xor a
    ldh ($90),a             ; the first of the letter
    ld a,c
    srl a
    srl a
    srl a
    sub 2
    push af
    push bc
    call row
    pop bc
    ldh a,($8F)             ; the lower row has the others
    ldh ($90),a
    ld a,b
    ldh ($8F),a
    xor a
    ldh ($8E),a
    pop af
    inc a
row:                        ; put row a together at de, and have it sent
    cp sky_rows
    ret nc
    ldh ($91),a
    push de
    ld l,a                  ; the empty sky: 320 bytes for each row
    ld h,0
    add hl,hl
    add hl,hl
    ld b,h
    ld c,l
    add hl,hl
    add hl,hl
    add hl,bc
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    ld bc,sky
    add hl,bc
    ld c,80
copy:
    ld a,(hl+)
    ld (de),a
    inc de
    ld a,(hl+)
    ld (de),a
    inc de
    ld a,(hl+)
    ld (de),a
    inc de
    ld a,(hl+)
    ld (de),a
    inc de
    dec c
    jr nz,copy
    pop hl
    push de
    push hl
    ldh a,($8F)
    or a
    call nz,letters
    ldh a,($91)
    add a,a
    ld c,a
    ld b,0
    ld hl,starts
    add hl,bc
    ld a,(hl+)
    ld d,(hl)
    ld e,a
    pop hl
    ld bc,$1304
    call $0566              ; to video memory with the next picture
    pop de
    ret

letters:                    ; hl = the row
    ldh a,($8E)
    add a,a
    ld c,a
    ld b,0
    add hl,bc
    ld d,h
    ld e,l
    ldh a,($8F)             ; where to start in `dots`: 14 bytes for each line of a letter
    ld b,a
    add a,a
    add a,a
    add a,a
    sub b
    add a,a
    ld b,a
    ld a,(drawn_at)
    sub b
    ldh ($93),a
    ld a,(drawn_at+1)
    sbc a,0
    ldh ($8B),a
    ldh a,($8C)
    ld l,a
    ldh a,($8D)
    ld h,a
    ld b,20
letter:
    ld a,(hl+)
    or a
    jp z,space
    push hl
    push bc
    push de
    ld h,d
    ld l,e
    ld c,a
    ld a,b
    ldh ($92),a
    ld a,c
    swap a
    ld c,a
    and 15
    add a,shapes_page
    ld b,a
    ld a,c
    and $F0
    ld c,a
    ldh a,($90)
    add a,a
    add a,c
    ld c,a
    ldh a,($91)
    cp split
    jp nc,hidden
    ldh a,($93)
    ld e,a
    ldh a,($8B)
    ld d,a
    push de
    ret
dots:
DOTS
drawn:
    pop de
    pop bc
    pop hl
space:
    ld a,e
    add a,16
    ld e,a
    jr nc,near
    inc d
near:
    dec b
    jp nz,letter
    ret

hidden:                     ; hills stand before them
    sub split
    add a,free_page
    ld d,a
    ldh a,($92)
    ld e,a
    ld a,20
    sub e
    add a,a
    add a,a
    add a,a
    ld e,a
    ldh a,($8E)
    add a,e
    ld e,a
    ldh a,($8F)
    ldh ($92),a
masked:
    push de
    ld a,(de)
    ld e,a
    ld a,(bc)
    inc c
    and e
    ld d,a
    ld a,e
    cpl
    ld e,a
    ld a,(bc)
    inc c
    or e
    ld e,a
    ld a,(hl)
    and e
    or d
    ld (hl+),a
    ld a,(hl)
    and e
    or d
    ld (hl+),a
    pop de
    inc e
    ldh a,($92)
    dec a
    ldh ($92),a
    jr nz,masked
    jp drawn
""".replace("DOTS", 8 * """
    ld a,(bc)
    inc c
    ld d,a
    ld a,(bc)
    inc c
    ld e,a
    ld a,(hl)
    and e
    or d
    ld (hl+),a
    ld a,(hl)
    and e
    or d
    ld (hl+),a""")
