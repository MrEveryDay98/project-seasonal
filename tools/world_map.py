"""Draw the whole overworld as the built ROM shows it, with its monsters.

    python tools/world_map.py NES build/seasonal.gbc out.png

Every screen is entered in the running game and photographed once its monsters are up.
The game picks an open square for each at random, so the places differ from visit to
visit; which ones and how many is written above each screen.
"""
import multiprocessing
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from playtest import Game, QUEST  # noqa: E402
from dungeon_map import H, W, photograph  # noqa: E402
sys.path.insert(0, __file__.rsplit("/", 2)[0])
from seasonal.world import World  # noqa: E402
from seasonal.nesrom import NesRom  # noqa: E402

STRIP = 18
NAMES = {
    0x01: "blue Lynel", 0x02: "red Lynel", 0x03: "blue Moblin", 0x04: "red Moblin",
    0x07: "red Octorok", 0x08: "fast red Octorok", 0x09: "blue Octorok", 0x0A: "fast blue Octorok",
    0x0D: "blue Tektite", 0x0E: "red Tektite", 0x0F: "blue Leever", 0x10: "red Leever",
    0x1A: "Peahat", 0x21: "Ghini", 0x1F: "falling rocks", 0x2F: "fairy"}
ZORA, STATUE, LEEVER = 0x08, 0x1D, 0x0B
ENEMIES = range(0xD080, 0xE080, 0x100)


def up(m):
    """Monsters that can be seen now."""
    return sum(1 for a in ENEMIES if m[a] and m[a + 1] != STATUE and m[a + 0x1A] & 0x80)


def photographs(args):
    rom, rooms = args
    g, out = Game(rom), {}
    g.new_game()
    m = g.gb.memory
    state = os.path.join(g.dir, "state")
    for room in rooms:
        g.heal()
        g.warp(room)
        if g.state[1] != room:
            raise RuntimeError(f"cannot enter screen {room:02x}")
        zora = any(m[a] and m[a + 1] == ZORA for a in ENEMIES)
        best, stood = -1, g.state[2:]
        leevers = any(m[a] and m[a + 1] == LEEVER for a in ENEMIES)
        for i in range(60):                    # some stay under ground or water for a while
            g.heal()
            if leevers:                        # these come up for someone who walks about
                if i % 4 == 0:                 # but not off the screen
                    m[0xD00B], m[0xD00D] = stood
                g.press("right" if i % 8 < 4 else "left", hold=5, wait=0)
            else:
                g.gb.tick(5, True)
            n = up(m)
            if n > best and g.state[1] == room:
                best = n
                with open(state, "wb") as f:
                    g.gb.save_state(f)
        with open(state, "rb") as f:
            g.gb.load_state(f)
        out[room] = photograph(g), zora
        if g.state[1] != room:
            raise RuntimeError(f"left screen {room:02x} while it was photographed")
        with open(state, "rb") as f:
            g.gb.load_state(f)
    g.close()
    return out


def caption(monsters, zora):
    parts = []
    for kind in dict.fromkeys(monsters):
        n = monsters.count(kind)
        name = NAMES[kind]
        parts.append(name if kind in (0x1F, 0x2F) else f"{n} {name}{'s' if n > 1 else ''}")
    return ", ".join(parts + ["Zora"] * zora)


def main():
    nes, rom, out = sys.argv[1:4]
    world = World(NesRom.load(nes), QUEST)
    n = os.cpu_count()
    with multiprocessing.Pool(n) as pool:
        found = {k: v for part in pool.map(photographs, [(rom, range(i, 128, n)) for i in range(n)])
                 for k, v in part.items()}
    im = Image.new("RGB", (16 * W, 8 * (H + STRIP)))
    draw, fonts = ImageDraw.Draw(im), [ImageFont.load_default(n) for n in (12, 10, 9, 8, 7)]
    for room, (picture, zora) in found.items():
        x, y = room % 16 * W, room // 16 * (H + STRIP)
        draw.text((x + 4, y + 2), f"{'ABCDEFGHIJKLMNOP'[room % 16]}{room // 16 + 1}", "yellow", fonts[0])
        text = caption(world.overworld_room(room)["monsters"], zora)
        font = next((f for f in fonts if f.getlength(text) < W - 30), fonts[-1])
        draw.text((x + 26, y + 2), text, "white", font)
        im.paste(picture, (x, y + STRIP))
    im.save(out)


if __name__ == "__main__":
    main()
