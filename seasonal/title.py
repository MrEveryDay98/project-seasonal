"""The title screen: the NES one, laid out again for a Game Boy screen.

As on the NES: cliffs at the sides and a waterfall between them, and before the evening sky
a frame of vines with the name of the game on a Triforce that glows, and a sword. The
name, the cliffs and the water are Seasons'; the vines, the sword and the words are from
the NES game. The picture is put together here from the user's ROMs and
packed into tiles, so to change its layout change `compose()`.
"""
from . import finish, options
from .art import Sheet, decompress
from .asm import assemble
from .sprites import from_nes
from .tileset import SHEETS

BANK, CODE, DATA = 0x5B, 0x4000, 0x4400
NES_BANK = 0x7E                            # nestitle.py: the same in the NES look
W, H = 20, 18                              # the screen in tiles

SKY, WHITE, BLACK = (31, 23, 20), (31, 31, 29), (0, 0, 0)
RED, GOLD, DEEP_GOLD = (21, 0, 0), (31, 20, 3), (20, 9, 0)
INK = (7, 3, 4)
VINES = (1, 9, 2), (4, 19, 4), (24, 28, 6)
STEEL = INK, (15, 25, 28), WHITE
HILT = INK, (9, 12, 31), (19, 29, 29)
FOAM = WHITE, (18, 26, 31), (9, 16, 31)
WATER = (31, 31, 31), (4, 22, 31), (0, 11, 23), SKY      # as in Sunken City, but before the sky
# What the Triforce goes through while it glows, about once a second
GLOW = [(31, 20, 3), (31, 24, 9), (31, 28, 16), (31, 24, 9), (31, 20, 3), (28, 16, 1), (25, 13, 0),
        (28, 16, 1)]

FRAME = 1, 1, 18, 9                        # left, top, right, bottom: its outer tiles
LOGO_AT = 24, 18
SWORD_AT, HILT_AT = (61, 59), 117             # whole tiles apart
FALLS = 6, 13, 4                           # left, top, width
# How Seasons draws a waterfall, four times over: it falls, foams at the foot, and the left
# and right half of where it begins.
FALLING, FALLING_SIZE, BODY, FOOT, LIP = (0x18, 0x6640), 64, 0, 1, (2, 3)
COPYRIGHT_AT, START_AT = (5, 10), (2, 12)
# Columns of rock from back to front: left and top. Each is four tiles wide.
CLIFFS = [(-3, 1), (19, 2), (17, 13), (-2, 13), (14, 14), (12, 15), (0, 14), (2, 13), (10, 13)]
# Leaves of the vines: NES sprite, place in the frame.
LEAVES = [(0xD2, 120, 5), (0xD4, 128, 5), (0xD6, 40, 0), (0xD6, 98, 0), (0xD2, 132, 28), (0xD4, 1, 26),
          (0xD6, 4, 30), (0xD4, 90, 64), (0xD6, 66, 64), (0xD2, 41, 64)]

ENGINE = dict(copy=0x0472, clear_oam=0x047B, dma=0x0566, sprites=0x0D3A, fade_in=0x3171,
              fading=0xC4AB, clock=0xCBB7, palettes=0xDE80, dirty=0xFFA4, intro=0xC2E7, left=0xCBB3)
FROM_BLACK = dict(fade_in=0x31BE)


# --- what the ROMs have -------------------------------------------------------

class NesTitle:
    def __init__(self, rom):
        self.sprites = rom.read(1, rom.word(1, 0x8D3B), 0x900)         # sprites from $70
        self.tiles = rom.read(1, rom.word(1, 0x8D3D), 0x820)           # tiles from $70
        self.common = rom.read(2, rom.word(2, 0x8002), 0x700)
        self.map = self._map(rom)

    @staticmethod
    def _map(rom):
        """The screen as 32x30 tile numbers, from the orders that draw it."""
        at, out = rom.word(6, 0xA010), bytearray(0x400)
        while (high := rom.read(6, at, 1)[0]) < 0x80:
            low, how = rom.read(6, at + 1, 2)
            to, n, step = (high << 8 | low) - 0x2000, how & 63 or 64, 32 if how & 0x80 else 1
            data = rom.read(6, at + 3, 1 if how & 0x40 else n)
            for i in range(n):
                out[to + i * step] = data[0 if how & 0x40 else i]
            at += 3 + len(data)
        return out

    def tile(self, n):
        data = self.tiles[(n - 0x70) * 16:] if n >= 0x70 else self.common[n * 16:]
        return _dots(from_nes(data[:16]))

    def at(self, x, y):
        return self.tile(self.map[y * 32 + x])

    def sprite(self, n):
        return from_nes(self.sprites[(n - 0x70) * 16:][:32])


def _dots(tile):
    return [[(low >> 7 - x & 1) | (high >> 7 - x & 1) << 1 for x in range(8)]
            for low, high in zip(tile[::2], tile[1::2])]


def falling(gb):
    """The pictures of falling water: four times four tiles."""
    data = gb.read(*FALLING, 4 * FALLING_SIZE)
    return [[_dots(data[at + 16 * i:at + 16 * i + 16]) for i in range(4)]
            for at in range(0, len(data), FALLING_SIZE)]


def _color(raw):
    v = raw[0] | raw[1] << 8
    return tuple(v >> s & 31 for s in (0, 5, 10))


def seasons_logo(gb):
    """The big letters of Seasons' title: rows of "red", "white" or None."""
    vram, at = {}, int.from_bytes(gb.read(1, 0x6926 + 2 * 2, 2), "little")
    maps = {}
    for _ in range(9):
        src, hi, lo, dhi, dlo, n = gb.read(1, at, 6)
        at += 6
        dest, bank = (dhi << 8 | dlo) & 0xFFF0, dlo & 15
        data = decompress(gb, src, hi << 8 | lo, ((n & 0x7F) + 1) * 16)
        if dest >= 0x9800:
            maps[bank] = data
            continue
        for i in range(0, len(data), 16):
            vram[bank, dest + i] = data[i:i + 16]
    raw = gb.read(0x16, 0x4018, 64)
    red, white = _color(raw[6:8]), _color(raw[2:4])
    rows = []
    for y in range(LOGO[1], LOGO[3]):
        row = []
        for x in range(LOGO[0], LOGO[2]):
            i = y // 8 * 32 + x // 8
            n, a = maps[0][i], maps[1][i]
            tile = _dots(vram.get((a >> 3 & 1, (0x9000 if n < 0x80 else 0x8000) + n * 16), bytes(16)))
            c = tile[y % 8 ^ (7 if a & 0x40 else 0)][x % 8 ^ (7 if a & 0x20 else 0)]
            c = _color(raw[(a & 7) * 8 + 2 * c:][:2])
            other = any(l <= x < r and t <= y < b for l, t, r, b in NOT_LOGO)
            row.append(None if other else RED if c == red else WHITE if c == white else None)
        rows.append(row)
    return rows


LOGO = 25, 31, 142, 81                     # where it is on Seasons' screen
NOT_LOGO = [(132, 36, 142, 47), (61, 72, 142, 81)]        # (R), and the words below


# --- the picture --------------------------------------------------------------

def triforce(width, height):
    """It hangs with its point down: a flat face, a groove along the edge."""
    rows = []
    for y in range(height):
        left = y * width // (2 * height)
        right = width - 1 - left
        row = [None] * width
        for x in range(left, right + 1):
            edge = min(x - left, right - x, y * 2 // 3)
            row[x] = DEEP_GOLD if edge in (3, 4) or edge == 0 and (x == right or y == 0) else GOLD
        rows.append(row)
    return rows


class Picture:
    def __init__(self):
        self.dots = [[SKY] * (8 * W) for _ in range(8 * H)]

    def put(self, x, y, rows, colors=None):
        for dy, row in enumerate(rows):
            for dx, c in enumerate(row):
                c = colors[c] if colors else c
                if c and 0 <= x + dx < 8 * W and 0 <= y + dy < 8 * H:
                    self.dots[y + dy][x + dx] = c


def compose(nes, gb):
    p, sheet = Picture(), Sheet(gb, *SHEETS["main"])
    raw = gb.read(0x16, 0x49E0, 48)        # the summer palettes; the first is number 2
    summer = [[_color(raw[8 * i + 2 * c:]) for c in range(4)] for i in range(6)]

    def piece(x, y, metatile, q):
        _, tile, a = sheet.quad(metatile, q)
        rows = [r[::-1] if a & 0x20 else r for r in _dots(tile)][::-1 if a & 0x40 else 1]
        n = max(0, (a & 7) - 2)            # ledges have green rims here
        yellow, *others = summer[n]        # in the corners of rock it is the ground beyond
        p.put(8 * x, 8 * y, rows, (others[0] if n else yellow, *others))

    for left, top in CLIFFS:
        for y in range(top, H):
            for x in range(4):
                metatile = ((0x55, 0x56) if y < top + 2 else (0x45, 0x46))[x // 2]
                piece(left + x, y, metatile, (y - top) % 2 * 2 + x % 2)
    water = falling(gb)
    x0, y0, width = FALLS
    for y in range(y0, H):
        for x in range(x0, x0 + width):
            n = LIP[(x - x0) % 2] if y == y0 else FOOT if y == H - 1 else BODY
            p.put(8 * x, 8 * y, water[0][n], WATER)

    # The frame
    vines = (None, *VINES)
    l, t, r, b = FRAME
    for x in range(l, r + 1):
        for y in (t, b):
            p.put(8 * x, 8 * y, nes.tile(0xE6 if x in (l, r) else 0xE4 + (x - l + 1) % 2), vines)
    for y in range(t + 1, b):
        for x in (l, r):
            p.put(8 * x, 8 * y, nes.tile(0xE2 + (y - t + 1) % 2), vines)
    corner = [a + b for a, b in zip(_tall(nes.sprite(0xCA)), _tall(nes.sprite(0xCC)))]
    corner = [row if y < 10 else row[:11] for y, row in enumerate(corner)]      # less a loose leaf
    for x, flip in ((8 * l, 1), (8 * r - 8, -1)):
        for y, turn in ((8 * t, 1), (8 * b - 8, -1)):
            for dy, row in enumerate(corner):
                dy = dy if turn > 0 else 15 - dy
                p.put(x if flip > 0 else x + 16 - len(row), y + dy, [row[::flip]], vines)
    for n, x, y in LEAVES:
        p.put(8 * l + x, 8 * t + y, _tall(nes.sprite(n)), vines)

    p.put(52, 17, triforce(64, 55))
    p.put(*LOGO_AT, seasons_logo(gb))
    ink = (None, INK, INK, INK)
    for (x, y), row, first, n in ((COPYRIGHT_AT, 17, 13, 14), (START_AT, 20, 8, 17)):
        for i in range(n):
            p.put(8 * (x + i), 8 * y, nes.at(first + i, row), ink)
    for y in range(0, 8 * H, 8):           # no room for the groove beside letters and sky
        for x in range(0, 8 * W, 8):
            square = [(x + i, y + j) for i in range(8) for j in range(8)]
            if {SKY, WHITE} <= {p.dots[j][i] for i, j in square}:
                for i, j in square:
                    if p.dots[j][i] == DEEP_GOLD:
                        p.dots[j][i] = GOLD
    return p, water


def _tall(data):
    return _dots(data[:16]) + _dots(data[16:])


def pack(picture, first=()):
    """Tiles, the number and attributes of each square, and up to eight palettes. The tiles of
    the squares in `first` come first, in that order."""
    squares = [[[row[8 * x:8 * x + 8] for row in picture.dots[8 * y:8 * y + 8]] for x in range(W)]
               for y in range(H)]
    sets = set()
    for y, line in enumerate(squares):
        for x, square in enumerate(line):
            sets.add(frozenset(c for row in square for c in row))
            if len({c for row in square for c in row}) > 4:
                raise ValueError(f"too many colours in square {x}, {y} of the title")
    palettes = []
    for s in sorted(sets, key=lambda s: (-len(s), sorted(s))):
        fits = [p for p in palettes if len(p | s) <= 4]
        if fits:
            best = min(fits, key=lambda p: len(p | s) - len(p))
            best |= s
        else:
            palettes.append(set(s))
    if len(palettes) > 8:
        raise ValueError(f"the title needs {len(palettes)} palettes")
    palettes = [sorted(p) for p in palettes]
    tiles, numbers, attrs = {}, [], []

    def number(s):
        n = next(i for i, p in enumerate(palettes) if {c for row in s for c in row} <= set(p))
        return tiles.setdefault(_tile([[palettes[n].index(c) for c in row] for row in s]), len(tiles)), n
    for x, y in first:
        number(squares[y][x])
    for line in squares:
        for s in line:
            at, n = number(s)
            numbers.append(at & 0xFF ^ 0x80)
            attrs.append(n | (8 if at >> 8 else 0))
    return list(tiles), numbers, attrs, palettes


# --- what moves ---------------------------------------------------------------

def sword(nes):
    """The NES's sword with an outline, as 8x16 sprites: two of the tip, one of the blade,
    three of the hilt."""
    def outlined(columns, dots):
        rows = [[0] * 8 * len(columns)] * 2
        rows += [sum((nes.at(x, 13)[y] for x in columns), []) for y in range(8)]
        rows += [sum((nes.at(x, 14)[y] if x > 21 else [0] * 8 for x in columns), []) for y in range(8)]
        edge = finish.Finish((finish.LIGHT, finish.MAIN, finish.MAIN), columns=dots)
        return finish.tiles(finish.finish(rows, edge)[:16])
    tip = outlined([7, 8, 9], (None, *range(23)))          # one dot later: room for its outline
    blade = outlined([20, 21, 22, 23, 24], tuple(range(40)))
    return tip[:64], blade[32:64], blade[64:]


def install(gb, rom):
    nes = NesTitle(rom)
    picture, water = compose(nes, gb)
    x, y = SWORD_AT
    still = [(y, at, min(2 * i, 4), 1) for i, at in enumerate(range(x, HILT_AT, 8))]
    still += [(y, HILT_AT + 8 * i, 6 + 2 * i, 2) for i in range(3)]
    write(gb, nes, BANK, picture, FALLS, still, (FOAM, STEEL, HILT), SKY, GOLD, GLOW, _elsewhere(),
          water=water)
    labels = {"load": CODE, "frame": CODE + 3}

    def call(address, size, how):
        code, _ = assemble(f"ld e,{BANK}\n ld hl,{labels[how[1]]}\n {how[0]} $008A", address)
        return code.ljust(size, b"\0")
    # loading the picture and its colours; then, every frame, the sprites
    gb.write(3, 0x4DBD, call(0x4DBD, 10, ("call", "load")), expect=b"\x3E\x02\xCD\x02\x06\x3E\x03\xCD\xE7\x04")
    gb.write(3, 0x4D8E, call(0x4D8E, 21, ("jp", "frame")), expect=b"\xCD\x7B\x04\x21\x1C\x4E\xCD\x3A\x0D")
    # Seasons' own title comes into view at the end of the intro: straight on to ours
    gb.write(3, 0x5241, b"\xC3\x03\x4D", expect=b"\xCD\xC1\x02")


def _elsewhere():
    """The two ways in, with a look at the setting before each."""
    return "".join(f"""
{name}_first:
    ld a,({options.LOOK})
    or a
    jp z,{name}
    ld e,{NES_BANK}
    ld hl,{CODE + 3 * i}
    jp $008A
""" for i, name in enumerate(("load", "frame")))


def write(gb, nes, bank, picture, falls, still, looks, sky, gold, glow, before="",
          art=None, dusk=(), water=None):
    """A title: its picture, where the water comes down and how wide, sprites that stay
    (y, x, tile, palette), the sprites' colours, and which colour goes through `glow`. `art`
    has the pictures of the sprites that stay. `dusk` is what becomes of the colours when
    nobody comes: pairs of the frames that are left and what each colour then is; with it
    the picture comes from black and goes to black. `water` is what falling() found; without
    it the water is one square that rolls down behind the NES's waves."""
    left, top, _ = falls
    order = *LIP, BODY, FOOT
    tiles, numbers, attrs, palettes = pack(
        picture, ((left, top), (left + 1, top), (left, top + 1), (left, H - 1)) if water else ())
    tip, blade, hilt = sword(nes)
    waves = [b"".join(nes.sprite(n + 8 * shape) for n in (0xB2, 0xB4, 0xB6, 0xB8)) for shape in range(3)]
    crests = [b"".join(nes.sprite(n + 8 * frame) for n in (0xA2, 0xA4, 0xA6, 0xA8)) for frame in range(2)]
    art = art or tip + blade + hilt
    objects = art + b"".join([] if water else waves + crests)
    first_wave = len(art) // 16
    first_crest = first_wave + 24

    # The water is redrawn in place: its four squares, or one that is a line lower each time
    n, a = numbers[top * W + left], attrs[top * W + left]
    pal = palettes[a & 7]
    if water:
        flow = b"".join(_tile([[pal.index(WATER[d]) for d in row] for row in now[i]])
                        for now in water for i in order)
    else:
        lines = [[pal.index(c) for c in r[8 * left:8 * left + 8]] for r in picture.dots[8 * top:8 * top + 8]]
        flow = b"".join(_tile(lines[-step % 8:] + lines[:-step % 8]) for step in range(8))
    water_at = (0x8000 if n & 0x80 else 0x9000) + 16 * n | a >> 3

    still = bytes([len(still)]) + b"".join(bytes([y + 16, x + 8, tile, look]) for y, x, tile, look in still)
    glowing = [ENGINE["palettes"] + 8 * i + 2 * p.index(gold) for i, p in enumerate(palettes) if gold in p]

    def all_colors(now=lambda c: c):
        data = b"".join(_word(now(c)) for p in palettes for c in (p + [BLACK] * 4)[:4]).ljust(64, b"\0")
        return (data + b"".join(_word(now(c)) for look in looks for c in (sky, *look))).ljust(128, b"\0")

    blocks, at = {}, DATA
    for name, data in dict(flow=flow, colors=all_colors(), still=still,
                           dusk=b"".join(all_colors(become.get) for _, become in dusk),
                           glow=b"".join(_word(c) for c in glow),
                           map0=_rows(numbers), map1=_rows(attrs), objects=objects,
                           tiles0=b"".join(tiles[:256]), tiles1=b"".join(tiles[256:])).items():
        gb.write_new(bank, at, data)
        blocks[name], blocks["n_" + name] = at, len(data)
        at += len(data) + 15 & ~15
    ways_in = "jp load_first\n jp frame_first\n" if before else "jp load\n jp frame\n"
    waves_shown = -(-(8 * H + 16 - (8 * falls[1] + 11)) // 16)
    if not water and still[0] + 4 + 4 * waves_shown > 40:
        raise ValueError("the title has more than 40 sprites")
    code, _ = assemble(ways_in + before + _code(glowing, len(tiles) > 256, [left for left, _ in dusk], water), CODE, dict(
        ENGINE, **(FROM_BLACK if dusk else {}), **blocks, water=water_at, falls_x=8 * falls[0] + 8, wave_y=8 * falls[1] + 16 - 5,
        crest_y=8 * falls[1], first_wave=first_wave, first_crest=first_crest,
        flow_page=blocks["flow"] >> 8, glow_page=blocks["glow"] >> 8, glow_low=blocks["glow"] & 0xFF,
        own_bank=bank, oam_tail=0x9D))
    if CODE + len(code) > DATA:
        raise ValueError("the title's code is too long")
    gb.write_new(bank, CODE, code)


def _tile(rows):
    return b"".join(bytes(sum((c >> plane & 1) << 7 - x for x, c in enumerate(row)) for plane in (0, 1))
                    for row in rows)


def _rows(numbers):
    return b"".join(bytes(numbers[i:i + W]).ljust(32, b"\0") for i in range(0, W * H, W))


def _word(color):
    r, g, b = color
    return (r | g << 5 | b << 10).to_bytes(2, "little")


def _dusk(times):
    """Night falls in the last frames before the title goes: a new set of colours at each
    of `times`. The glow rests meanwhile."""
    return """
    ld a,(intro)
    dec a
    jr z,waiting
    dec a
    ret nz
    ld a,(fading)           ; on its way out: it is dark, so stay with black
    dec a
    ret nz
    ld a,3
    ld (fading),a
    ret
waiting:
    ld hl,left
    ld a,(hl+)
    ld d,(hl)
    ld e,a
""" + "".join(f"""
    ld hl,{0x10000 - left}
    add hl,de
    ld a,h
    or l
    ld hl,dusk+{128 * i}
    jp z,falls""" for i, left in enumerate(times)) + f"""
    ld hl,{0x10000 - times[0]}
    add hl,de
    jr c,lit
    ret
falls:
    ld a,2
    ld ($FF70),a
    ld de,palettes
    ld bc,128
    call copy
    xor a
    ld ($FF70),a
    dec a
    ld (dirty),a
    ld (dirty+1),a
    ret
lit:
"""


# The foam where the water comes over the edge, and four waves that roll down
WAVES = """
    ld hl,$FF00+oam_tail
    ld l,(hl)
    ld h,$CB

    ld a,(clock)
    and 8
    add a,first_crest
    ld c,a
    ld b,crest_y
    call row

    ld d,4                  ; 16 dots apart
wave:
    ld a,d
    swap a
    ld b,a
    ld a,(clock)
    add a,b
    and 63
    cp 160-wave_y           ; below the screen: there is no room for more sprites
    jr nc,next
    ld c,first_wave         ; they grow on their way
    cp 7
    jr c,grown
    ld c,first_wave+8
    cp 16
    jr c,grown
    ld c,first_wave+16
grown:
    add a,wave_y
    ld b,a
    call row
next:
    dec d
    jr nz,wave

    ld a,(clock)
    rrca
    jr c,glows
    and 7
    swap a                  ; flow is at the start of a page
    ld bc,own_bank
"""
FALLING_CODE = """
    ld a,(clock)
    and 7
    jr nz,glows
    ld a,(clock)
    and 24
    add a,a
    add a,a
    add a,a                 ; flow is at the start of a page
    ld bc,$0300+own_bank    ; four tiles
"""
ROW = """
row:                        ; four sprites side by side: b = y, c = first tile
    ld e,falls_x
each:
    ld (hl),b
    inc l
    ld (hl),e
    inc l
    ld (hl),c
    inc l
    ld (hl),0
    inc l
    inc c
    inc c
    ld a,e
    add a,8
    ld e,a
    cp falls_x+32
    jr nz,each
    ret
"""


def _code(glowing, second_bank, dusk, water):
    copies = [("objects", 0x8000, 0), ("tiles0", 0x8800, 0), ("map0", 0x9800, 0), ("map1", 0x9800, 1)]
    if second_bank:                         # to copy nothing would copy 64 KiB
        copies.append(("tiles1", 0x8800, 1))
    return "load:\n" + "".join(f"""
    ld a,{vram}
    ld ($FF4F),a
    ld hl,{name}
    ld de,{to}
    ld bc,n_{name}
    call copy
    """ for name, to, vram in copies) + """
    xor a
    ld ($FF4F),a
    ld a,2
    ld ($FF70),a
    ld hl,colors
    ld de,palettes
    ld bc,128
    call copy
    xor a
    ld ($FF70),a
    dec a
    ld (dirty),a
    ld (dirty+1),a
    jp fade_in

frame:
    call clear_oam
    ld hl,still
    call sprites
""" + (FALLING_CODE if water else WAVES) + """
    ld l,a
    ld h,flow_page
    ld de,water
    call dma

glows:
""" + (_dusk(dusk) if dusk else "") + """
    ld a,(fading)
    or a
    ret nz
    ld a,(clock)
    and 7
    ret nz
    ld a,(clock)
    rrca
    rrca
    and 14
    add a,glow_low
    ld l,a
    ld h,glow_page
    ld c,(hl)
    inc hl
    ld b,(hl)
    ld a,2
    ld ($FF70),a
""" + "".join(f"""
    ld hl,{at}
    ld (hl),c
    inc hl
    ld (hl),b""" for at in glowing) + f"""
    xor a
    ld ($FF70),a
    ld a,(dirty)
    or {sum({1 << (at - ENGINE["palettes"]) // 8 for at in glowing})}
    ld (dirty),a
""" + ("""
    ld a,$FF                ; all of them: a fade from black ends a step too early
    ld (dirty),a
    ld (dirty+1),a
""" if dusk else "") + """
    ret
""" + ("" if water else ROW)
