"""Dungeon monsters: a Seasons version of every creature in the NES dungeons.

`DUNGEON_KINDS` is the one table to use. `objects(monsters)` turns the monster
list of an NES dungeon room into entries of a Seasons object list; it works in
any large room. Bosses are entered once, whatever the NES count says.

Every boss counts as one enemy (Digdogger as one per small one it leaves), the
rest as one each, except those that cannot be killed (bubbles, blade traps).
A boss waits until the doors are shut (wcc93 = 0). When it dies, bit 7 of the
room's flags is set, and it does not come back while that is so. The dungeon's
music then plays on. The code itself is in bosses.py.
"""
import math
from typing import NamedTuple

from . import bosses
from .asm import assemble
from .bossart import RED
from .items import STANDING
from .sprites import Sheet, animation, flip_x, oracle_picture, oracle_tiles, pair


class Kind(NamedTuple):
    name: str
    id: int
    subid: int
    at: tuple = ()          # (y, x) of each one; none: the game finds open squares
    counts: bool = True     # must be killed for the room to be cleared


MIDDLE = ((0x58, 0x78),)
CORNERS = ((0x28, 0x28), (0x88, 0x28), (0x28, 0xC8), (0x88, 0xC8))
SIDES = ((0x58, 0x48), (0x58, 0xA8))
# The guards stand where the NES has them, one square nearer to each other than its room is wide
FIRES = ((0x80, 0x60), (0x68, 0x68), (0x68, 0x88), (0x80, 0x90))

FLAG_ALWAYS, FLAG_UNCOUNTED = 1, 2      # bits of a placed enemy's first byte
WALLMASTER, STATUE = 0x28, 0x50

DUNGEON_KINDS = {
    0x05: Kind("blue Goriya", 0x0A, 1),
    0x06: Kind("red Goriya", 0x0A, 0),
    0x0B: Kind("red Darknut", 0x48, 0),
    0x0C: Kind("blue Darknut", 0x48, 1),
    0x12: Kind("Vire", 0x75, 0),
    0x13: Kind("Zol", 0x34, 1),                 # a cut makes two Gels of it
    0x14: Kind("Gel", 0x43, 0),
    0x15: Kind("Gel", 0x43, 0),
    0x16: Kind("Pols Voice", 0x23, 0),
    0x17: Kind("Like Like", 0x24, 0),
    0x1B: Kind("Keese", 0x32, 0),
    0x1C: Kind("Keese", 0x32, 0),
    0x1D: Kind("Keese", 0x32, 0),
    0x23: Kind("blue Wizzrobe", 0x40, 2),
    0x24: Kind("red Wizzrobe", 0x40, 1),
    0x27: Kind("Wallmaster", WALLMASTER, 0),    # one entry; Y is how many come
    0x28: Kind("Rope", 0x10, 0),
    0x2A: Kind("Stalfos", 0x31, 0),
    0x2B: Kind("Bubble", 0x15, 0, counts=False),
    0x2C: Kind("blue Bubble", 0x15, 1, counts=False),
    0x2D: Kind("red Bubble", 0x15, 2, counts=False),
    0x30: Kind("Gibdo", 0x12, 0),
    0x31: Kind("Dodongo", 0x79, 0),             # a room of three
    0x32: Kind("Dodongo", 0x79, 0, ((0x58, 0x98),)),
    0x33: Kind("blue Gohma", 0x7B, 0x11),       # three arrows
    0x34: Kind("red Gohma", 0x7B, 0x10),        # one arrow
    0x37: Kind("Zelda", 0x76, 0, ((0x58, 0x78),), counts=False),
    0x38: Kind("Digdogger", 0x7C, 3, MIDDLE),   # subid: small ones it splits into
    0x39: Kind("Digdogger", 0x7C, 1, MIDDLE),
    0x3A: Kind("red Lanmola", 0x71, 0, ((0x58, 0x48), (0x58, 0xA8))),
    0x3B: Kind("blue Lanmola", 0x71, 1, ((0x58, 0x48), (0x58, 0xA8))),
    0x3C: Kind("Manhandla", 0x7D, 0, MIDDLE),
    0x3D: Kind("Aquamentus", 0x78, 0, ((0x50, 0xB0),)),
    0x3E: Kind("Ganon", 0x04, 0, MIDDLE),
    0x3F: Kind("guard fire", 0x77, 0, FIRES),   # the sword puts it out
    0x40: Kind("standing fire", 0x77, 1, counts=False),
    0x41: Kind("Moldorm", 0x4F, 0, ((0x48, 0x58), (0x68, 0x98))),
    0x42: Kind("Gleeok", 0x06, 0x11, ((0x30, 0x78),)),    # subid: $10 + heads
    0x43: Kind("Gleeok", 0x06, 0x12, ((0x30, 0x78),)),
    0x44: Kind("Gleeok", 0x06, 0x13, ((0x30, 0x78),)),
    0x45: Kind("Gleeok", 0x06, 0x14, ((0x30, 0x78),)),
    0x47: Kind("Patra", 0x72, 0, MIDDLE),
    0x48: Kind("Patra", 0x72, 1, MIDDLE),
    0x49: Kind("blade traps", 0x0E, 1, CORNERS + SIDES, counts=False),
    0x4A: Kind("blade traps", 0x0E, 1, CORNERS, counts=False),
}
ZELDA, GUARD_FIRE = 0x37, 0x3F


def objects(monsters):
    """Object list entries (no end mark) for a room's NES monster numbers.

    Numbers that are not in the table (0, the rupee room, the hungry Goriya,
    the people) are left to the caller.
    """
    out = bytearray()
    for number in dict.fromkeys(monsters):          # each once, in order
        kind = DUNGEON_KINDS.get(number)
        if kind is None:
            continue
        n = monsters.count(number)
        places = kind.at
        flags = 0 if kind.counts else FLAG_ALWAYS | FLAG_UNCOUNTED
        if number == 0x31:
            places = ((0x38, 0x48), (0x58, 0x78), (0x78, 0xA8))[:n]
        if kind.id == WALLMASTER:
            out += bytes([0xF7, 0, WALLMASTER, 0, n, 0])
        elif number == ZELDA:
            out += bytes([0xF7, flags, kind.id, kind.subid, *places[0]])
            out += b"".join(objects([GUARD_FIRE])[i:i + 6] for i in range(0, 24, 6))
        elif places:
            for y, x in places:
                out += bytes([0xF7, flags, kind.id, kind.subid, y, x])
        else:
            out += bytes([0xF6, n << 5 | flags, kind.id, kind.subid])
    return bytes(out)


def statues(tile):
    """One object that makes every statue drawn with metatile `tile` spit fireballs."""
    return bytes([0xF7, FLAG_ALWAYS | FLAG_UNCOUNTED, STATUE, 0, tile, 0])


# -- putting it into the ROM ----------------------------------------------------

HIGH, LOW = 0x58, 0x59          # copies of the game's boss banks $0E and $0F
HOOK = 0x3F54
CODE, HIGH_END, LOW_END = 0x45A2, 0x634E, 0x66D5    # where unused bosses were
CODE_TABLE, DATA, EXTRA = 0x2F16, 0x5D71, 0x5FF3
ANIMATIONS, PICTURES = 0x6DF7, 0x6EF7               # tables in bank $0C
ANIMATION_LISTS = 0x7EA0
PICTURE_BANK, OWN_PICTURES = 0x12, 0x7C7F           # free space for our own sprites
SHEET_BANK, SHEETS = 0x1A, 0x70E0
SHEET_NUMBERS = range(0x19, 0x20)                   # headers of a boss that is not used
GFX = 0x5AFB                                        # in bank $3F, like DATA
MODES, ACTIVE = 0x6A90, 0x6740                      # collision tables in bank 7
MODE_COUNT = 0x73


def ptr(addr):
    return addr.to_bytes(2, "little")


class Rom:
    """The tables that describe an enemy."""

    def __init__(self, gb):
        self.gb, self.free = gb, ANIMATION_LISTS
        self.pictures, self.sheets = OWN_PICTURES, 0

    def word(self, bank, addr):
        return int.from_bytes(self.gb.read(bank, addr, 2), "little")

    def list(self, data):
        at = self.free
        self.gb.write_free(0x0C, at, data)
        self.free += len(data)
        return at

    def draw(self, enemy, animations):
        """Give an enemy sprites of our own; returns the number of their graphics.

        `animations`: for each, its frames as (duration, picture). They have to be
        in the order the enemy's code expects.
        """
        gb, sheet = self.gb, Sheet()
        lists = [self.list(animation(*((n, sheet.add(p)) for n, p in frames)))
                 for frames in animations]
        gb.write(0x0C, ANIMATIONS + 2 * enemy, ptr(self.list(b"".join(map(ptr, lists)))))
        where = []
        for data in sheet.pictures:
            gb.write_free(PICTURE_BANK, self.pictures, data)
            where.append(self.pictures)
            self.pictures += len(data)
        gb.write(0x0C, PICTURES + 2 * enemy, ptr(self.list(b"".join(map(ptr, where)))))
        number, at = SHEET_NUMBERS[self.sheets], SHEETS + 0x200 * self.sheets
        self.sheets += 1
        gb.write_free(SHEET_BANK, at, sheet.graphics)
        gb.write(0x3F, GFX + 3 * number, bytes([SHEET_BANK, at >> 8 | 0x80, at & 0xFF]))
        return number

    def look(self, enemy, donor, order=None):
        """Give an enemy the pictures of another, its animations in another order."""
        gb = self.gb
        at = self.word(0x0C, ANIMATIONS + 2 * donor)
        if order:
            at = self.list(b"".join(gb.read(0x0C, at + 2 * n, 2) for n in order))
        gb.write(0x0C, ANIMATIONS + 2 * enemy, ptr(at))
        gb.write(0x0C, PICTURES + 2 * enemy, gb.read(0x0C, PICTURES + 2 * donor, 2))

    def data(self, enemy, gfx, mode, extra, palette, base=0):
        self.gb.write(0x3F, DATA + 4 * enemy, bytes([gfx, 0x80 | mode, extra, palette << 4 | base]))

    def code(self, enemy, addr):
        self.gb.write(0, CODE_TABLE + 2 * enemy, ptr(addr))


def install(gb, patra, lanmola):
    """`patra` and `lanmola` are their art, see bossart.py."""
    rom = Rom(gb)
    _banks(gb)
    _weapons(gb)
    _shots(gb)
    _goriya(gb, rom)
    _high(gb, rom, patra.child_palette)
    _low(gb, rom)
    _looks(gb, rom, patra, lanmola)


def _banks(gb):
    gb.write(HIGH, 0x4000, gb.read(0x0E, 0x4000, 0x4000))
    gb.write(LOW, 0x4000, gb.read(0x0F, 0x4000, 0x4000))
    code, _ = assemble(f"""
        ld b,{LOW}
        cp $08
        ret c
        dec b
        cp $70
        ret nc
        ld b,$0d
        cp $30
        ret nc
        dec b
        ret""", HOOK)
    gb.write_free(0, HOOK, code)
    # updateEnemy: b = bank for enemy a
    gb.write(0, 0x2EEE, b"\xCD" + ptr(HOOK) + bytes(14),
             expect=bytes.fromhex("060FFE08380B05FE70300605FE30300105"))
    init, _ = assemble(bosses.INIT, bosses.ENGINE["boss_init"], bosses.ENGINE)
    if len(init) > 0x3D or init[12] != 0xF0:
        raise ValueError("the boss start routine has moved")
    for bank in (HIGH, LOW):
        gb.write(bank, 0x4565, init, expect=b"\xCB\x7F\x20\x03\xEA\x1C\xCC")
        gb.write(bank, 0x451C, bytes(5), expect=b"\x3E\x01\xEA\xCA\xCB")


def _weapons(gb):
    # To everything else, our arrows are what the sword's beam is
    beam = 0x19
    for n in range(MODE_COUNT):
        row = gb.read(7, MODES + 32 * n, 32)
        gb.write(7, MODES + 32 * n + bosses.ARROW, bytes([row[beam]] * 2))
    for enemy in range(0x80):
        bits = bytearray(gb.read(7, ACTIVE + 4 * enemy, 4))
        bits[2] = bits[2] & ~3 | (3 if bits[3] >> (beam - 24) & 1 else 0)
        gb.write(7, ACTIVE + 4 * enemy, bits)

    def mode(n, **effects):
        row = bytearray(32)
        for name, effect in effects.items():
            for kind in {"link": (0,), "shields": (1, 2, 3), "swords": bosses.SWORDS,
                         "rod": (bosses.ROD,), "bomb": (bosses.BOMB,), "arrow": (bosses.ARROW,),
                         "silver": (bosses.SILVER_ARROW,), "boomerang": (0x14, 0x15, 0x16),
                         "seeds": range(0x1A, 0x1F)}[name]:
                row[kind] = effect
        gb.write(7, MODES + 32 * n, row)
    HIT, CLINK, STOP, BURN = 0x21, 0x1B, 0x1C, 0x20
    # Pols Voice: the sword hurts it as on the NES, and one arrow is enough
    row = MODES + 32 * 0x21
    bumps = gb.read(7, row + 4, 6)
    if set(bumps) - {0x0C, 0x0D, 0x0E}:
        raise ValueError("Pols Voice is not as expected")
    gb.write(7, row + 4, bytes(b - 4 for b in bumps))   # the same push, with damage
    gb.write(7, row + bosses.ARROW, b"\x09\x09")
    mode(bosses.SOFT, link=2, shields=6, swords=HIT, rod=HIT, bomb=HIT, arrow=HIT, silver=HIT,
         boomerang=STOP, seeds=BURN)
    mode(bosses.HARD, link=2, shields=6, swords=CLINK, rod=STOP, arrow=STOP, silver=STOP,
         boomerang=STOP, seeds=BURN)
    mode(bosses.EYE, link=2, shields=6, swords=CLINK, rod=STOP, arrow=HIT, silver=HIT,
         boomerang=STOP, seeds=BURN)
    mode(bosses.SILVER, link=2, shields=6, silver=HIT)
    mode(bosses.FLAME, link=2)
    for enemy in (0x04, 0x06, 0x71, 0x72, 0x77, 0x79, 0x7B, 0x7C, 0x7D):
        gb.write(7, ACTIVE + 4 * enemy, b"\xFF\xFF\xFF\x7F")


OVER = 0x7F40                       # bank 10
BONE, MAGIC, THROWN = 0x5218, 0x53C3, 0x542B     # where a shot asks whether it has hit something


def _shots(gb):
    """Bones (or swords), a Wizzrobe's magic and a Goriya's boomerang fly over what stands in a
    level's room, as Link's shots do (items.PASS_CODE) and as on the NES. Fireballs always have."""
    code, at = assemble("""
    shot:                       ; carry: it has hit something, zero: the edge of the screen
        call over
        jp nz,$4072             ; partCommon_checkTileCollisionOrOutOfBounds
        or d
        ret
    thrown:                     ; not zero: it has hit something
        call over
        jp nz,$1475             ; objectCheckSimpleCollision
        ret
    over:                       ; zero: something that shots fly over
        call $149B              ; objectGetTileCollisions, for the place of the tile
        ld a,($CC4F)            ; wActiveCollisions
        cp 4
        ret nz                  ; not in a level
        ld h,$CF
        ld a,(hl)""" + "".join(f"""
        cp {tile}
        ret z""" for tile in STANDING) + """
        ret""", OVER)
    gb.write_free(0x10, OVER, code)
    for call, was, now in ((BONE, 0x4072, "shot"), (MAGIC, 0x4072, "shot"), (THROWN, 0x1475, "thrown")):
        gb.write(0x10, call, b"\xCD" + ptr(at[now]), expect=b"\xCD" + ptr(was))


def _goriya(gb, rom):
    """The Goriya we want is a boss's; the plain one was drawn as a Moblin."""
    rom.look(0x0A, 0x70)
    at = DATA + 4 * 0x0A
    gb.write(0x3F, at, gb.read(0x3F, DATA + 4 * 0x70, 1), expect=b"\x76")


def _code(gb, bank, end, source, names):
    code, at = assemble(source + "sines:", CODE, names)
    code += bytes(round(127 * math.sin(n * math.pi / 64)) & 0xFF for n in range(128))
    if CODE + len(code) > end:
        raise ValueError("the bosses do not fit")
    gb.write(bank, CODE, code.ljust(end - CODE, b"\0"))
    gb.write(bank, 0x453B, b"\xCD" + ptr(at["killed"]), expect=b"\xCD\xE3\x30")
    return at


def _low(gb, rom):
    at = _code(gb, LOW, LOW_END, bosses.SHARED + bosses.GLEEOK + bosses.GANON, bosses.ENGINE)
    rom.code(0x06, at["gle"])
    rom.code(0x04, at["gan"])
    # Ganon's graphics: standing, then beaten, then with his arms up
    gb.write(0x3F, GFX + 3 * 0x17, gb.read(0x3F, GFX + 3 * 0x20, 3))
    bank, hi, lo = gb.read(0x3F, GFX + 3 * 0x1F, 3)
    gb.write(0x3F, GFX + 3 * 0x18, bytes([bank, hi | 0x80, lo]))


def _looks(gb, rom, patra, lanmola):
    # A Lanmola's code picks the palette, as red and blue ones are one enemy
    gfx = rom.draw(0x71, [*lanmola.heads, lanmola.body])
    rom.data(0x71, gfx, bosses.SOFT, 0x16, RED)
    gfx = rom.draw(0x72, [patra.body, patra.child])
    rom.data(0x72, gfx, bosses.HARD, 0x16, patra.body_palette)

    tiles = oracle_tiles(gb, GFX + 3 * 0x11, 2)
    front = [oracle_picture(gb, 0x13, addr, tiles) for addr in (0x46D5, 0x46E2)]
    rom.data(0x76, rom.draw(0x76, [[(16, p) for p in front]]), bosses.FLAME, 0x16, 0)

    tiles = oracle_tiles(gb, GFX + 3 * 0x6E)
    flames = [pair(tiles[32 * n:32 * n + 32], tiles[32 * n + 32:32 * n + 64]) for n in (6, 8, 10)]
    flames += [flip_x(p) for p in flames]
    gfx = rom.draw(0x77, [[(6, p) for p in flames]])
    rom.data(0x77, gfx, bosses.FLAME, 0x16, 5)


def _high(gb, rom, child_palette):
    names = dict(bosses.ENGINE, LAN_BODY=4, PATRA_BODY=0, PATRA_CHILD=1, CHILD_PALETTE=child_palette)
    source = "".join((bosses.SHARED, bosses.VIRE, bosses.DIGDOGGER, bosses.GOHMA, bosses.LANMOLA,
                      bosses.PATRA, bosses.PEOPLE, bosses.DODONGO, bosses.MANHANDLA))
    at = _code(gb, HIGH, HIGH_END, source, names)
    for enemy, label in {0x71: "lan", 0x72: "pat", 0x75: "vire", 0x76: "zelda", 0x77: "fire",
                         0x7B: "gohma", 0x7C: "dig"}.items():
        rom.code(enemy, at[label])
    gb.write(0x3F, DATA + 4 * 0x75 + 1, b"\x90")        # hurt like any monster
    gb.write(0x3F, EXTRA + 4 * 0x21, b"\x06\x06\xFC\x05")

    # Dodongo
    gb.write(HIGH, 0x691F, b"\xC3" + ptr(at["do_ahead"]), expect=b"\xCD\x35\x14")
    old = gb.read(HIGH, 0x684F, 0x26)
    where = 0x684F + old.index(b"\xCD\xA3\x43")
    gb.write(HIGH, where, b"\xCD" + ptr(at["do_walk"]))
    gb.write(HIGH, 0x68CF, b"\xC3" + ptr(at["do_full"]))

    # Manhandla: sword and bombs hurt the heads at any time
    gb.write(HIGH, 0x7A63, b"\xC3" + ptr(at["ma_dead"]), expect=b"\x2E\x84\x36")
    for mode, ours, times in ((b"\x36\x0A", bosses.SOFT, 1), (b"\x36\x62", bosses.SOFT, 1),
                              (b"\x36\x61", bosses.HARD, 1)):
        body = gb.read(HIGH, 0x77A9, 0x7B41 - 0x77A9)
        spots = [i for i in range(len(body)) if body[i:i + 4] == b"\x2E\xA5" + mode]
        if len(spots) != times:
            raise ValueError("Manhandla is not as expected")
        for i in spots:
            gb.write(HIGH, 0x77A9 + i + 3, bytes([ours]))
