"""Everything around the game in the NES look: the status bar, the letters, both pages of the
pause menu, the maps and the menus for the files.

The game's own code goes on drawing the parts that change, so a digit, a heart or a name
keeps the tile number it has in Seasons and only the picture behind the number is another.
What stands still (frames, signs, headlines) is laid out here. Colour 3 is black on all
these screens but the maps of the levels, where it is 0.
"""
from . import options, pause, settings
from .art import decompress
from .asm import assemble
from .items import nes_tile
from .nestiles import dots, patterns, tile
from .sprites import NesSprites

BLACK, WHITE, PEACH = 0x0F, 0x30, 0x36
BLUE, RED, ORANGE, GREY = 0x12, 0x16, 0x27, 0x00
FRAME = BLUE, RED, WHITE, BLACK            # the usual palette of these screens
LINE, STRESS, INK, VOID = range(4)         # and what its colours are for
MAP, ATTR = 0xD000, 0xD400                 # work memory bank 4
BOX = 3, 14                                # first and last line of the boxes on the status bar
LOW = 0x9000                               # where tile 0 is

FONT = 0x7F                                # bank for the letters and the pictures of items
SMALL, NES_FONT = 0x4720, 0x7000           # Seasons' letters, the NES's for texts
PLAIN_FONT, FONT_SIZE = 0x5800, 0x17A0     # a copy of Seasons' as they are
RECORDS_AT, RECORDS = 0x46FE, 0x472B       # bank $3F: what a thing looks like in the menu
STUB_2, STUB_3F, KEY_AT, CLEAR_AT = 0x7F00, 0x7F10, 0x5148, 0x549D
HELD_AT = 0x52B7, 0x52C5
ICONS_AT = 0x8000                          # in video memory bank 1, tile pairs from $80 on

SIGNS = {b: a for a, b in enumerate("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")}
SIGNS.update({" ": 0x24, ",": 0x28, "!": 0x29, "'": 0x2A, "&": 0x2B, ".": 0x2C, '"': 0x2D, "?": 0x2E, "-": 0x2F})
CORNERS = {"tl": 0x69, "h": 0x6A, "tr": 0x6B, "v": 0x6C, "br": 0x6D, "bl": 0x6E}
RUPEE, KEY, HEART = 0xF7, 0xF9, 0xF2
TWO_COLOURS = 3, 1, 0, 2                   # red, orange and pink, as the hearts' palette has them

# Things in the menu: where Seasons keeps the record -> NES sprite, row of its palettes,
# whether the other half is its mirror image, and whether a number stands beside it.
SWORD, SHIELD, BOOMERANG, FLAGS = 0x7079, 0x708E, 0x70B1, 0x6DA1
THINGS = {SWORD: (0x20, 0), SWORD + 7: (0x20, 1), SWORD + 14: (0x48, 2),
          SHIELD: (0x56, 1), SHIELD + 7: (0x56, 0), BOOMERANG: (0x36, 0), BOOMERANG + 7: (0x36, 1),
          0x7010: (0x26, 1), 0x7017: (0x26, 2), 0x7033: (0x2A, 0), 0x712F: (0x24, 2)}
THINGS.update({FLAGS + 7 * treasure: what for treasure, what in {
    0x03: (0x34, 1), 0x04: (0x22, 2), 0x07: (0x4A, 1), 0x16: (0x4E, 2), 0x44: (0x2C, 2), 0x4B: (0x6C, 0),
    0x4C: (0x42, 2), 0x4D: (0x40, 2), 0x2F: (0x40, 1), 0x4E: (0x76, 0), 0x4F: (0x28, 1), 0x53: (0x28, 0),
    0x50: (0x46, 1), 0x51: (0x46, 2), 0x54: (0x4C, 1)}.items()})
MIRRORED, COUNTED = (0x6C, 0x76), (0x34,)
ZELDA, LINK = 0xF6, (BLACK, 0x29, 0x27, 0x17)
TRIFORCE, TRIFORCE_SLOT = 0x6E, 0x2C       # the pieces on the second page have a slot of their own


# --- tiles ----------------------------------------------------------------------------------

class Tiles:
    """The NES's background tiles in the colours of the menus."""

    def __init__(self, rom):
        self.common, self.levels = patterns(rom, True), patterns(rom, False)
        self.black = tile([[VOID] * 8] * 8)

    def take(self, n, order, levels=False):
        """Tile n with other numbers for its colours."""
        source = self.levels if levels else self.common
        return tile([[order[d] for d in row] for row in dots(source[n])])

    def letter(self, c, ink=INK, paper=VOID):
        return self.take(SIGNS[c.upper()], (paper, ink, ink, ink))

    def frame(self, name, line=LINE, paper=VOID):
        return self.take(CORNERS[name], (paper, line, line, line))

    def joint(self, *sides, line=LINE):
        """Where lines of a frame meet; `sides` are those they leave by."""
        across, down = dots(self.frame("h", line)), dots(self.frame("v", line))
        middle = [x for x in range(8) if down[0][x] == line]
        level = [y for y in range(8) if across[y][0] == line]
        out = [[VOID] * 8 for _ in range(8)]
        for y in range(8):
            for x in range(8):
                on_column = x in middle and (y <= max(level) if "up" in sides else y >= min(level)) \
                    or x in middle and {"up", "down"} <= set(sides)
                on_row = y in level and (x <= max(middle) if "left" in sides else x >= min(middle)) \
                    or y in level and {"left", "right"} <= set(sides)
                if on_column and {"up", "down"} & set(sides) or on_row and {"left", "right"} & set(sides):
                    out[y][x] = line
        return tile(out)

    def bracket(self, c, behind=False):
        """A letter beside the box of a button: its tile with the upper part of the bracket,
        that with the lower part, and what both reach into the next tiles. For all that to
        fit, the strokes of the letter lose a dot and the bracket has thin lines: a bomb
        fills its square from side to side. `behind`: the letter comes after, and before it is
        no room for more than the upright."""
        letter = [[row[i] for i in (0, 2, 3, 4, 6)] for row in dots(self.letter(c))] + [[VOID] * 5] * 8
        rows = [strokes + [VOID] + self._edge(y) for y, strokes in enumerate(letter)]
        if behind:
            rows = [[row[6], VOID] + row[:5] + [VOID] for row in rows]
        arms = [[LINE if y in BOX else VOID] + [VOID] * 7 for y in range(16)]
        return [tile(part) for part in (rows[:8], rows[8:], arms[:8], arms[8:])]

    @staticmethod
    def _edge(y):
        """The upright of a bracket and the beginning of its arms, in a line of the status bar."""
        return [LINE if BOX[0] <= y <= BOX[1] else VOID, LINE if y in BOX else VOID]

    def bracket_end(self):
        """The other side of the box, upper and lower tile, and an upright between two boxes."""
        rows = [[self._edge(y)[1]] * 2 + [self._edge(y)[0]] + [VOID] * 5 for y in range(16)]
        between = tile([[VOID] * 3 + [LINE] + [VOID] * 4] * 8)
        return tile(rows[:8]), tile(rows[8:]), between

    def sign(self, text, width, ink=INK, left=None, high=4):
        """A word on black, `width` tiles wide and two high; upper and lower tile by turns."""
        rows = [[VOID] * 8 * width for _ in range(16)]
        x = (8 * width - 8 * len(text)) // 2 if left is None else left
        for i, c in enumerate(text):
            for y, line in enumerate(dots(self.letter(c, ink))):
                rows[y + high][x + 8 * i:x + 8 * i + 8] = line
        return split([row[:8 * width] for row in rows])        # the last dots of a letter are blank

    def headline(self, text, width=16):
        """A word in the upper edge of a frame."""
        first = (width - len(text)) // 2
        out = b""
        for x in range(width):
            i = x - first
            out += self.letter(text[i], STRESS) if 0 <= i < len(text) else \
                self.black if i in (-1, len(text)) else self.frame("h")
            out += self.black
        return out


def split(rows):
    """Rows of dots, 16 high, as tiles: down first, then across."""
    return b"".join(tile([row[x:x + 8] for row in rows[y:y + 8]])
                    for x in range(0, len(rows[0]), 8) for y in (0, 8))


def seasons_tiles(gb, header, entry):
    at = int.from_bytes(gb.read(1, 0x6926 + 2 * header, 2), "little") + 6 * entry
    source, high, low, _, _, n = gb.read(1, at, 6)
    return decompress(gb, source, high << 8 | low, ((n & 0x7F) + 1) * 16)


def hud(gb, t):
    """Tiles $00-$1F, which are there on every screen but the maps."""
    old = seasons_tiles(gb, 0x20, 0)
    heart = dots(t.common[HEART])
    empty = [[INK if d else VOID for d in row] for row in heart]

    def filled(red):
        """An empty heart with one, two or three of its quarters in red."""
        return tile([[STRESS if d and red(x, y) else e for x, (d, e) in enumerate(zip(a, b))]
                     for y, (a, b) in enumerate(zip(heart, empty))])
    quarters = (filled(lambda x, y: x < 4 and y >= 4), filled(lambda x, y: x < 4),
                filled(lambda x, y: x < 4 or y >= 4))
    out = [t.black] * 32
    out[0x03], out[0x04] = old[0x30:0x40], old[0x40:0x50]      # arrows, which fit as they are
    out[0x05], out[0x06], out[0x1C], out[0x1D] = t.bracket("B")
    out[0x08] = t.bracket("A")[0]
    out[0x1E], out[0x1F] = t.bracket("A", behind=True)[:2]
    out[0x09] = t.take(RUPEE, TWO_COLOURS)
    out[0x1A], out[0x0A], out[0x07] = t.bracket_end()
    out[0x0B] = tile(empty)
    out[0x0C:0x0F] = quarters
    out[0x0F] = tile([[STRESS if d else VOID for d in row] for row in heart])
    for d in range(10):
        out[0x10 + d] = t.letter(str(d))
    out[0x1B] = t.letter("X")
    return b"".join(out)


# --- letters ----------------------------------------------------------------------------------

def shape(t, c):
    """An NES letter as the eight bytes of a font, where the dots of the letter are 0."""
    return bytes(sum((d != INK) << 7 - x for x, d in enumerate(row)) for row in dots(t.letter(c)))


def fonts(gb, t):
    """Seasons' letters with the NES's in their places: for texts, where small letters become
    capitals, and for the names of files, where they stay apart from them. The NES has none,
    so those are Seasons' with strokes of two dots, as thick as the capitals."""
    plain = gb.read(0x1C, 0x4000, FONT_SIZE)
    names, texts = bytearray(plain), bytearray()
    for code in range(0x20, 0x80):
        at, c = SMALL - 0x4000 + 16 * code, chr(code)
        glyph = plain[at:at + 16]
        if c.upper() in SIGNS:
            glyph = b"\xFF" * 5 + shape(t, c) + b"\xFF" * 3
        texts += glyph
        if c.upper() in SIGNS:                # on one line with the small ones
            glyph = b"\xFF" * 7 + shape(t, c) + b"\xFF"
        if c.islower():
            glyph = bytes(b & (b >> 1 | 0x80) for b in plain[at:at + 16])
        names[at:at + 16] = glyph
    return plain, bytes(names), bytes(texts)


FONT_CODE = """
letter:                     ; for texts. d: which, bc: where to
    push bc
    ld l,d
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    ld a,($D0D2)            ; which of three sets of letters
    or a
    jr nz,letter_other
    ld bc,plain_small
    ld a,(look)
    or a
    jr z,letter_add
    ld a,d
    cp $20
    jr c,letter_add
    cp $80
    jr nc,letter_add
    ld bc,nes_font-$200
    jr letter_add
letter_other:
    ld bc,plain
    dec a
    jr z,letter_add
    ld bc,plain+$600
letter_add:
    add hl,bc
    pop bc
    call draw
    xor a
    ld ($D0D2),a
    ret

record:                     ; bc: just behind the record of a thing, which is at $CEC0
    ld hl,things
record_next:
    ld a,(hl+)
    ld e,a
    ld a,(hl+)
    or a
    ret z
    cp b
    jr nz,record_skip
    ld a,e
    cp c
    jr z,record_found
record_skip:
    ld a,5
    db $D7                  ; rst $10: hl += a
    jr record_next
record_found:
    ld de,$CEC1
    ld b,5
record_byte:
    ld a,(hl+)
    ld (de),a
    inc e
    dec b
    jr nz,record_byte
    ret
"""
DRAW, DRAW_END = 0x18D6, 0x1922            # bank 0: makes a tile of a letter; it can stand anywhere


def install_fonts(look, t):
    """Bank 0's two routines for letters: the one for texts moves to our bank, and what it
    leaves behind has room for the rest that has to be in bank 0."""
    gb = look.gb
    plain, names, texts = fonts(gb, t)
    pictures, things = icons(look.world.rom)
    gb.write_new(FONT, 0x4000, names)
    gb.write_new(FONT, PLAIN_FONT, plain)
    gb.write_new(FONT, NES_FONT, texts)
    at = NES_FONT + len(texts)
    draw = gb.read(0, DRAW, DRAW_END - DRAW)
    # its one mention of an address is the small heart, always red
    draw = draw.replace(b"\xFE\x48", bytes([0xFE, PLAIN_FONT + 0x860 >> 8]), 1)
    where = dict(look=options.LOOK, plain=PLAIN_FONT, plain_small=PLAIN_FONT + SMALL - 0x4000,
                 nes_font=NES_FONT, draw=at + len(things))
    gb.write_new(FONT, at, things + draw)
    code, labels = assemble(FONT_CODE, at + len(things) + len(draw), dict(where, things=at))
    gb.write_new(FONT, at + len(things) + len(draw), code)

    source = f"""
    push hl
    push de
    ld d,a
    ld e,{FONT}
    ld hl,{labels["letter"]}
    call $008A
    pop de
    pop hl
    ret
names:                      ; the bank of the letters for names
    ld a,({options.LOOK})
    dec a
    ld a,$1C
    jr nz,names_bank
    ld a,{FONT}
names_bank:
    ldh ($97),a
    ld ($2222),a
    ret
"""
    code, own = assemble(source, 0x18A6)
    if gb.read(0, DRAW_END - 1, 2) != b"\xC9\xC5":        # its last byte, and the next one's first
        raise ValueError("the routine for letters is not where it should be")
    gb.write(0, 0x18A6, code + bytes(DRAW_END - 0x18A6 - len(code)), expect=b"\xE5\xD5\xC5\xCD\xAC\x01")
    gb.write(0, 0x19BE, b"\xCD" + own["names"].to_bytes(2, "little") + bytes(4),
             expect=b"\x3E\x1C\xE0\x97\xEA\x22\x22")
    look.room_in_bank_0 = 0x18A6 + len(code), DRAW_END
    _items(gb, labels["record"], pictures, look)


# --- things ------------------------------------------------------------------------------------

def icon(rom, sprite):
    """16x16 dots as four tiles: left half, right half."""
    rows = dots(nes_tile(rom, sprite))
    if sprite in MIRRORED or sprite == TRIFORCE:
        rows = [row + row[::-1] for row in rows]
    elif sprite in COUNTED:
        rows = [row + [0] * 8 for row in rows]
    else:
        rows = [[0] * 4 + row + [0] * 4 for row in rows]
    return split(rows)


def icons(rom):
    """A sheet of them, and for each record what stands in its place."""
    slots, sheet = {}, {}
    # Seasons changes the colours of those before $86 on its status bar
    free = [s for s in range(6, 0x30, 2) if s != TRIFORCE_SLOT]
    piece = dots(nes_tile(rom, TRIFORCE))
    piece = [row + row[::-1] for row in piece[3:] + piece[:3]]        # higher: a word goes between
    sheet[TRIFORCE_SLOT] = split(piece)
    table = b""
    for record, (sprite, row) in THINGS.items():
        if sprite not in slots:
            slots[sprite] = free.pop(0)
            sheet[slots[sprite]] = icon(rom, sprite)
        n = 0x80 + slots[sprite]
        table += (record + 7).to_bytes(2, "little")
        table += bytes([n, row, n + 1, row, 1 if sprite in COUNTED else 0xFF])
    return b"".join(sheet.get(s, bytes(64)) for s in range(0, 0x30, 2)), table + b"\0\0"


def _items(gb, record, pictures, look):
    bank, at = look.store(pictures)
    look.icons = pictures
    code, _ = assemble(f"""
    ld a,({options.LOOK})
    or a
    jr z,as_it_was
    ld b,h
    ld c,l
    ld e,{FONT}
    ld hl,{record}
    call $008A
as_it_was:
    ld hl,$CEC0
    pop bc
    pop de
    ret""", STUB_3F)
    gb.write_free(0x3F, STUB_3F, code)
    gb.write(0x3F, RECORDS, b"\xC3" + STUB_3F.to_bytes(2, "little"), expect=b"\x21\xC0\xCE\xC1\xD1\xC9")
    key_bank, key = look.store(look.menu_tiles.take(KEY, TWO_COLOURS))
    code, own = assemble(f"""
icon:                       ; bc: how far into the sheet
    ld a,({options.LOOK})
    or a
    jr nz,icon_nes
    ld hl,$7620
    add hl,bc
    ld b,$1B
    jp $1A49                ; copy20BytesFromBank
icon_nes:
    ld hl,{at}
    add hl,bc
    ld b,{bank}
    jp $1A49
key:                        ; in the levels a key stands where the rupee was
    ld c,a
    ld a,({options.LOOK})
    or a
    jr nz,key_nes
    ld a,c
    ld hl,$7C20
    db $D7                  ; rst $10: hl += a
    ld bc,$001B
    jr key_go
key_nes:
    ld hl,{key}
    ld bc,{key_bank}
key_go:
    ld de,$9090
    jp $0566                ; queueDmaTransfer
held:                       ; a button's picture, if it has one
    jr c,held_go
    ld a,({options.LOOK})
    or a
    ret z
    ld h,$D6                ; what was there before would show through the box
    ld l,e
    ld b,$40
    xor a
    jp $044C                ; fillMemory
held_go:
    jp $5480                ; loadItemIconGfx
nothing:
    ld a,({options.LOOK})
    dec a
    jr z,nothing_go
    ld a,$FF
nothing_go:
    jp $044C                ; fillMemory
""", STUB_2)
    gb.write_free(2, STUB_2, code)
    gb.write(2, 0x5490, b"\xC3" + own["icon"].to_bytes(2, "little") + bytes(6),
             expect=b"\x21\x20\x76\x09\x06\x1B\xC3\x49\x1A")
    gb.write(2, CLEAR_AT, b"\xC3" + own["nothing"].to_bytes(2, "little") + bytes(2),
             expect=b"\x3E\xFF\xC3\x4C\x04")
    for at in HELD_AT:
        gb.write(2, at, b"\xCD" + own["held"].to_bytes(2, "little"), expect=b"\xDC\x80\x54")
    gb.write(2, KEY_AT, b"\xCD" + own["key"].to_bytes(2, "little") + bytes(10),
             expect=b"\x21\x20\x7C\xD7\x11\x90\x90\x01\x1B\x00\xCD\x66\x05")


# --- screens ------------------------------------------------------------------------------------

class Screen:
    """What stands in rows of 20 squares, as tile and colours; 32 to a row in memory."""

    def __init__(self, rows, first=0, fill=(0x02, 0x00)):
        self.first, self.cells = first, [[fill] * 20 for _ in range(rows)]

    def put(self, x, y, *cells):
        for i, cell in enumerate(cells):
            self.cells[y - self.first][x + i] = cell

    def column(self, x, y0, y1, cell):
        for y in range(y0, y1 + 1):
            self.put(x, y, cell)

    def sign(self, x, y, width, first, attr):
        """A word whose tiles go down first."""
        for i in range(width):
            self.put(x + i, y, (first + 2 * i & 255, attr))
            self.put(x + i, y + 1, (first + 2 * i + 1 & 255, attr))

    def parts(self):
        at = 32 * self.first
        return [(base + at, 4, b"".join(bytes(c[i] for c in row).ljust(32, b"\0") for row in self.cells))
                for i, base in ((0, MAP), (1, ATTR))]


class Block:
    """Tiles that a screen uses, numbered as they come."""

    def __init__(self, first, attr):
        self.first, self.attr, self.known = first, attr, {}

    def __call__(self, data):
        n = self.known.setdefault(data, len(self.known))
        return self.first + n & 255, self.attr

    def data(self):
        return b"".join(self.known)


def status_bar(look, t):
    """Boxes for the two buttons, open at the top beside their letter. The second layout is
    for more than fourteen hearts: one line between the boxes."""
    look.header("gfx", [(LOW, 0, look.hud)], 0x20)
    above, icon_ = 0x80, 0x81
    box = [(0x1C, above), None, None, (0x1A, above)], [(0x1D, above), None, None, (0x0A, above)]
    wide = [(0x05, above), *box[0], (0x08, above), *box[0], (0x00, icon_)]
    wide_ = [(0x06, above), *box[1], (0x06, above), *box[1]]
    tight = [(0x05, above), box[0][0], None, None, (0x07, above), None, None, None, (0x1E, above), (0x00, icon_)]
    tight_ = [(0x06, above), box[1][0], None, None, (0x07, above), None, None, None, (0x1F, above)]
    for header, rows, first in ((0x21, (wide, wide_), 13), (0x22, (tight, tight_), 12), (0x23, (wide, wide_), 13)):
        maps, attrs = b"", b""
        for row in rows:
            row = [c or (0x00, 0x80) for c in row] + [(0x00, 0x80)] * (32 - len(row))
            hearts = [(n, a if i < first else icon_) for i, (n, a) in enumerate(row)]
            maps += bytes(n for n, _ in hearts)
            attrs += bytes(a for _, a in hearts)
        look.header("gfx", [(0xD240, 4, maps), (0xD640, 4, attrs)], header)
    hearts = ORANGE, RED, PEACH, BLACK
    look.palettes({0: FRAME, 1: hearts}, 0x0F, keep=True)
    for header in 0x0D, 0x0E, 0xBD:
        look.palettes({1: hearts}, header)


def pause_menu(look, t, rom, info):
    """Page one: what goes on the buttons. Page two: the rest."""
    b = Block(0xE0, 0x00)
    line, side = b(t.frame("h")), b(t.frame("v"))
    top_left, top_right = b(t.frame("tl")), b(t.frame("tr"))
    low_left, low_right = b(t.frame("bl")), b(t.frame("br"))
    empty = b(t.black)

    def words_(text, ink):
        return [empty if c == " " else b(t.letter(c, ink)) for c in text]

    def box(screen, top, bottom, title=None):
        screen.put(0, top, top_left, *[line] * 18, top_right)
        screen.put(0, bottom, low_left, *[line] * 18, low_right)
        for x in (0, 19):
            screen.column(x, top + 1, bottom - 1, side)
        if title:
            screen.put(2, top, empty, *words_(title, STRESS), empty)
    first = Screen(13, 2, empty)
    box(first, 2, 14, "INVENTORY")
    text = Screen(3, 15, empty)
    for i in range(16):
        text.put(2 + i, 15, (0x20 + 2 * i, 9))
        text.put(2 + i, 16, (0x21 + 2 * i, 9))
    second = Screen(12, 3, empty)
    for x in (0, 19):
        second.column(x, 3, 13, side)
    second.put(0, 8, b(t.joint("up", "down", "right")), *[line] * 18, b(t.joint("up", "down", "left")))
    second.put(0, 14, low_left, *[line] * 18, low_right)
    second.put(12, 8, b(t.joint("left", "right", "down")))
    second.put(12, 14, b(t.joint("left", "right", "up")))
    second.put(2, 11, *words_("TRIFORCE", STRESS))                   # between its two rows
    second.column(12, 9, 13, side)
    save = pause.SAVE
    second.sign(14, 12, 4, save, 0x00)
    if len(b.known) > 32:
        raise ValueError("too many tiles for the pause menu")

    look.header("gfx", [(0x8E00, 0, b.data()), (0x8000 + 16 * save, 0, t.sign("SAVE", 4)),
                        (ICONS_AT, 1, look.icons),
                        *first.parts(), *text.parts()], 0x08, keep=True)
    look.header("gfx", first.parts(), 0x09)
    page = look.header("gfx", second.parts())
    rows = [tuple(info[0x13 + 4 * i:0x17 + 4 * i]) for i in range(4)]
    look.palettes({0: FRAME, 1: (ORANGE, RED, WHITE, BLACK), **{2 + i: (BLACK, *r[1:]) for i, r in enumerate(rows)},
                   6: (BLACK, RED, ORANGE, WHITE), 7: (BLACK, ORANGE, ORANGE, BLACK)}, 0x0A, keep=True)
    return page


def level_map(look, t, rom):
    """The NES shows a level as an orange sheet with a black square for each room. Here one
    sees where one has been; with the map the rest is in blue."""
    ink = (0, 1, 1, 1)
    sheet = {i: bytes(16) for i in range(0x80, 0xC0)}
    sheet[0x81] = tile([[0] * 8] * 2 + [[0, 0] + [1] * 4 + [0, 0]] * 4 + [[0] * 8] * 2)       # where Link is
    room = dots(t.levels[0xE2])
    spot = [[1 if 2 <= x < 6 and 2 <= y < 6 else d for x, d in enumerate(row)] for y, row in enumerate(room)]
    sheet[0x83] = tile([[1 if 2 <= x < 6 and 2 <= y < 6 else 0 for x in range(8)] for y in range(8)])
    arrow = dots(look.hud[0x40:0x50])
    arrow = [[1 if d == INK else 0 for d in row] for row in arrow]
    sheet[0x85] = tile(arrow)
    sheet[0x86] = tile([[arrow[7 - x][y] for x in range(8)] for y in range(8)])               # up; it is turned over
    sheet[0x88], sheet[0x89] = t.take(CORNERS["tl"], ink), t.take(CORNERS["bl"], ink)
    for d in range(10):
        sheet[0x90 + d] = t.letter(str(d), 1, 0)
    sheet[0x9A], sheet[0x9B], sheet[0x9C] = (t.letter(c, 1, 0) for c in "XBF")
    sheet[0xAA] = sheet[0xAB] = tile([[0] * 8] * 2 + [[3] * 8] * 4 + [[0] * 8] * 2)
    sheet[0xAC] = tile([[2] * 8] * 8)
    sheet[0xAE] = tile(spot)
    sheet[0xAF] = tile([[2 if d == 2 else 3 for d in row] for row in room])
    for exits in range(16):                 # up, right, down, left; the NES has them the other way round
        n = (exits & 1) << 3 | (exits & 2) >> 1 | (exits & 4) | (exits & 8) >> 2
        sheet[0xB0 + exits] = t.levels[0xE2 + n]
    data = b"".join(sheet[i] for i in sorted(sheet))

    screen = Screen(18, 0, (0xAD, 0x00))
    for i in range(7):
        screen.put(1 + i, 2, (0xC0 + i, 0x00))
    # sprites: the map in two halves, the compass in two, the great key, the small one
    compass = [row + row[-2::-1] + [0] for row in dots(nes_tile(rom, 0x6A))]
    items = icon(rom, 0x4C) + split(compass) + icon(rom, 0x2C)
    look.header("gfx", [(0x8000, 0, items), (0x80C0, 0, nes_tile(rom, 0x2E)), (0x8800, 0, data),
                        *screen.parts()], 0x0F, keep=True)
    for level in range(1, 10):
        name = b"".join(t.letter(c, 1, 0) for c in f"LEVEL-{look.world.level_number(level)}")
        look.header("gfx", [(0x8C00, 0, name)], 0x10 + level)
    plain, orange = (BLACK, WHITE, WHITE, BLUE), (BLACK, WHITE, ORANGE, BLUE)
    look.palettes({0: plain, 1: plain, 2: orange, 3: plain, 4: orange, 5: orange, 6: plain, 7: plain}, 0x09)
    link, red = (BLACK, 0x29, 0x27, 0x17), (BLACK, RED, ORANGE, WHITE)
    look.palettes({0: link, 1: red, 2: red, 3: red, 4: (BLACK, WHITE, WHITE, WHITE), 5: red},
                  0x09, sprites=True)


def _figures(t, rom):
    """The sprites of these menus: Link instead of Seasons' (who may carry a rod there), no
    vines, a heart to point with, and the Triforce of those who start over."""
    left, right = nes_tile(rom, 0x58), nes_tile(rom, 0x0A)
    heart = tile([[1 if d else 0 for d in row] for row in dots(t.common[HEART])])
    triforce = icon(rom, TRIFORCE)
    return [(0x8000, 0, (left + right) * 8), (0x8200, 0, bytes(8 * 16) + _lower(heart)), (0x8300, 0, triforce)]


def _lower(picture):
    """A tile in the middle of two."""
    return bytes(6) + picture + bytes(10)


def _princess(rom):
    """Zelda beside the Link of a finished file, and no heart above her."""
    left = NesSprites(rom, 9).tile(ZELDA)
    right = tile([row[::-1] for row in dots(left[:16])]) + tile([row[::-1] for row in dots(left[16:])])
    return 0x8001, left + right + bytes(32)


def files(look, t, gb, rom):
    """The menus for the files, and those to save and after Link's death: one frame around
    the screen with the headline in its upper edge, and words instead of the wooden signs."""
    frame = [t.frame(n) for n in ("tl", "h", "tr", "v", "bl", "br")]
    TL, H, TR, V, BL, BR = range(0x30, 0x36)
    arrow = dots(look.hud[0x40:0x50])
    back = tile([[STRESS if d == INK else VOID for d in row[::-1]] for row in arrow])
    own = {i: t.black for i in range(0x20, 0x80)}
    own.update({0x20 + i: t.take(SIGNS[str(i + 1)], (3, 0, 0, 0)) for i in range(3)})
    own.update({0x23: back, 0x29: t.letter("O"), 0x2A: t.letter("K")})
    own.update({0x30 + i: data for i, data in enumerate(frame)})
    own.update({0x7D: t.frame("bl"), 0x7E: t.frame("h"), 0x7F: t.frame("v")})
    both = b"".join(own[i] for i in sorted(own))
    look.header("gfx", [(LOW, 0, look.hud), (LOW, 1, look.hud), (LOW + 0x200, 1, both),
                        *_figures(t, rom)], 0xA0, keep=True)

    speed = [t.black] * 32
    for i, c in enumerate("MESSAGE SPEED"):
        speed[i] = t.letter(c)
    for at, word in ((0x10, "SLOW"), (0x14, "FAST")):
        for i, c in enumerate(word):
            speed[at + i] = t.letter(c, STRESS)

    head = {name: t.headline(text) for name, text in dict(
        pick="PICK A FILE", copy="COPY WHAT?", erase="ERASE WHAT?", new="NEW FILE", save="SAVE",
        over="GAME OVER").items()}
    copy, quit_ = (t.sign(w, 5, left=8) for w in ("COPY", "QUIT"))
    erase = t.sign("ERASE", 5)
    top, sign, low = 0x8801, 0x8A01, 0x8AA1

    def three(headline, *lines):
        return head[headline] + b"".join(t.sign(line, 12) for line in lines)
    listing = [(top, head["pick"]), (sign, copy), (low, erase), _princess(rom)]
    loads = {
        0xA1: [(0x9200, b"".join(speed)), *listing], 0xBA: [(0x9200, b"".join(speed)), *listing],
        0xA3: [(top, head["copy"]), (sign, quit_), (low, copy)],
        0xA4: [(top, head["erase"]), (sign, quit_), (low, erase)],
        0xA5: [(top, t.headline("NAME", 5))],
        0xA7: [(top, three("new", "NEW GAME", "", ""))],
        0xA8: [(top, three("save", "CONTINUE", "SAVE", "SAVE & QUIT"))],
        0xA9: [(top, head["over"])], 0xAF: [(sign, quit_ + t.black * 10)]}
    for header in (0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7, 0xA8, 0xA9, 0xAF, 0xBA):
        parts = [(at & 0xFFF0, at & 15, data) for at, data in loads.get(header, [])]
        parts += _frames(gb, header, (TL, H, TR, V, BL, BR))
        look.header("gfx", parts, header, keep=True)
    palettes = dict.fromkeys(range(2, 6), FRAME)
    palettes.update({0: FRAME, 5: (WHITE, RED, WHITE, BLACK), 6: (WHITE, RED, WHITE, BLACK)})
    for header in 0x05, 0x06:
        look.palettes(palettes, header, keep=True)
        look.palettes({0: LINK, 2: LINK, 4: (BLACK, RED, RED, RED)}, header, sprites=True, keep=True)


SPEED_BOX = 0x240                          # where the box for the speed of messages is kept


def _frames(gb, header, frame):
    """Seasons' maps for these screens with all the wood and leaves taken out."""
    TL, H, TR, V, BL, BR = frame
    at = int.from_bytes(gb.read(1, 0x6926 + 2 * header, 2), "little")
    maps = {}
    while True:
        source, high, low, to_high, to_low, n = gb.read(1, at, 6)
        to = to_high << 8 | to_low & 0xF0
        if to >= 0xC000:
            maps[to] = decompress(gb, source, high << 8 | low, ((n & 0x7F) + 1) * 16)
        if not n & 0x80:
            break
        at += 6
    out = []
    for to in [to for to in maps if to < ATTR]:
        numbers, attrs = bytearray(maps[to]), bytearray(maps[to + 0x400])
        for i, (n, a) in enumerate(zip(numbers, attrs)):
            y, x = divmod(to - MAP + i, 32)
            if header == 0xBA and to >= MAP + SPEED_BOX:
                y -= 4                       # it is kept below the screen until it is shown
            if x > 19 or y > 17:
                continue
            wood = a & 0x9F == 0x0A or header == 0xBA and n not in (0x7D, 0x7E, 0x7F)
            edge = {(0, 1): TL, (19, 1): TR, (0, 17): BL, (19, 17): BR}.get((x, y))
            if edge is None and x in (0, 19) and y > 1:
                edge = V
            if edge is None and y == 1 or edge is None and y == 17:
                edge = H
            if header == 0xBA and to >= MAP + SPEED_BOX:
                n, a = _speed(x, y, n, a, frame)
            elif header == 0xA5 and y in (1, 2) and 1 < x < 19:
                n, a = _name(x, y, n, a, H)
            elif wood or edge is not None and a & 0x9F == 0x0A:
                n, a = (edge, 0x0A) if edge is not None else (0x02, 0x0A)
            numbers[i], attrs[i] = n, a
        if to == MAP + 0x1E0 and attrs[15] != 0x0A and attrs[17] == 0x0A:
            for row in (0, 32):              # the cursor stands to the left of the words
                for first, steps in ((4, 1), (11, 2)):
                    for line, blank in ((numbers, 0x02), (attrs, 0x0A)):
                        word = line[row + first:row + first + 5]
                        line[row + first:row + first + 5 + steps] = bytes([blank] * steps) + word
        out += [(to, 4, bytes(numbers)), (to + 0x400, 4, bytes(attrs))]
    return out


def _speed(x, y, n, a, frame):
    """The box for the speed of messages, over the lowest four rows."""
    TL, H, TR, V, BL, BR = frame
    if y == 14:
        return {0: TL, 19: TR}.get(x, H), 0x0A
    if x in (0, 19):
        return V, 0x0A
    if y == 15:
        return (0x20 + x - 3, 0x06) if 3 <= x < 16 else (0x02, 0x0A)
    if y == 16:
        for first, column in ((0x30, 5), (0x34, 11)):
            if column <= x < column + 4:
                return first + x - column, 0x06
        return 0x02, 0x0A
    return (n, 0x06) if 0x11 <= n <= 0x15 and a & 7 == 6 else (0x02, 0x0A)


def _name(x, y, n, a, H):
    """NAME and what has been entered, in the upper edge."""
    if a & 0x9F != 0x0A or n in (0x7D, 0x7E, 0x7F):
        return n, a
    return (H, 0x0A) if y == 1 else (0x02, 0x0A)


# --- the settings --------------------------------------------------------------------------------

def settings_signs(gb, t):
    """The same words as settings.py has on wood, tile for tile."""
    letters = sorted({c for texts in settings.VALUES.values() for text in texts for c in text})
    screen = t.headline("SETTINGS") + settings.signs(
        lambda word: t.sign(word, 6, STRESS, 8 if len(word) > 4 else 11))
    for c in letters:
        rows = [[VOID] * 8] * 4 + dots(t.take(SIGNS[c.upper()], (3, 0, 0, 0))) + [[VOID] * 8] * 4
        screen += split(rows)
    at = settings.TILES + settings.OTHER_SIGNS
    for data in (t.sign("SETTINGS", 9, left=9), t.sign("SETTINGS", 12), screen):
        gb.write_new(settings.BANK, at, data)
        at += len(data)


# --- the map ---------------------------------------------------------------------------------------

def overworld_map(look, t, world):
    """Each screen as the eight by eight dots that are most like it."""
    from .nesmap import small_map
    return small_map(look, t, world)


def install(look, world):
    gb, rom = look.gb, world.rom
    look.world = world
    t = look.menu_tiles = Tiles(rom)
    look.hud = hud(gb, t)
    install_fonts(look, t)
    status_bar(look, t)
    page = pause_menu(look, t, rom, world.levels[0])
    level_map(look, t, rom)
    files(look, t, gb, rom)
    settings_signs(gb, t)
    chart = overworld_map(look, t, world)
    _pages(gb, page, chart)


def _pages(gb, page, chart):
    """The two screens that this game draws with code of its own: a header does it here."""
    at = STUB_2 + 0x60
    paper = gb.read(2, 0x5BC6, 8)            # ld hl,.. ld e,.. jp $008A
    code, own = assemble(f"""
paper:
    ld a,({options.LOOK})
    or a
    ld a,{page}
    jp nz,$0602
    db {",".join(map(str, paper))}
chart:
    ld a,({options.LOOK})
    or a
    ld a,{chart}
    jp nz,$0602
    ld e,$4C
    ld hl,$4000
    jp $008A
""", at)
    gb.write_free(2, at, code)
    gb.write(2, 0x5BC6, b"\xC3" + own["paper"].to_bytes(2, "little"), expect=paper[:3])
    gb.write(2, 0x5F04, b"\xCD" + own["chart"].to_bytes(2, "little") + bytes(5),
             expect=b"\x1E\x4C\x21\x00\x40\xCD\x8A\x00")
