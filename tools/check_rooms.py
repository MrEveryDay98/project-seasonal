"""Load all 128 overworld rooms in the running game and compare them with the
NES map; optionally draw the map from the game's own video memory.

    python tools/check_rooms.py NES_ROM SEASONS_ROM build/seasonal.gbc [map.png]
"""
import os
import sys

from PIL import Image

sys.path[:0] = [os.path.dirname(__file__), os.path.join(os.path.dirname(__file__), "..")]
from playtest import GROUP, Game  # noqa: E402
from seasonal.gbrom import GbRom  # noqa: E402
from seasonal.nesrom import NesRom  # noqa: E402
from seasonal.tileset import CAVE, Tileset  # noqa: E402
from seasonal.world import World  # noqa: E402

WARP = 0xCC63   # wWarpDestGroup, room, transition, position, transition2
SCROLL_COLLISION = 0xCE00


def palettes(game):
    m = game.gb.memory
    out = []
    for p in range(8):
        colors = []
        for c in range(4):
            v = 0
            for b in (0, 1):
                m[0xFF68] = p * 8 + c * 2 + b
                v |= m[0xFF69] << 8 * b
            colors.append(tuple((v >> s & 31) * 255 // 31 for s in (0, 5, 10)))
        out.append(colors)
    return out


def draw_room(game, layout, im, at):
    """Draw a loaded room from the game's metatile table, tiles and palettes."""
    m = game.gb.memory
    # PyBoy exposes banked memory as memory[bank, address].
    vram, mapping, pal = bytes(m[1, 0x8000:0x9800]), bytes(m[3, 0xD000:0xD800]), palettes(game)
    cache = {}
    for n, i in enumerate(layout):
        if n % 16 == 15:
            continue
        if i not in cache:
            t = cache[i] = Image.new("RGB", (16, 16))
            for q in range(4):
                s, a = mapping[i * 8 + q], mapping[i * 8 + 4 + q]
                base = s * 16 if s >= 0x80 else 0x1000 + s * 16
                for y in range(8):
                    for x in range(8):
                        sy, sx = 7 - y if a & 0x40 else y, 7 - x if a & 0x20 else x
                        c = vram[base + sy * 2] >> 7 - sx & 1 \
                            | (vram[base + sy * 2 + 1] >> 7 - sx & 1) << 1
                        t.putpixel((q % 2 * 8 + x, q // 2 * 8 + y), pal[a & 7][c])
        im.paste(cache[i], (at[0] + n % 16 * 16, at[1] + n // 16 * 16))


def main():
    world = World(NesRom.load(sys.argv[1]))
    ts = Tileset(world, GbRom.load(sys.argv[2]))
    g = Game(sys.argv[3])
    g.new_game()
    m = g.gb.memory
    picture = Image.new("RGB", (16 * 15 * 16, 8 * 11 * 16)) if len(sys.argv) > 4 else None
    bad = 0
    for room in range(0x80):
        for i, v in enumerate((0x84, room, 0, 0x55, 3)):
            m[WARP + i] = v
        for _ in range(40):
            g.gb.tick(10, False)
            if m[GROUP + 3] == room and m[WARP + 4] == 0:
                break
        g.gb.tick(40, False)
        if picture:
            draw_room(g, ts.layouts[room], picture, (room % 16 * 240, room // 16 * 176))
        problems = []
        if m[GROUP + 3] != room:
            problems.append(f"loaded {m[GROUP + 3]:02x}")
        if g.layout() != ts.layouts[room]:
            problems.append("layout differs")
        grid = world.overworld_room(room)["grid"]
        for y in range(11):
            for x in range(15):
                want = not world.square_walkable_ow(grid[y][x + 1]) or ts.grid[room][y][x] == CAVE
                if g.solid(y * 16, x * 16) != want:
                    problems.append(f"collision at {x},{y}")
        if problems:
            bad += 1
            print(f"room {room:02x}: {', '.join(problems[:4])}")
    if picture:
        picture.save(sys.argv[4])
    print(f"{128 - bad} of 128 rooms match")
    g.close()
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
