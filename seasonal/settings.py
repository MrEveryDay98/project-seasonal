"""The SETTINGS screen, on wooden signs like the other file menus of Seasons.

It takes the place of GAME LINK, for which this game has no use, and SECRETS goes too: an
empty file offers NEW GAME and SETTINGS. The list of files has a sign for SETTINGS as well,
since the other way is gone once all three files are in use.

The letters are cut out of the signs Seasons has. Only the D is missing there; it is an O
with a straight left side.
"""
from . import options
from .art import decompress
from .asm import assemble

BANK, CODE, TILES = options.BANK, 0x4200, 0x5000
MAP, ATTR = 0xD000, 0xD400                 # wram bank 4: what the screen will show
WOOD, WHITE = 3, 6                         # palettes of the file menus; our tiles are in vram bank 0
SHEETS = {                                 # graphics header, entry in it, tiles; the words in it
    "menu": (0xA7, 0, 0x68), "copy": (0xA1, 4, 10), "quit": (0xAF, 0, 10)}
SIGNS = ("LOOK", "SWORD", "MUSIC", "SOUND", "WALK")
VALUES = {"look": ("Seasons", "Classic"), "sword": ("Swing", "Stab"),
          "music": ("Seasons", "Classic", "Ages", "Awakening"), "sound": ("Seasons", "Classic"),
          "walk": ("8-way", "4-way")}
ROWS = 6, 8, 10, 12, 14                    # of the signs; each is two tiles high
SIGN_X, VALUE_X, LONGEST = 2, 9, 9
OTHER_SIGNS = 0x1400                       # how far on in our bank the NES look has its tiles
OLD, OLD_END = 0x4AE9, 0x4C97              # bank 2: the game link's code


def _dots(data, start, width):
    """16 rows of dots from tiles that stand in pairs, upper one first."""
    return [[(data[t * 16 + y % 8 * 2] >> 7 - x & 1) | (data[t * 16 + y % 8 * 2 + 1] >> 7 - x & 1) << 1
             for t in range(start + y // 8, start + 2 * width, 2) for x in range(8)] for y in range(16)]


def _tiles(rows):
    """The same back again."""
    out = bytearray()
    for x in range(0, len(rows[0]), 8):
        for row in rows:
            part = row[x:x + 8]
            out += bytes(sum((c >> p & 1) << 7 - i for i, c in enumerate(part)) for p in (0, 1))
    return bytes(out)


class Wood:
    """Letters and planks from Seasons' own signs."""

    def __init__(self, gb):
        sheet = {}
        for name, (header, entry, tiles) in SHEETS.items():
            at = int.from_bytes(gb.read(1, 0x6926 + 2 * header, 2), "little") + 6 * entry
            src, hi, lo = gb.read(1, at, 3)
            sheet[name] = decompress(gb, src, hi << 8 | lo, tiles * 16)
        menu = sheet["menu"]
        self.banner = _dots(menu, 0, 16)
        planks = [_dots(menu, start, 12) for start in (0x20, 0x38, 0x50)]
        self.plank = planks[1]
        self.letters = {}
        for word, rows in (("NEWGAME", planks[0]), ("SECRETS", planks[1]), ("GAMELINK", planks[2]),
                           ("COPY", _dots(sheet["copy"], 0, 5)), ("QUIT", _dots(sheet["quit"], 0, 5))):
            self._cut(word, rows)
        o = self.letters["O"]
        self.letters["D"] = [[1, 1] + row[2:] if y in (0, 1, len(o) - 2, len(o) - 1) else row
                             for y, row in enumerate(o)]

    def _cut(self, word, rows):
        """Letters are what is black between two columns without black."""
        rows = rows[4:15]                  # below the black edge of a plank
        inside = range(2, len(rows[0]) - 2)
        ink = [any(r[x] == 3 for r in rows) for x in inside]
        spans, start = [], None
        for i, dark in enumerate(ink + [False]):
            if dark and start is None:
                start = i
            elif not dark and start is not None:
                spans.append((start + 2, i + 2))
                start = None
        if len(spans) != len(word):
            raise ValueError(f"{word}: found {len(spans)} letters")
        for letter, (a, b) in zip(word, spans):
            self.letters.setdefault(letter, [[int(r[x] == 3) for x in range(a, b)] for r in rows])

    def write(self, rows, text, x, y):
        for letter in text:
            shape = self.letters[letter]
            for dy, line in enumerate(shape):
                for dx, dot in enumerate(line):
                    if dot:
                        rows[y + dy][x + dx] = 3
            x += len(shape[0]) + 1
        return x - 1

    def width(self, text):
        return sum(len(self.letters[c][0]) + 1 for c in text) - 1

    def sign(self, text, tiles, x=None):
        """A plank of any length: both ends of a real one, grain without letters between."""
        size, ends = tiles * 8, 18
        rows = []
        for source in self.plank:
            left, right = source[:ends], source[-ends:]
            middle = [left[2 + i % (ends - 2)] for i in range(max(size - 2 * ends, 0))]
            row = left + middle + right[max(2 * ends - size, 0):]
            rows.append(row)
        self.write(rows, text, (size - self.width(text)) // 2 if x is None else x, 4)
        return rows

    def headline(self, text):
        """The banner over the menus, with other words."""
        rows = [list(r) for r in self.banner]
        clear = 26                         # columns at either end that no letter touches
        for y, row in enumerate(rows):
            size = len(row)
            for x in range(clear, size - clear):
                row[x] = self.banner[y][x % clear if x % (2 * clear) < clear else size - clear + x % clear]
        x = (len(rows[0]) - self.width(text) - 2) // 2
        self.write(rows, text, x, 2)
        return rows


def _white(gb, letter):
    """A letter of the names in the files, white on black."""
    font = gb.read(0x1C, 0x4800 + (ord(letter) - 14) * 16, 16)
    return [[3 * (line >> 7 - x & 1) for x in range(8)] for line in font]


def signs(draw):
    """The tiles of all signs, which begin with the same two: `draw` makes those of one word."""
    all_ = [draw(word) for word in SIGNS]
    if len({tiles[:32] for tiles in all_}) > 1:
        raise ValueError("the signs do not begin alike")
    return all_[0][:32] + b"".join(tiles[32:] for tiles in all_)


def _graphics(gb):
    """Tiles for the three screens, and which tile a letter of a value begins with."""
    wood = Wood(gb)
    letters = sorted({c for words in VALUES.values() for w in words for c in w})
    screen = _tiles(wood.headline("SETTINGS"))
    screen += signs(lambda word: _tiles(wood.sign(word, 6, 11)))
    first = 0x80 + len(screen) // 16
    screen += b"".join(_tiles(_white(gb, c)) for c in letters)
    if len(screen) > 128 * 16:
        raise ValueError("too many tiles for the settings screen")
    glyphs = {c: first + 2 * i for i, c in enumerate(letters)}
    return {"tiles_list": _tiles(wood.sign("SETTINGS", 9, 12)), "tiles_new": _tiles(wood.sign("SETTINGS", 12)),
            "tiles_screen": screen}, glyphs


NAMES = dict(
    disable_lcd=0x02C1, gfx_header=0x0602, palettes=0x04E7, send=0x05B6, registers=0x02EA,
    sound=0x0C74, sprites=0x0D3D, copy=0x0472, keys=0xC482,
    mode=0xCBB3, step=0xCBB4, came_from=0xCBBB, row=0xCBBC, first=options.FIRST)


def on_sound_change(gb, labels, bank, sound):
    """Have a change of the music or the sounds be heard at once."""
    code, _ = assemble(f"ld hl,{sound['refresh']}\n ld e,{bank}\n jp $008A", labels["sounds_changed"])
    gb.write(BANK, labels["sounds_changed"], code, expect=b"\xC9" + bytes(len(code) - 1))


def install(gb, routines):
    """`routines`: what options.install returned."""
    at, names = TILES, dict(NAMES, save=routines["save"], masks=routines["masks"])
    graphics, glyphs = _graphics(gb)
    for name, data in graphics.items():
        gb.write(BANK, at, data)
        names[name], names["n_" + name] = at, len(data)
        at += len(data)

    words = "".join(
        f"w_{n}_{i}: db {','.join(str(glyphs[c]) for c in text)},0\n"
        for n, texts in VALUES.items() for i, text in enumerate(texts))
    # a word of each setting's values is found at `words` + 8 * setting + 2 * value
    table = "words: dw " + ",".join(
        f"w_{n}_{min(i, len(VALUES[n]) - 1)}" for n in options.SETTINGS for i in range(4)) + "\n"

    def plank(row, column, tiles, first):
        return f"""
    ld hl,{MAP + 32 * row + column}
    ld bc,{first << 8 | tiles}
    call plank"""
    planks = "".join(plank(row, SIGN_X, 1, 0xA0) + plank(row, SIGN_X + 1, 5, 0xA2 + 10 * i)
                     for i, row in enumerate(ROWS))
    source = f"""
list:                       ; the files: a sign more. Called for every change on that screen
    ld a,(mode)
    dec a
    jr nz,list_send         ; it is the one to erase files
    {plank(13, 9, 9, 0x80)}
list_send:
    ld a,$08
    jp send

speed:                      ; the box for the speed of messages would cover half of the sign
    ld hl,{MAP + 32 * 13 + 9}
    ld b,9
speed_dot:
    ld (hl),$02
    set 2,h
    ld (hl),$0A
    res 2,h
    inc hl
    dec b
    jr nz,speed_dot
    call list_send
    ld a,$16
    jp send

list_tiles:
    ld hl,tiles_list
    ld bc,n_tiles_list
    jr tiles
new:                        ; NEW GAME, SETTINGS
    ld hl,tiles_new
    ld bc,n_tiles_new
    call tiles
    ld c,8                  ; first all three signs away
new_row:
    ld hl,{MAP + 4}
    call new_line
    dec c
    jr nz,new_row
    ld hl,{MAP + 32 * 8 + 4}
    ld bc,{0xA0 << 8 | 12}
    call plank_1
    {plank(11, 4, 12, 0x80)}
    jr list_send
new_line:                   ; row 6 + c
    push bc
    ld a,c
    add a,6
    ld b,0
    swap a                  ; times 32
    rlca
    ld c,a
    and 224
    ld e,a
    ld a,c
    and 31
    ld d,a
    add hl,de
    ld b,12
new_dot:
    ld (hl),$02             ; black
    set 2,h
    ld (hl),$0A
    res 2,h
    inc hl
    dec b
    jr nz,new_dot
    pop bc
    ret

tiles:                      ; hl: from, bc: how many bytes. The screen is off
    xor a
    ld ($FF4F),a
    ld de,$8800
    ld a,(first)            ; the look; nesmenus.py has the same tiles without wood
    or a
    jp z,copy
    ld a,h
    add a,{OTHER_SIGNS >> 8}
    ld h,a
    jp copy

plank:                      ; hl: place on the map, b: first tile, c: how wide
    ld d,{WOOD}
    jr plank_go
plank_1:                    ; one whose tiles are in the other vram bank
    ld d,{WOOD + 8}
plank_go:
    push hl
    call plank_row
    pop hl
    ld a,l
    add a,32
    ld l,a
    jr nc,plank_low
    inc h
plank_low:
    inc b                   ; the lower tiles are the odd ones
plank_row:
    push bc
plank_dot:
    ld a,b
    ld (hl),a
    add a,2
    ld b,a
    set 2,h                 ; its colours are {ATTR - MAP} further on
    ld (hl),d
    res 2,h
    inc hl
    dec c
    jr nz,plank_dot
    pop bc
    ret

screen:                     ; called every frame while the screen is open
    ld a,(step)
    or a
    jr nz,live
    ld (row),a
    call draw
live:
    ld a,(keys)
    ld c,a
    ld b,1
    bit 7,c
    jr nz,move
    ld b,{len(ROWS) - 1}
    bit 6,c
    jr nz,move
    ld b,1
    bit 4,c
    jr nz,change
    bit 0,c
    jr nz,change
    ld b,7
    bit 5,c
    jr nz,change
    ld a,c
    and $0E
    jr z,show
    ld a,$56                ; back to the screen it was opened from
    call sound
    ld a,(came_from)
    ld (mode),a
    xor a
    ld (step),a
    jr show
move:
    ld a,(row)
    add a,b
    cp {len(ROWS)}
    jr c,moved
    sub {len(ROWS)}
moved:
    ld (row),a
    ld a,$84
    call sound
    jr show

change:                     ; b: 1 for the next value, 7 for the one before
    ld a,(row)
    ld e,a
    ld d,0
    ld hl,masks
    add hl,de
    ld c,(hl)               ; the values this ROM has
    call where
    ld d,(hl)               ; what it was
next:
    ld a,(hl)
    add a,b
    and 7
    ld (hl),a
    ld e,a
    inc e
    ld a,c
bit:
    rrca
    dec e
    jr nz,bit
    jr nc,next
    ld a,(hl)
    cp d
    jr z,show               ; there is only one
    call save
    ld a,(row)
    or a
    jr nz,not_look
    call draw
    jr click
not_look:
    cp 2
    call nc,sounds_changed
    call values
    ld a,$08
    call send
click:
    ld a,$84
    call sound

show:                       ; the cursor, and arrows at the value
    call place
    ld hl,acorn
    call sprites
    call place
    ld hl,arrow_left
    call sprites
    call length
    add a,a
    add a,a
    add a,a
    ld e,a
    push de
    call place
    pop de
    ld a,c
    add a,e
    ld c,a
    ld hl,arrow_right
    jp sprites
place:                      ; b: how far down the row is
    ld a,(row)
    swap a                  ; two tiles for each
    ld b,a
    ld c,0
    ret
length:                     ; a: letters in the value of this row
    ld a,(row)
    call word
    ld a,$FF
length_next:
    inc a
    ld b,(hl)
    inc hl
    inc b
    dec b
    jr nz,length_next
    ret
where:                      ; hl: the byte of setting de
    ld hl,first
    add hl,de
    bit 2,e
    ret z
    ld hl,{options.WALK}    ; the fifth is not next to the others
    ret
word:                       ; hl: the value of setting a, as tiles
    ld e,a
    ld d,0
    call where
    ld b,(hl)
    add a,a
    add a,a
    add a,b
    add a,a
    ld e,a
    ld hl,words
    add hl,de
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    ret

draw:
    call disable_lcd
    ld a,$A0
    call gfx_header
    ld a,$A6
    call gfx_header
    ld a,$05
    call palettes
    ld hl,tiles_screen
    ld bc,n_tiles_screen
    call tiles
    ld hl,{MAP + 32 + 2}
    ld bc,{0x80 << 8 | 16}
    call plank
    ld c,8
draw_row:                   ; the signs of the layout go
    ld hl,{MAP + 4}
    call new_line
    dec c
    jr nz,draw_row
    {planks}
    call values
    ld a,$08
    call send
    ld a,1
    ld (step),a
    ld a,$05
    jp registers

values:                     ; all of them, over what was there
    xor a
values_next:
    push af
    call word
    pop af
    push af
    push hl
    add a,a                 ; two rows for each
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    ld de,{MAP + 32 * ROWS[0] + VALUE_X}
    add hl,de
    pop de
    ld c,{LONGEST}
letter:
    ld a,(de)
    or a
    jr z,letter_none
    inc de
    ld (hl),a
    push de
    ld de,32
    add hl,de
    inc a
    ld (hl),a
    set 2,h
    ld (hl),{WHITE}
    ld de,$FFE0
    add hl,de
    ld (hl),{WHITE}
    res 2,h
    pop de
    jr letter_next
letter_none:
    push de
    ld de,32
    ld (hl),$02
    add hl,de
    ld (hl),$02
    set 2,h
    ld (hl),$0A
    ld de,$FFE0
    add hl,de
    ld (hl),$0A
    res 2,h
    pop de
letter_next:
    inc hl
    dec c
    jr nz,letter
    pop af
    inc a
    cp {len(ROWS)}
    jr nz,values_next
    ret

sounds_changed:             ; see on_sound_change
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop

acorn: db 1,{8 * ROWS[0] + 18},{8 * SIGN_X + 9},$28,4
arrow_left: db 1,{8 * ROWS[0] + 16},{8 * VALUE_X},$2E,$21
arrow_right: db 1,{8 * ROWS[0] + 16},{8 * VALUE_X + 8},$2E,1
{table}{words}"""
    code, labels = assemble(source, CODE, names)
    if CODE + len(code) > TILES:
        raise ValueError("the code of the settings screen is too long")
    gb.write(BANK, CODE, code)
    _menus(gb, labels)
    return labels


def _menus(gb, labels):
    """In bank 2: the ways to the screen, over what was the game link."""
    def far(name):
        return f"ld hl,{labels[name]}\n ld e,{BANK}\n"
    code, stubs = assemble(f"""
    {far("screen")}
    jp $008A
list:
    {far("list")}
    jp $008A
speed:
    {far("speed")}
    jp $008A
list_ready:
    {far("list_tiles")}
    call $008A
    jp $4125
new:
    {far("new")}
    jp $008A
chosen:                     ; which menu follows: SETTINGS is number 4 here
    ld a,($CBBC)
    cp 4
    jr nz,chosen_other
    ld a,7
    or a
    ret
chosen_other:
    cp 3
    jp z,$41D3
    jp $41C5
input:                      ; as Seasons', with one more place on the way down
    ld a,($C482)
    ld c,a
    ld b,1
    bit 7,c
    jr nz,move
    ld b,4
    bit 6,c
    jr nz,move
    and $09
    ret
move:
    ld a,($CBBC)
    call order
    add a,b
    cp 5
    jr c,moved
    sub 5
moved:
    call order
    ld hl,$CBBC
    call $446A
    call $4A0A
    xor a
    ret
order:                      ; 0 1 2, then 4, and 3 last
    cp 3
    ret c
    cpl
    add a,8
    ret
cursor: dw places,$4AA8
places: db $34,8,$4C,8,$64,8,$E0,$E0,$6A,$4A
""", OLD)
    if OLD + len(code) > OLD_END:
        raise ValueError("too long for bank 2")
    gb.write(2, OLD, code)

    def jump(op, name):
        return bytes([op]) + stubs[name].to_bytes(2, "little")
    CALL, JP = 0xCD, 0xC3
    gb.write(2, 0x4196, jump(CALL, "input"), expect=b"\xCD\x27\x44")
    gb.write(2, 0x4193, jump(JP, "list_ready"), expect=b"\xC3\x25\x41")
    gb.write(2, 0x41BE, jump(JP, "chosen") + bytes(4), expect=b"\xFA\xBC\xCB\xFE\x03\x28")
    gb.write(2, 0x4A52, jump(JP, "list") + bytes(2), expect=b"\x3E\x08\xC3\xB6\x05")
    gb.write(2, 0x4A90, stubs["cursor"].to_bytes(2, "little"), expect=b"\x9C\x4A")
    gb.write(2, 0x41B9, jump(JP, "speed"), expect=b"\x3E\x16\xC3\xB6\x05")
    gb.write(2, 0x4204, jump(CALL, "list") + bytes(2), expect=b"\x3E\x08\xCD\xB6\x05")
    # NEW GAME and SETTINGS: two places for the cursor, and where they lead
    gb.write(2, 0x4258, jump(CALL, "new") + bytes(2), expect=b"\x3E\x08\xCD\xB6\x05")
    gb.write(2, 0x4290, b"\x02\x07", expect=b"\x02\x06\x07")
    gb.write(2, 0x4298, b"\xE6\x01", expect=b"\xE6\x03")
    gb.write(2, 0x4ADC, b"\x40\x20\x58\x20", expect=b"\x38\x20\x50\x20")
