"""Build the GBC ROM.

The NES overworld takes over Seasons' room group 4 (rooms $00-$7F). It has large
rooms, and every per-room table is indexed by group, so the original contents of
those rooms can be blanked in place. New data goes into banks $40 and up.
"""
from .gbrom import BANK, GbRom
from .tileset import BASE_GFX, REGION_PALETTES, Tileset, compress_layouts

GROUP = 4
START_ROOM, START_Y, START_X = 0x77, 0x58, 0x68

LAYOUT_BANK, TILESET_BANK = 0x40, 0x42      # layouts run on into $41
TILESET_INDEX = 0x1B      # first of our slots in the game's tileset table
MAPPING_INDEX = 0x40      # past the game's own; our hook recognises these
UNIQUE_GFX_INDEX = 0x10
GFX_BANK = 0x14           # tile graphics must be in a bank below $40
HOOK = 0x3F00

MUS_OVERWORLD = 0x03


def ptr(addr):
    return addr.to_bytes(2, "little")


def build(world, seasons_path):
    gb = GbRom.load(seasons_path)
    ts = Tileset(world, gb)       # reads art, so before anything is patched
    gb.expand()
    _layouts(gb, ts.layouts)
    _tileset(gb, ts)
    _blank_group(gb, ts.regions)
    _new_game(gb)
    return gb.finish("SEASONAL"), ts


def _layouts(gb, layouts):
    dictionary, streams = compress_layouts(layouts)
    base = 0x4000 + 0x1000 + 0x200
    table, data = bytearray(0x200), bytearray()
    for r, s in enumerate(streams):
        table[r * 2:r * 2 + 2] = ptr(0x200 + len(data))
        data += s
    blob = dictionary + table + data
    if len(blob) > 2 * BANK:
        raise ValueError("room layouts need more than two banks")
    gb.write(LAYOUT_BANK, 0x4000, blob[:BANK])
    gb.write(LAYOUT_BANK + 1, 0x4000, blob[BANK:])
    # roomLayoutGroupTable entry 4: large-room format, table and data pointers.
    gb.write(4, 0x4C4C + 8 * GROUP,
             bytes([0, LAYOUT_BANK]) + ptr(0x4000) + bytes([LAYOUT_BANK]) + ptr(base) + b"\0")


def _tileset(gb, ts):
    gfx = ts.gfx
    data = b"".join(ts.mappings(r) + bytes(ts.collision[r]) for r in range(len(REGION_PALETTES)))
    gb.write(TILESET_BANK, 0x4000, data)

    # Replaces the call to loadTilesetLayout in loadTilesetAndRoomLayout. For our
    # tilesets, copy mappings and collisions straight from ROM; each is $900 bytes.
    hook = bytes([
        0xFA, 0x23, 0xCD,                    # ld a,(wTilesetLayout)
        0xD6, MAPPING_INDEX,                 # sub MAPPING_INDEX
        0xDA, 0xB7, 0x36,                    # jp c,loadTilesetLayout
        0x47, 0x87, 0x87, 0x87, 0x80,        # ld b,a; a = a * 9
        0xC6, 0x40, 0x67, 0x2E, 0x00,        # add $40; ld h,a; ld l,0
        0x3E, TILESET_BANK,                  # ld a,TILESET_BANK
        0xE0, 0x97, 0xEA, 0x22, 0x22,        # setrombank
        0x3E, 0x03, 0xE0, 0x70,              # WRAM bank 3
        0x11, 0x00, 0xD0,                    # ld de,w3TileMappingData
        0x01, 0x00, 0x08,                    # ld bc,$0800
        0xCD, 0x72, 0x04,                    # call copyMemoryBc
        0x11, 0x00, 0xDB,                    # ld de,w3TileCollisions
        0x01, 0x00, 0x01,                    # ld bc,$0100
        0xCD, 0x72, 0x04,                    # call copyMemoryBc
        0xAF, 0xE0, 0x70, 0xC9,              # WRAM bank 0; ret
    ])
    gb.write_free(0, HOOK, hook)
    call = b"\xC4\xB7\x36"                   # call nz,loadTilesetLayout
    code = gb.read(0, 0x3836, 0x20)
    if code.count(call) != 1:
        raise ValueError("could not find the tileset loader")
    gb.write(0, 0x3836 + code.index(call), b"\xC4" + ptr(HOOK))

    # Custom tiles: one "unique graphics" entry per run of consecutive slots.
    runs = []
    for s in sorted(gfx):
        # Slots $80-$FF live at $8800, $00-$7F at $9000; do not join across them.
        if runs and s == runs[-1][-1] + 1 and s != 0x80:
            runs[-1].append(s)
        else:
            runs.append([s])
    addr = 0x8000 - 16 * len(gfx)
    header = bytearray()
    for i, run in enumerate(runs):
        dest = (0x9000 if run[0] < 0x80 else 0x8000) + run[0] * 16
        header += bytes([GFX_BANK]) + addr.to_bytes(2, "big") + (dest | 1).to_bytes(2, "big")
        header.append(len(run) - 1 | (0x80 if i < len(runs) - 1 else 0))
        data = b"".join(gfx[s] for s in run)
        gb.write_free(GFX_BANK, addr, data)
        addr += len(data)
    header_at = 0x8000 - len(header)
    gb.write_free(4, header_at, header)
    gb.write(4, 0x595E + 2 * UNIQUE_GFX_INDEX, ptr(header_at), expect=ptr(0x5884))

    for r, palette in enumerate(REGION_PALETTES):
        gb.write(4, 0x4C84 + 8 * (TILESET_INDEX + r), bytes([
            0x0F,                 # overworld collisions, not a dungeon
            0x01,                 # outdoors
            UNIQUE_GFX_INDEX,
            BASE_GFX,
            palette,
            MAPPING_INDEX + r,
            GROUP,                # layout group
            0x00,                 # animation
        ]))


def _blank_group(gb, regions):
    gb.write(4, 0x554C, bytes(TILESET_INDEX + r for r in regions))   # tileset per room
    gb.write(4, 0x4A4C, bytes([MUS_OVERWORLD]) * 0x80)         # music per room
    gb.write(1, 0x4D41, bytes(0x80))                           # dungeon properties
    gb.write(4, 0x6075, b"\0\0")                               # single tile changes
    gb.write(4, 0x6161, b"\0")                                 # room tile changers
    gb.write(4, 0x6770, b"\0")                                 # graphics changers
    gb.write(6, 0x75B8, b"\0")                                 # signs
    gb.write(4, 0x7907, bytes([0x80, 0, 0, 0]))                # warps: empty list
    # Object lists: point every room at a lone end marker.
    end = gb.read(0x11, 0x5F4B + 0x200, 0x2000 - 0x200).index(0xFF) + 0x5F4B + 0x200
    gb.write(0x11, 0x5F4B, ptr(end) * 0x80)


def _new_game(gb):
    # Extend the standard-game variable list, then point the table at it. Each
    # entry is the low byte of a $C6xx address and a value.
    def flag(n):
        return 0xCA + n // 8, 1 << n % 8
    flags = {}
    for n in (0x0A, 0x21, 0x2A):   # intro done, pregame intro done, Link summoned
        a, bit = flag(n)
        flags[a] = flags.get(a, 0) | bit
    old = gb.read(7, 0x419D, 11)
    if old[-1] != 0:
        raise ValueError("unexpected new-game variables")
    entries = old[:-1] + b"".join(bytes(kv) for kv in flags.items())
    # Respawn buffer: group, room, season, direction, y, x
    entries += bytes([0x2B, GROUP, 0x2C, START_ROOM, 0x2E, 2, 0x2F, START_Y, 0x30, START_X, 0])
    at = 0x7F80
    gb.write_free(7, at, entries)
    gb.write(7, 0x417A, ptr(at), expect=ptr(0x419D))
