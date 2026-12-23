"""The title, the story before it and the end in the NES look.

The title is the NES's own screen, taken from the user's ROM square by square with some
left out: it is 32 squares wide and 30 high there, 20 by 18 here. The frame loses the empty
columns inside it and a row, the cliffs at the sides fall away. The story has the frame of
vines the NES puts around the words that come after it.

The credits stand between walls of brick, as on the NES. Their letters are sprites and the
walls the background, which both move up. The NES has no picture for "The End"; here it is
the same walls all around and the Triforce.

What moves, and the words, are the work of title.py and story.py; only the pictures and
colours are others.
"""
from . import ending, story, title
from .items import nes_tile
from .nescolors import rgb555
from .nestiles import dots, tile
from .title import BLACK, H, W, NesTitle, Picture

BLANK = 0x24
FRAME_COLUMNS = [5, *range(7, 25), 26]     # of the NES's screen
FRAME_ROWS = [5, *range(7, 17)]
LOW_COLUMNS = range(6, 26)
COPYRIGHT, START, ROCKS = 17, 20, range(22, 26)
COPYRIGHT_LEFT, COPYRIGHT_AT = 13, 5       # its first letter there and here
FALLS_LEFT, FALLS_TOP, FALLS_WIDTH = 10, 23, 4
# How the NES's own program has its colours and sprites; found by how they begin.
COLOURS = bytes([0x3F, 0x00, 0x20, 0x36, 0x0F])
SPRITES, SPRITE_COUNT = bytes([0x77, 0xCA, 0xC2, 0xD0]), 28
GLOW = bytes([0x27, 0x37, 0x37])
DELAYS, NIGHT = bytes([8, 8, 6, 5, 4]), 14    # there are 16 sets of colours before them
LEAF = 1                                   # the leaves' colours among the sprites'
WATER = 0xA0                               # sprites that move are not part of the picture
SIDE, OTHER_SIDE, ALONG, OTHER_ALONG, CORNER = 0xE2, 0xE3, 0xE4, 0xE5, 0xE6
BRICK, OWNER, TRIFORCE = 0xFA, 0xFC, 0x6E  # tiles; the second is the sign for a copyright
WALLS, THE_END = (0x0F, 0x30, 0x00, 0x12), "THE END"
CREDITS, CREDITS_COLOURS, END, END_COLOURS = 0x95, 0xA0, 0x98, 0xA9      # Seasons' headers for them
VINES, WORDS = (0x0F, 0x29, 0x1A, 0x09), (0x0F, 0x0F, 0x0F, 0x30)


def _find(rom, start, size, before=0):
    bank = rom.read(2, 0x8000, 0x4000)
    at = bank.index(start) - before
    return bank[at:at + size]


def compose(nes, rom):
    """The picture, and the row its water begins in."""
    rows = [_find(rom, COLOURS, 35)[3:][4 * i:4 * i + 4] for i in range(8)]
    colours = [[rgb555(c) for c in row] for row in rows]
    p = Picture()
    p.dots = [[colours[0][0]] * (8 * W) for _ in range(8 * H)]

    def square(x, y, column, row):
        n = nes.map[row * 32 + column]
        pair = nes.map[0x3C0 + row // 4 * 8 + column // 4] >> (column // 2 % 2 * 2 + row // 2 % 2 * 4) & 3
        for dy, line in enumerate(nes.tile(n)):
            p.dots[8 * y + dy][8 * x:8 * x + 8] = [colours[pair][d] for d in line]
    for y, row in enumerate(FRAME_ROWS):
        for x, column in enumerate(FRAME_COLUMNS):
            square(x, y, column, row)
    y = len(FRAME_ROWS)
    for i in range(14):
        square(COPYRIGHT_AT + i, y, COPYRIGHT_LEFT + i, COPYRIGHT)
    for x, column in enumerate(LOW_COLUMNS):
        empty = nes.map[START * 32 + column] == BLANK
        square(x, y + 2, column, START + empty)          # the tip of a rock is beside the words
        for i, row in enumerate(ROCKS):
            square(x, y + 3 + i, column, row)
    return p, colours, y + 3 + FALLS_TOP - ROCKS[0]


def _leaves(nes, rom):
    """The vines' corners and loose leaves, some of them before the letters: sprites, as on
    the NES. Their pictures, and (y, x, tile, look) of each."""
    data = _find(rom, SPRITES, 4 * SPRITE_COUNT)
    art, out = {}, []
    for y, n, how, x in zip(*(data[i::4] for i in range(4))):
        if n == WATER:
            continue
        y += 1
        x -= 40 if x < 56 else 56 if x >= 200 else 48     # as the columns and rows moved
        y -= 40 if y < 48 else 48
        at = art.setdefault(n, 2 * len(art))
        out.append((y, x, at, LEAF | how >> 1 & 0x60))    # the NES flips one bit higher
    return b"".join(nes.sprite(n) for n in art), out


def _dusk(rom):
    """How night falls when nobody comes: (frames left, what each colour becomes)."""
    waits = _find(rom, DELAYS, NIGHT)
    sets = _find(rom, DELAYS, 32 * 16, before=32 * 16)
    first = sets[:32]
    out = []
    for i in range(NIGHT):
        now = sets[32 * i:32 * i + 32]
        become = {rgb555(a): rgb555(b) for a, b in zip(first, now)}
        become[BLACK] = rgb555(now[first.index(0x0F)])
        out.append((sum(waits[i:]), become))
    return out


def _title(gb, rom):
    nes = NesTitle(rom)
    picture, colours, top = compose(nes, rom)
    glow = [rgb555(c) for c in _find(rom, GLOW, 8)]
    art, leaves = _leaves(nes, rom)
    looks = colours[7][1:], colours[6][1:]
    title.write(gb, nes, title.NES_BANK, picture, (FALLS_LEFT - LOW_COLUMNS[0], top, FALLS_WIDTH), leaves,
                looks, colours[0][0], glow[0], glow, art=art, dusk=_dusk(rom))


# A fade from black ends a step too early, so all colours are sent once more
SETTLE = """
    ld a,(hl)
    or a
    jr nz,settled
    dec a
    ldh ($A4),a
settled:"""


def _story(gb, rom):
    nes = NesTitle(rom)
    black = bytes(16)

    def vine(n):
        return tile(nes.tile(n))
    rows = [vine(SIDE + y % 2) + black * (W - 2) + vine(OTHER_SIDE - y % 2) for y in range(story.SKY)]
    edge = b"".join(vine(CORNER if x in (0, W - 1) else ALONG + (x + 1) % 2) for x in range(W))
    rows += [edge, black * W]
    border, nothing = story.SKY, story.SKY + 1
    order = [nothing, border, *range(story.SKY), border, nothing]
    split = story.SKY - story.HILLS
    attrs = [(8 if y >= split else 0) | (y == border or x in (0, W - 1)) for y in order for x in range(W)]
    colours = b"".join(title._word(rgb555(c)) for row in (WORDS, VINES) for c in row)
    free = b"\xFF" * 256 * story.HILLS
    story.write(gb, rom, story.NES_BANK, rows, order, attrs, free, colours.ljust(64, b"\0"),
                fade_in=0x31A9, fade_out=0x3198, begun=SETTLE)  # from black and to black


def _credits(look, rom):
    """Letters for the names, and the brick walls beside them."""
    t = look.menu_tiles
    letters = bytearray(0x800)
    for c in ending.LETTERS + ending.MORE:
        shape = t.take(OWNER, (0, 1, 1, 1)) if c == "\xA9" else t.letter(c, 1, 0)
        at = 16 * ending._tile(c)
        letters[at:at + 32] = bytes(8) + shape + bytes(8)
    numbers = bytes([1, *[0] * (W - 2), 1]).ljust(32, b"\0") * 32      # 0 is black, 1 a brick
    look.header("gfx", [(0x8000, 0, bytes(letters)), (0x9000, 0, bytes(16) + t.common[BRICK]),
                        (0x9800, 0, numbers), (0x9800, 1, bytes(1024))], CREDITS)
    look.palettes({0: WALLS}, CREDITS_COLOURS)
    look.palettes({0: (0x0F, 0x30, 0x30, 0x30), 1: (0x0F, 0x16, 0x16, 0x16)}, CREDITS_COLOURS, sprites=True)


def _the_end(look, rom):
    t = look.menu_tiles
    half = dots(nes_tile(rom, TRIFORCE))
    whole = [row + row[::-1] for row in half]
    tiles = [bytes(16), t.common[BRICK]] + [
        tile([row[x:x + 8] for row in whole[y:y + 8]]) for y in (0, 8) for x in (0, 8)]
    numbers = [[1 if x in (0, W - 1) or y in (0, H - 1) else 0 for x in range(W)] for y in range(H)]
    attrs = [[0] * W for _ in range(H)]
    for i in range(4):
        y, x = 6 + i // 2, W // 2 - 1 + i % 2
        numbers[y][x], attrs[y][x] = 2 + i, 1
    for i, c in enumerate(THE_END):
        if c != " ":
            tiles.append(t.letter(c, 1, 0))
            numbers[10][(W - len(THE_END)) // 2 + i] = len(tiles) - 1
    maps = [b"".join(bytes(row).ljust(32, b"\0") for row in rows) for rows in (numbers, attrs)]
    look.header("gfx", [(0x9000, 0, b"".join(tiles)), (0x9800, 0, maps[0]), (0x9800, 1, maps[1])], END)
    look.palettes({0: WALLS, 1: (0x0F, 0x16, 0x27, 0x30)}, END_COLOURS)


def install(look, rom):
    _title(look.gb, rom)
    _story(look.gb, rom)
    _credits(look, rom)
    _the_end(look, rom)
