"""Caves: the rooms behind the overworld's cave mouths.

The cave of overworld room R is room R of group 5, so every screen's cave has its
own "item taken" flag, as on the NES. All caves share one room layout, drawn with
the tileset of Seasons' own fairy cave, and use the game's old man, warps and
treasure objects with data of our own.
"""
import re
import textwrap

from .tileset import CAVE, ROWS, W, compress_layouts

GROUP, OVERWORLD_GROUP = 5, 4
LAYOUT_BANK = 0x43
TILESET, FAIRY_TILESET = 0x1E, 0x4F
MUS_CAVE = 0x0F
ITEM_FLAG = 0x20                  # room flag set when a treasure is picked up

SWORD_CAVE = 0x10                 # NES cave numbers
SWORD = 0x05                      # treasure id

OLD_MAN, TREASURE = 0x99, 0x60    # interaction ids
OLD_MAN_AT, ITEM_AT = (0x58, 0x78), (0x78, 0x78)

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
EARTH, PEBBLES = 0xEF, 0xA1


def ptr(addr):
    return addr.to_bytes(2, "little")


def layout():
    out = bytearray()
    for y, row in enumerate(ROOM.split("\n")[1:-1]):
        for x, m in enumerate(row.split()):
            out.append(int(m, 16) if m != ".." else PEBBLES if (x * 3 + y * 5) % 7 == 0 else EARTH)
        out.append(0)
    return bytes(out)


def mouths(ts):
    """Overworld room -> square (x, y) of its cave mouth, for caves that are open."""
    out = {}
    for x, y in ts.doors:
        out[y // ROWS * 16 + x // W] = (x % W, y % ROWS)
    return dict(sorted(out.items()))


def game_text(line):
    """An all-capitals NES line as Seasons text: sentence case, 16 letters wide."""
    text, start = "", True
    for c in line.lower():
        text += c.upper() if start else c
        start = c in ".!?" or start and not c.isalpha()
    text = re.sub(r"\bi\b", "I", text)
    return "\x01".join(textwrap.wrap(text, 16)).encode("ascii") + b"\0"


def write_layouts(gb, group, bank, dictionary, streams):
    """Point one of the game's large-room layout groups at our own data."""
    base = 0x4000 + 0x1000 + 0x200
    table, data = bytearray(0x200), bytearray()
    for r, s in enumerate(streams):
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
    doors = mouths(ts)
    _rooms(gb, doors)
    _warps(gb, doors)
    _old_man(gb)
    _text(gb, world)
    _objects(gb, doors)
    # The first sword object rises out of a chest. Let it lie on the floor and be
    # held up in one hand instead.
    gb.write(0x15, 0x52D9, b"\x09", expect=b"\x38\x01")


def _rooms(gb, doors):
    dictionary, streams = compress_layouts([layout()])
    write_layouts(gb, GROUP, LAYOUT_BANK, dictionary, streams)
    table = gb.offset(LAYOUT_BANK, 0x5000)
    gb.data[table:table + 0x200] = ptr(0x200) * 0x100         # one layout for all
    tileset = bytearray(gb.read(4, 0x4C84 + 8 * FAIRY_TILESET, 8))
    tileset[6] = GROUP                                        # layout group
    gb.write(4, 0x4C84 + 8 * TILESET, tileset)
    for r in doors:
        gb.write(4, 0x564C + r, bytes([TILESET]))
        gb.write(4, 0x4B4C + r, bytes([MUS_CAVE]))
        gb.write(1, 0x4E41 + r, b"\0")                        # dungeon properties
    gb.write(4, 0x6083, b"\0\0")                              # single tile changes
    gb.write(4, 0x616E, b"\0")                                # room tile changers


def _warps(gb, doors):
    """Mouths lead to the bottom of the cave; walking out leads back to the mouth."""
    enter, leave, inside, outside = bytearray(), bytearray(), bytearray(), bytearray()
    for n, (r, (x, y)) in enumerate(doors.items()):
        enter += bytes([0x00, r, n, GROUP << 4 | 4])             # stepping on a door
        leave += bytes([0x0C, r, n, OVERWORLD_GROUP << 4 | 3])   # off the bottom edge
        inside += bytes([r, 0xFF, 0x93])                         # walk in, facing up
        outside += bytes([r, y << 4 | x, 0x01])                  # stand in the mouth
    end = b"\x80\0\0\0"
    gb.write(4, 0x7907, enter + end)
    gb.write(4, 0x7A87, leave + end)
    gb.write(4, 0x70DF, outside)
    gb.write(4, 0x71F6, inside)


def _old_man(gb):
    """Seasons' old man, with a script like the NES cave's: he speaks as soon as
    Link is inside, and is gone for good once the item is taken."""
    code = gb.read(0x0A, 0x5850, 43)
    if code[3:5] != b"\x20\x20" or code[28] != 0x62:
        raise ValueError("unexpected old man code")
    # Keep the position from the object list, and delete him when his script ends.
    gb.write(0x0A, 0x5850 + 4, b"\x17")
    gb.write(0x0A, 0x5850 + 28, bytes([
        0xCD, 0x0C, 0x25,          # call interactionRunScript
        0xDA, 0xD9, 0x3A,          # jp c,interactionDelete
        0xC3, 0x46, 0x26,          # jp npcFaceLinkAndAnimate
    ]))
    at = 0x7472
    loop, talk, took, gone = (at + i for i in (15, 28, 35, 37))
    flag = [0xB0, ITEM_FLAG]                         # jumpifroomflagset
    script = bytes([
        *flag, *ptr(gone),
        0xEB,                                        # initcollisions
        0x84, TREASURE, SWORD, *ITEM_AT,             # spawninteraction
        0xD1,                                        # checkpalettefadedone
        0xF7,                                        # wait 40
        0x98, 0x00,                                  # show the text
        0xF0,                                        # wait 1
        *flag, *ptr(took),                           # loop:
        0xCC, 0x71, 0x01, *ptr(talk),                # jump if A was pressed near him
        0xF0,
        loop >> 8, loop & 0xFF, 0x00,
        0x8E, 0x71, 0x00,                            # talk: forget the press
        0x98, 0x00, loop >> 8, loop & 0xFF,
        0x99, 0xE2,                                  # took: text closed, puff
        0x00,                                        # gone: end
    ])
    if script[talk - at] != 0x8E or script[took - at] != 0x99 or script[loop - at] != 0xB0:
        raise ValueError("script labels are off")
    gb.write(0x0B, at, script, expect=b"\xEB\xB0\x40")


def _text(gb, world):
    """Put the NES line over the text that belonged to the old men (TX_1f00)."""
    def word(o):
        return int.from_bytes(gb.data[o:o + 2], "little")
    table = gb.offset(0x1C, 0x5C00)
    group = table + word(table + (0x1F + 4) * 2)
    first, end = (gb.offset(0x1C, 0x7382) + word(group + 2 * i) for i in (0, 8))
    # $0C $22: box at the bottom of the screen, so it does not cover him.
    text = b"\x0C\x22" + game_text(world.cave_text(SWORD_CAVE))
    if not 0 < len(text) <= end - first < 0x400:
        raise ValueError("cave text does not fit")
    gb.data[first:first + len(text)] = text


def _objects(gb, doors):
    """Object lists for both groups, over the lists of the original rooms."""
    old_man = bytes([0xF2, OLD_MAN, 0, *OLD_MAN_AT, 0xFF])
    at = 0x634B
    empty = at + len(old_man) - 1                # just the end marker
    gb.write(0x11, at, old_man)
    gb.write(0x11, 0x5F4B, ptr(empty) * 0x80)
    gb.write(0x11, 0x614B, b"".join(ptr(at if r in doors else empty) for r in range(0x80)))
