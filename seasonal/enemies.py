"""Overworld monsters: Seasons' own versions of the creatures on each NES screen.

The NES tells us which monsters a screen has and how many. Each becomes one
entry in a Seasons object list, and the game finds an open square for it, away
from the side the player comes in from.
"""
from .tileset import ARMOS, GROUNDS, ROWS, SAND, W, WATERS

OBJECT_BANK, LISTS, LISTS_END = 0x11, 0x6800, 0x6B00
POINTERS = 0x5F4B              # object list per room of group 4

# NES monster number -> (id, subid) of a Seasons enemy
KINDS = {
    0x01: (0x0D, 1),           # blue Lynel
    0x02: (0x0D, 0),           # red Lynel
    0x03: (0x0C, 1),           # blue Moblin
    0x04: (0x0C, 0),           # red Moblin
    0x07: (0x09, 0),           # red Octorok, slow and fast
    0x08: (0x09, 1),
    0x09: (0x09, 2),           # blue Octorok, slow and fast
    0x0A: (0x09, 3),
    0x0D: (0x30, 1),           # blue Tektite
    0x0E: (0x30, 0),           # red Tektite
    0x0F: (0x0B, 1),           # blue Leever
    0x10: (0x0B, 0),           # red Leever
    0x1A: (0x3E, 0),           # Peahat
    0x21: (0x17, 0),           # Ghini; the gravestones wake more
}
BOULDERS, POND_FAIRY = 0x1F, 0x2F

ZORA, STATUE, FAIRY = 0x08, 0x1D, 0x38
RIVER = 0x08                   # screen attribute: a Zora lives in the water

ROCK, TUMBLING = 0x48, 6       # the boulders of a late boss fight, and our addition to them
FAIRY_AT = (0x60, 0x70)        # near enough to the shore for the fairy to notice


def install(gb, world, ts):
    lists = [room_objects(world, ts, r) for r in range(0x80)]
    where, at = {}, LISTS
    for data in lists:
        if data not in where:
            where[data] = at
            at += len(data)
    if at > LISTS_END:
        raise ValueError("the monsters do not fit in their bank")
    gb.write(OBJECT_BANK, LISTS, b"".join(where))
    gb.write(OBJECT_BANK, POINTERS, b"".join(where[d].to_bytes(2, "little") for d in lists))
    _leevers(gb)
    _tumbling_rocks(gb)


def room_objects(world, ts, room):
    out = bytearray()
    monsters = world.overworld_room(room)["monsters"]
    for kind in dict.fromkeys(monsters):       # each once, in order
        n = monsters.count(kind)
        if kind == BOULDERS:
            out += bytes([0xF8]) + bytes([ROCK, TUMBLING, 0x07]) * 3
        elif kind == POND_FAIRY:
            out += bytes([0xF7, 0, FAIRY, 0, *FAIRY_AT])
        else:
            out += bytes([0xF6, n << 5, *KINDS[kind]])

    squares = [(x, y) for y in range(ROWS) for x in range(W)]
    nes = {s: ts.at(room % 16 * W + s[0], room // 16 * ROWS + s[1]) for s in squares}
    tile = {(x, y): ts.layouts[room][y * 16 + x] for x, y in squares}
    if world.attrs(0, room)[0] & RIVER and any(s in WATERS for s in nes.values()):
        # It dives about by itself, always comes back, and does not count
        # towards clearing the screen.
        out += bytes([0xF7, 3, ZORA, 0, 0, 0])
    statues = {tile[s] for s in squares if nes[s] in ARMOS}
    if statues:
        # One object turns every statue on the screen into a sleeping Armos. It
        # needs to know the statue's tile and what to leave in its place.
        ground = [tile[s] for s in squares if nes[s] in GROUNDS | {SAND}]
        plain = max(sorted(set(ground)), key=ground.count)
        for t in sorted(statues):
            out += bytes([0xF7, 1, STATUE, 0, t, plain])
    return bytes(out) + b"\xFF"


def _leevers(gb):
    """Leevers only knew the size of a small room, so they kept to one corner."""
    gb.write(0x0C, 0x4935, b"\xB0", expect=b"\x80")       # rows
    gb.write(0x0C, 0x493C, b"\x0F", expect=b"\x0A")       # columns
    pick = bytes([
        0xCD, 0x2F, 0x04,          # again: call getRandomNumber_noPreserveVars
        0xFE, 0xB0, 0x30, 0xF9,    # cp ROWS * 16; jr nc,again
        0xC9,                      # ret
    ])
    gb.write_free(0, 0x3F40, pick)
    # The 16th column of a room's collision data is unused, so it is ruled out here.
    gb.write_free(0, 0x3F48, bytes([
        0xCD, 0x40, 0x3F,          # again: call pick
        0x4F, 0xE6, 0x0F,          # ld c,a; and $0f
        0xFE, 0x0F, 0x28, 0xF6,    # cp 15; jr z,again
        0x79, 0xC9,                # ld a,c; ret
    ]))
    gb.write(0x0C, 0x4956, b"\xCD\x48\x3F\x00\x00", expect=b"\xCD\x2F\x04\xE6\x77")


def _tumbling_rocks(gb):
    """Another kind of falling boulder: it bounces down the whole screen, over and over."""
    at = 0x7E80
    code = bytearray()
    labels, jumps = {}, []

    def op(*b):
        code.extend(b)

    def jr(opcode, name):
        code.extend((opcode, 0))
        jumps.append((len(code), name))

    def label(name):
        labels[name] = len(code)

    def call(addr):
        op(0xCD, *addr.to_bytes(2, "little"))
    random, animate, animation = 0x042F, 0x28BF, 0x28CF
    fall, move, show, hide = 0x1F04, 0x1FDB, 0x1E1E, 0x1E39
    # The original jump table for the other kinds
    op(0x1E, 0xC2, 0x1A)                      # ld e,Part.subid; ld a,(de)
    op(0xFE, TUMBLING)
    jr(0x28, "ours")
    op(0x1E, 0xC4, 0xC3, 0xAA, 0x77)          # ld e,Part.state; jp the table
    label("ours")
    op(0x1E, 0xC4, 0x1A, 0xB7)                # ld a,(state); or a
    jr(0x28, "rest")
    op(0x3D)
    jr(0x28, "waiting")

    label("falling")
    call(animate)
    op(0x0E, 0x20)                            # ld c,gravity
    call(fall)
    jr(0x20, "move")
    label("bounce")
    call(random)                              # a new way down, left or right
    op(0xE6, 0x0F, 0xC6, 0x08, 0x1E, 0xC9, 0x12)       # angle = 8 + (a & 15)
    op(0x62, 0x2E, 0xD4, 0x36, 0x40, 0x2C, 0x36, 0xFE)  # speedZ = -$1c0
    label("move")
    call(move)
    op(0x62, 0x2E, 0xCB, 0x7E, 0xFE, 0xB4, 0xD8)       # ret while y < $b4

    label("rest")
    op(0x62, 0x2E, 0xE4, 0xCB, 0xBE)          # cannot hurt while waiting
    op(0x2E, 0xC4, 0x36, 0x01)                # state = 1
    call(random)
    op(0xE6, 0x3F, 0xC6, 0x10, 0x1E, 0xC6, 0x12)       # counter1 = 16-79 frames
    op(0xC3, *hide.to_bytes(2, "little"))

    label("waiting")
    op(0x62, 0x2E, 0xC6, 0x35, 0xC0)          # dec (counter1); ret nz
    op(0x2E, 0xC4, 0x36, 0x02)                # state = 2
    op(0x2E, 0xE4, 0xCB, 0xFE)                # set 7,(collisionType)
    op(0x2E, 0xE6, 0x36, 0x06, 0x2C, 0x36, 0x06)       # radius 6
    op(0x2C, 0x36, 0xFE)                      # damage: half a heart
    op(0x2E, 0xCB, 0x36, 0x02)                # y = 2
    op(0x2E, 0xCE, 0xAF, 0x22, 0x77)          # z = 0
    op(0x2E, 0xD0, 0x36, 0x28)                # speed = 1
    label("column")
    call(random)
    op(0xFE, 0xE0)
    jr(0x30, "column")
    op(0xC6, 0x08, 0x1E, 0xCD, 0x12)          # x = 8-231
    op(0xAF)
    call(animation)
    call(show)
    jr(0x18, "bounce")

    for pos, name in jumps:
        code[pos - 1] = labels[name] - pos & 0xFF
    gb.write_free(0x10, at, code)
    gb.write(0x10, 0x77A5, bytes([0xC3]) + at.to_bytes(2, "little"), expect=b"\x1E\xC2\x1A\x1E\xC4\xC7")
