"""Every NES item and the Seasons treasure that stands in for it.

`ITEMS` is the one table to use for anything that hands out, sells or asks for an
item. The rest of this file installs what the table promises: pictures, names,
pick-up lines, treasure objects, and what each item does.

A treasure object is spawned as interaction $60 with `treasure` and `subid`; ours
lie still, are held up when touched and set the room's "item taken" flag ($20).
Code that gives an item directly calls the game's giveTreasure with a = treasure
and c = param. Whether Link has it: checkTreasureObtained with a = treasure.

What happens out on the map (secrets, the raft, the ladder, the whirlwind) is in
secrets.py.
"""
import re
from typing import NamedTuple

from . import bossart, bosses, finish
from .art import decompress
from .asm import assemble
from .drawings import drawing
from .sprites import from_nes, oracle_tiles


class Item(NamedTuple):
    name: str
    treasure: int
    param: int          # giveTreasure's c: a level, an amount in BCD, ...
    subid: int          # of our treasure object
    picture: int        # subid of interaction $60 that shows it
    grab: int           # held up in 1 one hand or 2 both hands; 0 not at all
    line: str = ""      # what it is for, said when it is picked up


SHIELD, BOMBS, SWORD, BOOMERANG, ROD, FLUTE = 0x01, 0x03, 0x05, 0x06, 0x07, 0x0E
BOW, BRACELET, CANDLE, EMBERS, RUPEES = 0x13, 0x16, 0x19, 0x20, 0x28
HEARTS, HEART_CONTAINER, POTION, SMALL_KEY = 0x29, 0x2A, 0x2F, 0x30
COMPASS, MAP, TRIFORCE_PIECE = 0x32, 0x33, 0x40
# These belonged to Seasons' own quest. Each is one flag, saved with the file.
MAGIC_KEY, RAFT, BOOK, LADDER, LETTER = 0x44, 0x4B, 0x4C, 0x4E, 0x54
BAIT = 0x04                         # below $20, so that it can be put on a button
BLUE_RING, RED_RING, ARROWS, SILVER_ARROWS = 0x50, 0x51, 0x53, 0x4F
TRIFORCE_OF_POWER = 0x52
SECOND_DOSE = 0x4D                  # comes with a red potion; using it leaves a blue one

OURS = 0x20                         # our objects have this plus the NES number as subid


def _items():
    def item(n, name, treasure, param, picture, grab, line=""):
        out[n] = Item(name, treasure, param, OURS + n, picture, grab, line)
    out = {}
    item(0x00, "4 Bombs", BOMBS, 0x04, 0x05, 2)
    item(0x01, "Wooden Sword", SWORD, 1, 0x10, 1)
    item(0x02, "White Sword", SWORD, 2, 0x11, 1, "It is twice as sharp!")
    item(0x03, "Magical Sword", SWORD, 3, 0x12, 1, "No blade is stronger!")
    item(0x04, "Bait", BAIT, 0, 0x76, 2, "Some monsters love it.")
    item(0x05, "Recorder", FLUTE, 0, 0x52, 2, "Its tune calls up the wind.")
    item(0x06, "Blue Candle", CANDLE, 1, 0x48, 2, "It lights once on every screen.")
    item(0x07, "Red Candle", CANDLE, 2, 0x49, 2, "It lights as often as you like.")
    item(0x08, "Arrows", ARROWS, 0, 0x4B, 2, "Each shot costs a Rupee.")
    item(0x09, "Silver Arrows", SILVER_ARROWS, 0, 0x4C, 2, "They pierce any evil!")
    item(0x0A, "Bow", BOW, 1, 0x4A, 2, "It needs Arrows, and a Rupee a shot.")
    item(0x0B, "Magical Key", MAGIC_KEY, 0, 0x46, 2, "It fits every lock!")
    item(0x0C, "Raft", RAFT, 0, 0x4D, 2, "Set sail from a dock.")
    item(0x0D, "Stepladder", LADDER, 0, 0x4E, 2, "It spans narrow water.")
    item(0x0E, "Triforce of\x01Power", TRIFORCE_OF_POWER, 0, 0x6B, 2)  # see ending.py
    item(0x0F, "5 Rupees", RUPEES, 0x03, 0x29, 0)
    item(0x10, "Magical Rod", ROD, 0, 0x1E, 1, "Swing it to cast a beam.")
    item(0x11, "Book of Magic", BOOK, 0, 0x70, 2, "It sets the Rod's beam on fire.")
    item(0x12, "Blue Ring", BLUE_RING, 0, 0x4F, 1, "It halves the harm you take.")
    item(0x13, "Red Ring", RED_RING, 0, 0x50, 1, "It takes away most harm!")
    item(0x14, "Power Bracelet", BRACELET, 0, 0x19, 2, "Now you can push heavy rocks.")
    item(0x15, "Letter", LETTER, 0, 0x26, 2, "Show it to the old woman.")
    item(0x16, "Compass", COMPASS, 0, 0x41, 2)
    item(0x17, "Map", MAP, 0, 0x40, 2)
    item(0x18, "Rupee", RUPEES, 0x01, 0x28, 0)
    item(0x19, "Key", SMALL_KEY, 1, 0x42, 0, "It opens one lock, wherever it is.")
    item(0x1A, "Heart Container", HEART_CONTAINER, 0x04, 0x3B, 2)
    item(0x1B, "Triforce Piece", TRIFORCE_PIECE, 0, 0x51, 2)       # param: piece 0-7
    item(0x1C, "Magical Shield", SHIELD, 2, 0x14, 2, "It stops magic, too.")
    item(0x1D, "Boomerang", BOOMERANG, 1, 0x1C, 2)
    item(0x1E, "Magical Boomerang", BOOMERANG, 2, 0x1D, 2)
    item(0x1F, "Blue Potion", POTION, 0, 0x6D, 2, "It saves you once.")
    item(0x20, "Red Potion", SECOND_DOSE, 0, 0x6C, 2, "It saves you twice.")
    return out


ITEMS = _items()

# --- pictures -----------------------------------------------------------------

# What Seasons has no picture of keeps its shape from the NES, read from that ROM, with
# the outline and shading of the game's own icons.
GREEN, BLUE, RED, ORANGE, STEEL, GOLD = range(6)            # the game's palettes


class Art(NamedTuple):
    """Where a picture comes from, and how it is changed to fit in."""
    slot: int               # 8x16 slot on the third sheet of icons, which has nothing that
                            # this game needs; negative ones are on the second
    source: str             # "nes": sprite tiles by number; "seasons": bank, address, length;
    where: tuple            # "drawn": a name in drawings.py; "ages": sheet, first sprite, how
                            # many; "awakening": bank, address, length, MD5
    change: tuple = ()      # NES: a Finish; Seasons: the new number of each of the four colours
    mirrored: bool = False  # the right half is the left one turned over, as on the NES


# This is the one place to change to show something else.
SHEET = 0x61
ICONS = {"candle": Art(3, "nes", (0x26,), finish.CANDLE),
         "bow": Art(4, "nes", (0x2A,), finish.BOW),
         "arrow": Art(5, "nes", (0x28,), finish.ARROW),
         "arrow across": Art(6, "nes", (0x86, 0x88), finish.ARROW_ACROSS),
         "raft": Art(8, "nes", (0x6C,), finish.RAFT, True),
         "ladder": Art(10, "nes", (0x76,), finish.LADDER, True),
         "triforce": Art(12, "seasons", (0x69, 0x7FA4, 0x40), (0, 3, 1, 1)),
         "recorder": Art(0, "drawn", ("recorder",))}
# What the user's other Game Boy games have better pictures of than Seasons.
SAME, SWAPPED = (0, 1, 2, 3), (0, 2, 3, 1)
BORROWED = {"book": Art(1, "ages", (0x7A, 11, 2), SAME),
            "bait": Art(14, "ages", (0x82, 2, 2), SAME),
            "rod": Art(-8, "awakening", (0x2C, 0x48C0, 0x20, "a7852a1621210bd6cd9a4dedabcd0100"), SWAPPED),
            "letter": Art(-10, "awakening", (0x2C, 0x45C0, 0x40, "7c035e5d6c905f132ce4ff03d76690b4"),
                          SWAPPED)}
# Seasons' own bait is a fish, at the end of this sheet. It goes to the same slot, because
# the status bar only shows what is on the sheets of icons.
FISH = (0x68, 0x48FA, 0x160)
AGES_GFX = 0x5A8A                   # bank $3F of Ages: where each object sheet is
TREASURES = {"book": BOOK, "bait": BAIT, "rod": ROD, "letter": LETTER}
# The rod in Link's hand: upright, and lying in two halves with its head to the right.
ROD_SWUNG = (0x2C, 0x4040, 0x60, "1ed6116c9c8005b99e23cb4d1972ff0a")
WIDE = ("raft", "ladder", "triforce", "book", "bait", "letter")
# A Finish needs one of the palettes whose colour 1 is black: GREEN to ORANGE.
PALETTES = {"blue candle": BLUE, "red candle": RED, "bow": ORANGE, "arrow": RED,
            "silver arrow": BLUE, "raft": ORANGE, "ladder": ORANGE, "triforce": GOLD, "recorder": ORANGE,
            "book": RED, "bait": GOLD, "rod": RED, "letter": ORANGE}
ONE, TWO = 0, 3                     # animations: 8 or 16 pixels wide


def nes_tile(nes, number):
    """An 8x16 sprite that the NES always has in memory. The later ones come with the
    title screen and stay."""
    first, bank, table = (0, 2, 0x8000) if number < 0x70 else (0x70, 1, 0x8D3B)
    return from_nes(nes.read(bank, nes.word(bank, table) + 16 * (number - first), 32))


def art(gb, nes, name):
    """8x16 tiles, left to right, as sprite graphics. For borrowed pictures, `gb` is the
    other game."""
    _, source, where, change, mirrored = ICONS.get(name) or BORROWED[name]
    if source == "ages":
        sheet, first, count = where
        return recoloured(oracle_tiles(gb, AGES_GFX + 3 * sheet)[32 * first:32 * (first + count)], change)
    if source == "awakening":
        return recoloured(gb.read(*where[:3]), change)
    if source == "seasons":
        return recoloured(decompress(gb, *where), change)
    if source == "drawn":
        return finish.tiles(drawing(*where))
    rows = finish.dots(b"".join(nes_tile(nes, n) for n in where))
    if mirrored:
        rows = [row + row[::-1] for row in rows]
    return finish.tiles(finish.finish(rows, change))


def recoloured(tiles, colours):
    out = bytearray()
    for low, high in zip(tiles[::2], tiles[1::2]):
        dots = [colours[(low >> b & 1) | (high >> b & 1) << 1] for b in range(8)]
        out += bytes(sum((d >> plane & 1) << b for b, d in enumerate(dots)) for plane in (0, 1))
    return bytes(out)


def _borrow(ages, awakening):
    """The pictures to take from other games, given the paths of their ROMs or None."""
    games = {}
    if ages:
        games["ages"] = bossart.ages_rom(ages)
    if awakening:
        games["awakening"] = bossart.awakening_rom(
            awakening, ROD_SWUNG, *(a.where for a in BORROWED.values() if a.source == "awakening"))
    return {name: games[a.source] for name, a in BORROWED.items() if a.source in games}


def _pictures(gb, nes, borrowed):
    for name, picture in ICONS.items():
        gb.write(0x1B, 0x7A20 + 32 * picture.slot, art(gb, nes, name))
    gb.write(0x1B, 0x7A20 + 32 * BORROWED["bait"].slot, decompress(gb, *FISH)[-0x40:])

    def look(n, sheet, tile, palette, width, free=True):
        gb.write(0x3F, 0x66DC + 3 * n, bytes([sheet, tile, palette << 4 | width]),
                 expect=b"\0\0\0" if free else None)

    def ours(n, name, palette, width):
        slot = (ICONS.get(name) or BORROWED[name]).slot
        look(n, SHEET + slot // 16, 2 * (slot % 16), palette, width, name not in BORROWED)
    ours(0x48, "candle", PALETTES["blue candle"], ONE)
    ours(0x49, "candle", PALETTES["red candle"], ONE)
    ours(0x4A, "bow", PALETTES["bow"], ONE)
    ours(0x4B, "arrow", PALETTES["arrow"], ONE)
    ours(0x4C, "arrow", PALETTES["silver arrow"], ONE)
    ours(0x4D, "raft", PALETTES["raft"], TWO)
    ours(0x4E, "ladder", PALETTES["ladder"], TWO)
    look(0x4F, 0x5D, 0x08, BLUE, ONE)
    look(0x50, 0x5D, 0x08, RED, ONE)
    ours(0x51, "triforce", PALETTES["triforce"], TWO)
    ours(0x52, "recorder", PALETTES["recorder"], ONE)
    look(0x6C, 0x5D, 0x00, RED, TWO)
    look(0x6D, 0x5D, 0x00, BLUE, TWO)
    usual_rod = gb.read(0x1B, 0x7A20 + 32 * BORROWED["rod"].slot, 32)   # held upright, it looks the same
    for name, game in borrowed.items():
        gb.write(0x1B, 0x7A20 + 32 * BORROWED[name].slot, art(game, nes, name))
        number = next(i.picture for i in ITEMS.values() if i.treasure == TREASURES[name])
        ours(number, name, PALETTES[name], TWO if name in WIDE else ONE)
    if "rod" in borrowed:
        up, left, right = (recoloured(borrowed["rod"].read(ROD_SWUNG[0], ROD_SWUNG[1] + 32 * i, 32),
                                      (0, 1, 3, 2)) for i in range(3))
        # Seasons' lies with its head to the left
        lying = finish.dots(left + right)
        if gb.read(0x1A, 0x6F80, 32) != usual_rod:
            raise ValueError("the rod in Link's hand is not where it was expected")
        gb.write(0x1A, 0x6F40, finish.tiles([row[::-1] for row in lying]) + up)


# --- words --------------------------------------------------------------------

TEXTS, TEXT_BASE = 0x71C00, 0x73382           # file offsets
PICKED_UP, NAMES = 0x00, 0x09                 # text groups
# Lines about things this game does not have. Their space and numbers are reused.
UNUSED = {PICKED_UP: [*range(0x0A, 0x16), 0x17, 0x24, 0x25, *range(0x27, 0x35), *range(0x36, 0x45),
                      *range(0x46, 0x4C), *range(0x4E, 0x5A), *range(0x66, 0x6D), 0x6E, 0x6F, 0x71],
          NAMES: [*range(0x01, 0x15), 0x16, 0x17, 0x18, 0x1B, *range(0x1D, 0x20), 0x28, 0x29, 0x2A,
                  0x2C, *range(0x2F, 0x32), *range(0x32, 0x3C), 0x3E, 0x3F, 0x42, *range(0x44, 0x51)]}


class Words:
    """Replaces lines of the game's text, in the space of others."""

    def __init__(self, gb):
        self.data, self.free = gb.data, dict(UNUSED)
        starts = sorted({self._at(self._entry(g, i)) for g in range(0x2C - 4)
                         for i in range((self._table(g + 1) - self._table(g)) // 2)})
        after = dict(zip(starts, starts[1:]))
        self.numbers = {g: list(n) for g, n in UNUSED.items()}
        kept = {self._at(self._entry(g, i)) for g in UNUSED
                for i in range((self._table(g + 1) - self._table(g)) // 2) if i not in UNUSED[g]}
        self.space = []
        for a in sorted({self._at(self._entry(g, i)) for g in UNUSED for i in UNUSED[g]} - kept):
            if self.space and self.space[-1][1] == a:
                self.space[-1][1] = after[a]
            else:
                self.space.append([a, after[a]])

    def _word(self, o):
        return int.from_bytes(self.data[o:o + 2], "little")

    def _table(self, group):
        return TEXTS + self._word(TEXTS + 2 * (group + 4))

    def _entry(self, group, n):
        return self._table(group) + 2 * n

    def _at(self, entry):
        return TEXT_BASE + self._word(entry)

    def add(self, group, text, number=None):
        data = fitted(text).encode("latin-1") + b"\0"
        for room in self.space:
            if room[1] - room[0] >= len(data):
                break
        else:
            raise ValueError("no space for the items' words")
        n = self.numbers[group].pop(0) if number is None else number
        self.data[room[0]:room[0] + len(data)] = data
        self.data[self._entry(group, n):self._entry(group, n) + 2] = \
            (room[0] - TEXT_BASE).to_bytes(2, "little")
        room[0] += len(data)
        return n


def fitted(text):
    """The text (codes as the game has them), or an error if the box would cut a line."""
    for row in re.sub("[\x09\x0C].", "", text, flags=re.S).split("\x01"):
        if len(row) > 16:
            raise ValueError(f"too wide for a text box: {row!r}")
    return text


def wrap(words, first=""):
    """Lines of at most 16 letters."""
    rows = [first] if first else []
    for w in words.split():
        if rows and rows[-1] is not first and len(rows[-1]) + 1 + len(w) <= 16:
            rows[-1] += " " + w
        else:
            rows.append(w)
    return "\x01".join(rows)


# Lines of the game that suit an item as they are.
OWN_LINES = {0x01: 0x1C, 0x0F: 0x02, 0x16: 0x19, 0x17: 0x18, 0x18: 0x01,
             0x1A: 0x16, 0x1D: 0x22, 0x1E: 0x23}


def _objects(gb, words):
    """A treasure object for each item, reached through any treasure's subid $20 up."""
    table = bytearray()
    for n in range(max(ITEMS) + 1):
        i = ITEMS.get(n)
        if not i:
            table += b"\0\0\xFF\0"
            continue
        text = OWN_LINES.get(n)
        if text is None:
            what = f"\x09\x01{i.name}\x09\x00!"
            got = "You got " + ("" if i.name[0].isdigit() or i.name.endswith("s") else "the")
            text = words.add(PICKED_UP, got.strip() + "\x01" + what +
                             ("\x01" + wrap(i.line) if i.line else ""))
        table += bytes([i.grab | 8, i.param, text, i.picture])
    at = 0x7E00
    code, _ = assemble(f"""
        ld h,d                  ; from the loader: which treasure, and which object
        ld l,$43
        ld a,(hl)
        sub {OURS}
        jr c,theirs
        pop bc
        ld hl,table
        call $01C3              ; multiplyABy4
        add hl,bc
        jp $4659                ; read the entry
    theirs:
        ld a,(de)
        ld hl,$5129             ; treasureObjectData
        ret
    table:""", at)
    gb.write_free(0x15, at, code + table)
    # The first sword keeps the object it had, lying still now.
    sword = gb.read(0x15, 0x5129 + 4 * SWORD, 3)
    gb.write(0x15, int.from_bytes(sword[1:], "little"), b"\x09\x01\x1C\x10")
    gb.write(0x15, 0x4645, b"\xCD" + at.to_bytes(2, "little"), expect=b"\x21\x29\x51")


# --- what it does when given, and in the menu -----------------------------------

GETITEM = 0x4C                       # sound
SUBSCREEN = [                        # (treasure, row and column) in the second menu page
    (MAGIC_KEY, 0x01), (BOOK, 0x04), (LETTER, 0x07), (POTION, 0x0A),
    (SECOND_DOSE, 0x0A),
    (RAFT, 0x31), (LADDER, 0x34), (ARROWS, 0x37), (SILVER_ARROWS, 0x37),
    (BLUE_RING, 0x3A), (RED_RING, 0x3A),
]


def _menu(gb, words, borrowed):
    def behaviour(treasure, variable, mode, sound=GETITEM):
        gb.write(0x3F, 0x6C2B + 3 * treasure, bytes([variable, mode, sound]))
    behaviour(CANDLE, 0xAE, 8)       # the better of two candles, whichever comes first
    behaviour(ROD, 0, 0)
    behaviour(FLUTE, 0, 0)
    for t in (MAGIC_KEY, BAIT, RAFT, BOOK, LADDER, LETTER, BLUE_RING, RED_RING, ARROWS,
              SILVER_ARROWS, SECOND_DOSE, POTION, TRIFORCE_OF_POWER):
        behaviour(t, 0, 0)
    # What else comes with an item: the red potion's first dose. Nothing is taken away.
    gb.write(0x3F, 0x4540, bytes([SECOND_DOSE, POTION, 0]), expect=b"\x49\x58\x00")
    gb.write(0x3F, 0x4544, b"\0")

    def name(title, use, number=None):
        return words.add(NAMES, title + "\x01" + wrap(use), number)

    def show(at, left, palette, right=0, right_palette=0, text=0):
        gb.write(0x3F, at, bytes([0, left, palette, right, right_palette, 0xFF, text]))

    def flag(treasure, *what):
        show(0x6DA1 + 7 * treasure, *what)

    def icon(name, palette):
        n = 0xA0 + (ICONS.get(name) or BORROWED[name]).slot
        return (n, palette, n + 1, palette) if name in WIDE else (n, palette, 0, 0)

    def maybe(name, *usual):
        return icon(name, PALETTES[name]) if name in borrowed else usual
    n = name("Candle", "It lights fires.")
    gb.write(0x3F, 0x6D63, bytes([CANDLE, 0xAE, 1]), expect=b"\x19\xBE\x01")
    gb.write(0x3F, 0x6D89, (0x7010 - 7).to_bytes(2, "little"), expect=b"\x10\x70")
    show(0x7010, *icon("candle", PALETTES["blue candle"]), n)
    show(0x7017, *icon("candle", PALETTES["red candle"]), n)
    show(0x7033, *icon("bow", PALETTES["bow"]), name("Bow", "One Rupee a shot."))
    flag(ROD, *maybe("rod", 0x98, RED, 0, 0), name("Magical Rod", "It casts a beam."))
    show(0x712F, *icon("recorder", PALETTES["recorder"]), name("Recorder", "Its tune calls up the wind."))
    flag(MAGIC_KEY, 0x39, BLUE, 0, 0, name("Magical Key", "It fits all."))
    flag(BOOK, *maybe("book", 0xC0, 0, 0xC1, 0), name("Book of Magic", "Fire for the Rod."))
    flag(LETTER, *maybe("letter", 0x26, ORANGE, 0x27, ORANGE), name("Letter", "For the old woman."))
    flag(BAIT, *icon("bait", PALETTES["bait"] if "bait" in borrowed else BLUE), name("Bait", "Fresh and tasty."))
    flag(RAFT, *icon("raft", PALETTES["raft"]), name("Raft", "Sails from docks."))
    flag(LADDER, *icon("ladder", PALETTES["ladder"]), name("Stepladder", "Spans narrow water."))
    flag(ARROWS, *icon("arrow", PALETTES["arrow"]), name("Arrows", "For the Bow."))
    flag(SILVER_ARROWS, *icon("arrow", PALETTES["silver arrow"]),
         name("Silver Arrows", "They pierce evil."))
    flag(BLUE_RING, 0x24, BLUE, 0, 0, name("Blue Ring", "Halves all harm."))
    flag(RED_RING, 0x24, RED, 0, 0, name("Red Ring", "Quarters all harm."))
    flag(POTION, 0x20, BLUE, 0x21, BLUE, name("Blue Potion", "Saves you once."))
    flag(SECOND_DOSE, 0x20, RED, 0x21, RED, name("Red Potion", "Saves you twice."))
    _last_page(gb, name("Triforce", "One piece of eight."))
    listing = b"".join(bytes([t, at, 1 + at_n]) for (t, at), at_n in
                       zip(SUBSCREEN, _slots()))
    gb.write(2, 0x5D70, (listing + b"\0").ljust(0x52, b"\0"), expect=b"\x54\x01\x00\x2E")


def _last_page(gb, piece):
    """The third page: the pieces of the Triforce and the way to save. Seasons kept its
    essences there, the season and pieces of heart, and those are gone."""
    a, b = (0xA0 + ICONS["triforce"].slot + i for i in (0, 1))
    at = 0x7F80
    code, _ = assemble(f"""
        ld a,2                  ; the cursor on the right starts at, and keeps to, "save"
        ld ($CBB9),a
        ld b,8
    each:
        push bc
        ld a,b
        dec a
        ld hl,$C6BB             ; wEssencesObtained
        call $0205              ; checkFlag
        jr z,next
        pop bc
        push bc
        ld c,b
        ld b,0
        ld hl,$5C51             ; where the first one is drawn, less one entry
        add hl,bc
        add hl,bc
        ld a,(hl+)
        ld e,a
        ld d,(hl)
        ld hl,look
        call $5CCF              ; drawTreasureDisplayDataToBg
    next:
        pop bc
        dec b
        jr nz,each
        ld hl,$D0CD             ; where pieces of heart were counted
        ld bc,$0606
        call $5CB8              ; fillRectangleInTileMapWithMenuBlock
        or 1
        ret
    look:
        db {a},{PALETTES["triforce"]},{b},{PALETTES["triforce"]},$FF""", at)
    gb.write_free(2, at, code)
    gb.write(2, 0x5C1E, b"\xCD" + at.to_bytes(2, "little"), expect=b"\xCD\xF0\x58")
    gb.write(2, 0x5C9D, bytes([piece] * 8), expect=bytes(range(1, 9)))
    gb.write(2, 0x58F0, b"\xF6\x01\xC9", expect=b"\xFA\x50\xCC")      # no season
    gb.write(2, 0x58D7, b"\x3E\x02" + bytes(8), expect=b"\x81\xE6\x03\xBB\x28\xFA")


def _slots():
    """A number per place in the menu; things that share a place share its text."""
    places = list(dict.fromkeys(at for _, at in SUBSCREEN))
    return [places.index(at) for _, at in SUBSCREEN]


# --- using them ---------------------------------------------------------------

STATE = 0xC580                       # sixteen bytes that the game leaves alone
CANDLE_USED = STATE + 2
ARROW = 0x28                         # an item object that belonged to the animal friends
ONE_RUPEE = 1                        # the game's code for the amount
PARENTS = 0x7800                     # bank 06
OBJECTS = 0x7900                     # bank 07

# The bait lies there as long as on the NES, in frames. It has to be another item object
# than $04, which the engine takes for something in Link's hand.
BAIT_OBJECT, BAIT_TIME, SCENT = 0x14, 3 * 255, 0xCCF0
KEESE = 0x7F80                      # bank 0D

PARENT_CODE = f"""
candle:
    ld e,$04
    ld a,(de)
    or a
    jp nz,$4DC7                 ; parentItemGenericState1
    ld a,($CC78)                ; not while swimming
    or a
    jp nz,$49E7                 ; clearParentItem
    ld e,2                      ; how many flames may burn
    ld a,($C6AE)
    cp 2
    jr nc,light
    ld a,({CANDLE_USED})        ; the blue one works once on every screen
    or a
    jp nz,$49E7
    dec e
light:
    push de
    call $52E2                  ; parentItemLoadAnimationAndIncState
    pop de
    ld bc,${EMBERS:x}00
    call $5335                  ; itemCreateChildWithID
    jp c,$49E7
    ld a,1
    ld ({CANDLE_USED}),a
    ret

food:
    ld e,$04
    ld a,(de)
    or a
    jp nz,$4DC7
    ld a,($CC78)
    or a
    jp nz,$49E7
    call $2AAB                  ; updateLinkDirectionFromAngle
    call $52E2
    ld e,1                      ; one at a time
    ld bc,${BAIT_OBJECT:x}00
    call $5335
    jp c,$49E7
    ret

bow:
    ld e,$04
    ld a,(de)
    or a
    jp nz,$4DC7
    ld a,($CC78)
    or a
    jp nz,$49E7
    ld a,{SILVER_ARROWS}
    call $1717                  ; checkTreasureObtained
    jr c,armed
    ld a,{ARROWS}
    call $1717
    jp nc,$49E7
armed:
    ld a,{ONE_RUPEE}
    call $1739                  ; cpRupeeValue
    or a
    jp nz,$49E7
    call $2AAB                  ; updateLinkDirectionFromAngle
    call $52E2
    ld e,1
    ld bc,${ARROW:x}00
    call $5335
    jp c,$49E7
    ld a,{ONE_RUPEE}
    jp $1751                    ; removeRupeeValue

harm:                           ; b = damage to Link, negative
    ld a,{RED_RING}
    call $1717
    jr c,quarter
    ld a,{BLUE_RING}
    call $1717
    ret nc
    jr half
quarter:
    sra b
half:
    sra b
    ld a,b
    ld e,$25
    ld (de),a
    ret

dose:                           ; a potion has just saved Link
    ld a,{SECOND_DOSE}
    call $1717
    ld a,{SECOND_DOSE}
    jp c,$1702                  ; loseTreasure
    ld a,{POTION}
    jp $1702
"""

OBJECT_CODE = f"""
bait:                           ; what Link has put down
    ld e,$04
    ld a,(de)
    or a
    jr nz,lies
    call $497B                  ; itemLoadAttributesAndGraphics
    call $23A5                  ; itemIncState
    ld l,$06
    ld (hl),$FF                 ; counter1, three times over
    ld l,$30
    ld (hl),{BAIT_TIME // 255}
    ld e,$0B
    ld a,(de)
    ld b,a
    ld e,$0D
    ld a,(de)
    ld c,a
    push bc
    ld hl,ahead
    call $4A1E                  ; applyOffsetTableHL
    call $14B5                  ; objectCheckTileCollision_allowHoles
    pop bc
    jr nc,laid
    ld e,$0B                    ; no room there: at his feet
    ld a,b
    ld (de),a
    ld e,$0D
    ld a,c
    ld (de),a
laid:
    xor a
    call $49CA                  ; itemSetAnimation
    jp $1E30                    ; objectSetVisible83
ahead:
    db $F0,0,0, 2,$0E,0, $10,0,0, 2,$F2,0
lies:
    ld h,d
    ld l,$06
    dec (hl)
    jr nz,lure
    dec (hl)
    ld l,$30
    dec (hl)
    jp z,$2C29                  ; itemDelete
lure:                           ; just what a scent seed does
    ld l,$30
    ld a,(hl)
    dec a
    jr nz,smell
    ld l,$06
    ld a,(hl)
    cp $1E
    jr nc,smell
    ld l,$1A
    ld a,(hl)
    xor $80
    ld (hl),a
smell:
    ld l,$0B
    ld a,(hl)
    ldh ($B0),a
    ld l,$0D
    ld a,(hl)
    ldh ($B1),a
    ld a,$FF
    ld ({SCENT}),a
    jp $4A4A                    ; itemUpdateSpeedZAndCheckHazards

arrow:
    ld e,$04
    ld a,(de)
    or a
    jr nz,fly
    ld hl,$5D11                 ; the sword beam's starting places
    call $4A1E                  ; applyOffsetTableHL
    call $497B                  ; itemLoadAttributesAndGraphics
    call $23A5                  ; itemIncState
    ld l,$10
    ld (hl),$78                 ; speed 3
    ld l,$08
    ld a,(hl+)
    ld c,a
    swap a
    rrca
    ld (hl),a                   ; angle
    ld a,{SILVER_ARROWS}
    call $1717
    jr nc,wooden
    ld h,d
    ld l,$1B
    ld (hl),{PALETTES["silver arrow"]}
    inc l
    ld (hl),{PALETTES["silver arrow"]}
    ld l,$24
    ld (hl),{0x80 | bosses.SILVER_ARROW}
    ld l,$28
    ld (hl),$F8                 ; damage
    ld l,$3A
    ld (hl),$F8
wooden:
    ld a,c
    call $49CA                  ; itemSetAnimation
    call $1E1E                  ; objectSetVisible81
    ld a,$51                    ; throw
    jp $0C74
fly:
    call $49B0                  ; itemUpdateDamageToApply
    jr nz,hit
    call $1FDB                  ; objectApplySpeed
    call $14B5                  ; objectCheckTileCollision_allowHoles
    jr nc,open
    call $4B7D                  ; itemCheckCanPassSolidTile
    jr nz,hit
open:
    call $2142                  ; objectCheckWithinScreenBoundary
    ret c
    jp $2C29                    ; itemDelete
hit:
    ld bc,$0781                 ; a clink
    call $24B1
    jp $2C29

rod:                            ; at the end of a swing: let go of a beam
    call $2C40                  ; getFreeItemSlot
    ret nz
    inc (hl)
    inc l
    ld (hl),$27                 ; ITEM_SWORD_BEAM
    ld l,$03
    ld (hl),1                   ; from the rod
    ld a,($D008)
    ld l,$08
    ld (hl),a
    ld bc,$D00B
    ld a,(bc)
    ld l,$0B
    ld (hl),a
    ld bc,$D00D
    ld a,(bc)
    ld l,$0D
    ld (hl),a
    ret

beam:                           ; the beam has hit something
    ld e,$03
    ld a,(de)
    or a
    jr z,clink
    ld a,{BOOK}
    call $1717
    jr nc,clink
    call $2C40
    jr nz,clink
    inc (hl)
    inc l
    ld (hl),{EMBERS}            ; it bursts into flames
    inc l
    ld (hl),1                   ; as a shot, so that it burns on touching a wall
    ld e,$08
    ld l,e
    ld a,(de)
    ld (hl+),a
    inc e
    ld a,(de)
    ld (hl),a
    jp $21FD                    ; objectCopyPosition
clink:
    ld bc,$0781
    jp $24B1
"""


def _using(gb):
    def word(a):
        return a.to_bytes(2, "little")
    code, at = assemble(PARENT_CODE, PARENTS)
    gb.write_free(6, PARENTS, code)
    table = 0x49A7
    if gb.read(6, table + 2 * CANDLE, 2) != word(0x4D6D):
        raise ValueError("unexpected item table")
    gb.write(6, table + 2 * CANDLE, word(at["candle"]))
    gb.write(6, table + 2 * BOW, word(at["bow"]), expect=word(0x4D25))
    gb.write(6, table + 2 * BAIT, word(at["food"]))
    for t in (0x5508, 0x5548):                      # is used, and looks, like the candle
        gb.write(6, t + 2 * BAIT, gb.read(6, t + 2 * CANDLE, 2))
    # Seasons' many rings make way for two.
    gb.write(6, 0x464C, assemble(f"ld b,a\n jp {at['harm']}", 0)[0], expect=b"\x47\x21\x8D\x46")
    gb.write(6, 0x46E8, b"\xCD" + word(at["dose"]) + b"\0\0", expect=b"\x3E\x2F\xCD\x02\x17")

    code, at = assemble(OBJECT_CODE, OBJECTS)
    gb.write_free(7, OBJECTS, code)
    if gb.read(7, 0x48AA + 2 * 0x27, 2) != word(0x5CE5):
        raise ValueError("unexpected object table")
    gb.write(7, 0x48AA + 2 * ARROW, word(at["arrow"]))
    gb.write(7, 0x48AA + 2 * BAIT_OBJECT, word(at["bait"]), expect=word(0x2C29))
    gb.write(7, 0x5B78, b"\xC3" + word(at["rod"]), expect=b"\xFE\x08\xC0\xCD\xC6\x3A")
    gb.write(7, 0x5B75, b"\0\0\0", expect=b"\xFA\xB6\xCC")
    gb.write(7, 0x5D45, b"\xCD" + word(at["beam"]) + b"\0\0\0", expect=b"\x01\x81\x07\xCD\xB1\x24")
    gb.write(7, 0x6351 + 4 * ARROW, bytes([0x80 | bosses.ARROW, 0x22, 0xFC, 0]), expect=b"\x99\xAA\xFC\x00")

    # An arrow has four looks: up, right, down, left.
    slot = 2 * ICONS["arrow"].slot
    gb.write(0x3F, 0x63A3 + 3 * ARROW, bytes([SHEET, slot, PALETTES["arrow"]]), expect=b"\0\0\0")
    pictures = 0x7F00                                   # bank 12, sprites as y, x, tile, flags
    up, across = (8, 4, 0), (8, 0, 2, 8, 8, 4)
    frames = [bytes([1, *up, 0]), bytes([2, *across[:3], 0, *across[3:], 0]),
              bytes([1, *up, 0x40]), bytes([2, 8, 0, 4, 0x20, 8, 8, 2, 0x20])]
    gb.write_free(0x12, pictures, b"".join(frames))
    lists = 0x7FC0                                      # bank 07
    animations, sprites, data, p = b"", b"", b"", pictures
    for n, f in enumerate(frames):
        animations += word(lists + 16 + 5 * n)
        sprites += word(p & 0x3FFF)
        data += bytes([0x7F, 2 * n, 0, 0xFF, 0xFC])
        p += len(f)
    gb.write_free(7, lists, animations + sprites + data)
    gb.write(7, 0x6401 + 2 * ARROW, word(lists))
    gb.write(7, 0x6461 + 2 * ARROW, word(lists + 8))
    _bait(gb)


def _bait(gb):
    """Its picture, and who comes for it: Octoroks, Moblins, Goriyas, Vire and Keese, as on
    the NES. Seasons made the scent draw some others too, and never Vire and Keese."""
    def word(a):
        return a.to_bytes(2, "little")
    sheet, tile, looks = gb.read(0x3F, 0x66DC + 3 * ITEMS[0x04].picture, 3)
    gb.write(0x3F, 0x63A3 + 3 * BAIT_OBJECT, bytes([sheet, tile, looks >> 4]), expect=b"\0\0\0")
    picture, lists = 0x7F40, 0x7FE4
    gb.write_free(0x12, picture, bytes([2, 8, 0, 0, 0, 8, 8, 2, 0]))
    gb.write_free(7, lists, word(lists + 4) + word(picture & 0x3FFF) + b"\x7F\0\0\xFF\xFC")
    gb.write(7, 0x6401 + 2 * BAIT_OBJECT, word(lists))
    gb.write(7, 0x6461 + 2 * BAIT_OBJECT, word(lists + 2))

    for bank, start, end in ((0x0C, 0x4AD8, 0x4B05), (0x0C, 0x4E2A, 0x4EBF), (0x0D, 0x55C3, 0x55DE)):
        code = gb.read(bank, start, end - start)            # Lynel, Rope, Darknut
        i = code.find(b"\x2E\xBF\xCB\xE6")                  # set 4,(var3f)
        if i < 0:
            raise ValueError("an enemy is not as expected")
        gb.write(bank, start + i + 2, b"\0\0")

    # Keese choose a direction now and then. While there is bait, it is that of the bait.
    code, at = assemble(f"""
    rests:                      ; b = angle, c = how long
        call $434F              ; ecom_randomBitwiseAndBCE
        push bc
        call smell
        ld a,b
        pop bc
        jr nc,done
        ld b,a
        jr done
    flies:                      ; c = angle, if b is 0
        call $434F
        push bc
        call smell
        ld a,b
        pop bc
        jr nc,done
        ld c,a
    done:
        xor a
        ret
    smell:                      ; carry: b = the way to the bait
        ld a,({SCENT})
        or a
        ret z
        ldh a,($B0)
        ld b,a
        ldh a,($B1)
        ld c,a
        call $1E62              ; objectGetRelativeAngle
        ld b,a
        scf
        ret""", KEESE)
    gb.write_free(0x0D, KEESE, code)
    for start, label in (0x4778, "rests"), (0x4799, "flies"):
        i = gb.read(0x0D, start, 0x21).index(b"\xCD\x4F\x43")
        gb.write(0x0D, start + i, b"\xCD" + word(at[label]))


def _locks(gb):
    """With the magical key, locks open and no key is used up. Seasons does the same during
    a certain date; its question about that is replaced by ours."""
    at = 0x7FA0
    code, _ = assemble(f"""
        push bc
        ld a,{MAGIC_KEY}
        call $1717              ; carry if Link has it
        sbc a,a
        pop bc
        ret""", at)
    gb.write_free(6, at, code)
    # ld a,(a global flag); call checkGlobalFlag; before "ret nz"
    if gb.read(6, 0x433B, 1) != b"\x3E" or gb.read(6, 0x4340, 5) != b"\xC0\xFA\x55\xCC\xFE":
        raise ValueError("the key code is not where it was expected")
    gb.write(6, 0x433B, b"\xCD" + at.to_bytes(2, "little") + b"\0\0")


def install(gb, nes, ages=None, awakening=None):
    """`ages`, `awakening`: paths of more ROMs to take some pictures from. Returns the names
    of those."""
    borrowed = _borrow(ages, awakening)
    words = Words(gb)
    _pictures(gb, nes, borrowed)
    _objects(gb, words)
    _menu(gb, words, borrowed)
    _using(gb)
    _locks(gb)
    return list(borrowed)
