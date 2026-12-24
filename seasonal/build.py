"""Build the GBC ROM.

The NES overworld takes over Seasons' room group 4 (rooms $00-$7F). It has large
rooms, and every per-room table is indexed by group, so the original contents of
those rooms can be blanked in place. New data goes into banks $40 and up.
"""
from . import (bossart, caves, crash, damage, dungeons, enemies, foes, items, mapscreen, music, neslook,
               nessprites, options, quests, second, secrets, shield, stab, story, title, walk)
from . import settings as settings_screen
from .asm import assemble
from .caves import write_layouts
from .gbrom import GbRom
from .tileset import BASE_GFX, REGION_PALETTES, Tileset, compress_layouts
from .world import World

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


def build(rom, seasons_path, boss_art=None, settings=None, tell=lambda done, what: None, alone=False):
    """The whole game, with both quests, from a NesRom and the path of Oracle of Seasons.
    Returns the ROM and the tileset of the first quest.
    `boss_art`: options for bossart.choose(). The extra ROMs in it lend pictures of
    items, too. `settings`: what a new cartridge starts with, see options.py.
    `alone`: only the first quest, in 2 MB, where banks are set just as Seasons does it.
    `tell` hears how far it is, from 0 to 1, and what is being made."""
    if alone:
        gb, ts = build_quest(World(rom, 1), seasons_path, boss_art, settings, tell, alone=True)
        crash.number(gb)
        return gb.finish("SEASONAL"), ts
    first, ts = build_quest(World(rom, 1), seasons_path, boss_art, settings,
                            lambda done, what: tell(done / 2, what))
    second, _ = build_quest(World(rom, 2), seasons_path, boss_art, settings,
                            lambda done, what: tell((1 + done) / 2, f"Second Quest: {what[0].lower() + what[1:]}"))
    both = quests.join(first, second)
    crash.number(both)
    return both.finish("SEASONAL"), ts


def build_quest(world, seasons_path, boss_art, settings, tell, alone=False):
    """One of the quests as a game of its own."""
    boss_art = boss_art or {}
    tell(0, "Reading Hyrule from your NES game")
    gb = GbRom.load(seasons_path)
    art = bossart.choose(world.rom, gb, **boss_art)
    ts = Tileset(world, gb)       # reads art, so before anything is patched
    ts.boss_art = art
    gb.expand()
    tell(.09, "Laying out the overworld")
    write_layouts(gb, GROUP, LAYOUT_BANK, *compress_layouts(ts.layouts))
    _tileset(gb, ts)
    _blank_group(gb, ts.regions)
    ts.borrowed = items.install(gb, world.rom, boss_art.get("ages"), boss_art.get("awakening"))
    tell(.14, "Hiding the secrets")
    secrets.install(gb, world, ts)
    caves.install(gb, world, ts)
    enemies.install(gb, world, ts)
    tell(.22, "Building the nine levels")
    levels = dungeons.install(gb, world, ts)
    foes.install(gb, *art)
    if world.quest == 2:
        second.install(gb)
    damage.install(gb, world.rom)
    tell(.28, "Drawing the map")
    mapscreen.install(gb, world, ts, levels.start)
    tell(.32, "Writing down the music")
    ts.sound_labels, tracks = music.install(gb, world.rom, boss_art.get("ages"), boss_art.get("awakening"))
    screen = settings_screen.install(gb, options.install(gb, settings, dict(music=tracks)))
    settings_screen.on_sound_change(gb, screen, music.soundcode.BANK, ts.sound_labels)
    shield.install(gb)
    stab.install(gb)
    walk.install(gb)
    tell(.48, "Painting the title screen")
    story.install(gb, world.rom)
    title.install(gb, world.rom)
    tell(.5, "Adding Zelda 1's graphics")
    neslook.install(gb, world, ts, levels)
    tell(.91, "Adding Zelda 1's characters")
    nessprites.install(gb, world, dungeons.monsters(world))
    _new_game(gb)
    quests.install(gb)
    crash.guard(gb)
    if not alone:
        quests.one_way(gb)
    crash.install(gb, 128 if alone else 256)
    return gb, ts


def _tileset(gb, ts):
    gfx = ts.gfx
    data = b"".join(ts.mappings(r) + bytes(ts.collision[r]) + bytes(ts.open_collision(r))
                    for r in range(len(REGION_PALETTES)))
    gb.write(TILESET_BANK, 0x4000, data)

    # Replaces the call to loadTilesetLayout in loadTilesetAndRoomLayout. For our
    # tilesets, copy mappings and collisions straight from ROM; each is $A00 bytes, for the
    # collisions come twice: the NES look has no cacti to walk into.
    set_bank = gb.read(0, 0, 0x3F00).index(b"\xE0\x97\xEA\x22\x22\xC9")
    hook = bytes([
        0xFA, 0x23, 0xCD,                    # ld a,(wTilesetLayout)
        0xD6, MAPPING_INDEX,                 # sub MAPPING_INDEX
        0xDA, 0xB7, 0x36,                    # jp c,loadTilesetLayout
        0x47, 0x87, 0x87, 0x80, 0x87,        # ld b,a; a = a * 10
        0xC6, 0x40, 0x67, 0x2E, 0x00,        # add $40; ld h,a; ld l,0
        0x3E, TILESET_BANK,                  # ld a,TILESET_BANK
        0xCD, *ptr(set_bank),                # setrombank
        0x3E, 0x03, 0xE0, 0x70,              # WRAM bank 3
        0x11, 0x00, 0xD0,                    # ld de,w3TileMappingData
        0x01, 0x00, 0x08,                    # ld bc,$0800
        0xCD, 0x72, 0x04,                    # call copyMemoryBc: leaves bc and a at 0
        0xFA, *ptr(options.LOOK),            # ld a,(wLook)
        0x84, 0x67,                          # add h; ld h,a
        0x16, 0xDB, 0x04,                    # ld d,>w3TileCollisions; ld bc,$0100
        0xCD, 0x72, 0x04,                    # call copyMemoryBc
        0xE0, 0x70, 0xC9,                    # WRAM bank 0; ret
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
            0x02,                 # animation: lakes and waterfalls
        ]))


def _blank_group(gb, regions):
    # Warps and object lists are written by caves.py.
    gb.write(4, 0x554C, bytes(TILESET_INDEX + r for r in regions))   # tileset per room
    gb.write(4, 0x4A4C, bytes([MUS_OVERWORLD]) * 0x80)         # music per room
    gb.write(1, 0x4D41, bytes(0x80))                           # dungeon properties
    gb.write(4, 0x6075, b"\0\0")                               # single tile changes
    gb.write(4, 0x6161, b"\0")                                 # room tile changers
    gb.write(4, 0x6770, b"\0")                                 # graphics changers
    gb.write(6, 0x75B8, b"\0")                                 # signs
    for at in 0x4FAF, 0x5098:                                  # treasure chests, both groups:
        gb.write(0x15, at, b"\xFF")                            # they show once an item is taken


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
    # As on the NES, a saved game goes on at the entrance of the level, or at the start if
    # it was saved on the overworld or in one of its caves. The same goes for dying. This
    # takes the place of a check for a shop that only a Game Boy Advance could enter.
    code, _ = assemble(f"""
    ld a,($C62C)            ; the room; those of the levels are from $80 on
    rlca
    jr c,done
    ld hl,$C62B
    ld a,{GROUP}
    ld (hl+),a
    ld a,{START_ROOM}
    ld (hl+),a
    inc l
    ld a,2                  ; facing down
    ld (hl+),a
    ld a,{START_Y}
    ld (hl+),a
    ld (hl),{START_X}
done:""", 0x57D1)
    gb.write(1, 0x57D1, code.ljust(0x57F8 - 0x57D1, b"\0"),
             expect=bytes.fromhex("F096073822212BC62A6E6701AF03"))
