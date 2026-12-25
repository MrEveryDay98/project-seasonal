"""Draw a whole level as the built ROM shows it, one room after another.

    python tools/dungeon_map.py build/seasonal.gbc LEVEL out.png

Every room is entered in the running game and photographed at its own size, 240x176
pixels, with its monsters and items but without Link; dark rooms are shown lit. Rooms
stand where the NES map has them, and the cellars stand to the right with their names.
"""
import multiprocessing
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from playtest import QUEST, TEXT_ACTIVE, Game  # noqa: E402

W, H, VIEW_W, VIEW_H, HUD = 240, 176, 160, 128, 16
HALF = 0x80 * (QUEST - 1)                              # first bank of the quest
SLOTS = {1: (1, 2, 3, 4, 5, 6, 7, 8, 9), 2: (1, 3, 2, 5, 4, 6, 8, 7, 9)}[QUEST]     # in order of number
PLANS, PROPERTIES = 0x4F41, {4: 0x4D41, 5: 0x4E41}      # in bank 1
CAMERA_Y, CAMERA_X, DISABLED, VISIBLE = 0xFFA8, 0xFFAA, 0xCCA4, 0xD01A
GAP, TITLE = 16, 24


def plan(rom, level):
    """The level's 8x8 floor plan, and its cellars."""
    with open(rom, "rb") as f:
        f.seek(0x4000 * HALF + PLANS + 0x80 * (level - 1))
        data = f.read(0x80)
    return [data[i:i + 8] for i in range(0, 0x40, 8)], [r for r in data[0x40:] if r]


def enter(g, group, room):
    for i, v in enumerate((0x80 | group, room, 0, 0x87, 3)):
        g.gb.memory[0xCC63 + i] = v
    g.unharmed(170)
    for _ in range(15):
        if not g.gb.memory[TEXT_ACTIVE]:
            break
        g.gb.tick(30, True)
        g.press("a", wait=15)
    g.unharmed(20)


def photograph(g):
    """Hold everything still and look at each corner of the room."""
    m, picture = g.gb.memory, Image.new("RGB", (W, H))
    for y, x in ((8, 8), (8, W - 8), (H - 8, 8), (H - 8, W - 8)):
        for _ in range(100):
            m[DISABLED] = 0xFF
            m[VISIBLE] = 0
            m[0xD00B], m[0xD00D] = y, x
            m[0xD02B] = 0x80                    # nothing hurts him
            g.gb.tick(1, True)
        view = g.gb.screen.image.convert("RGB").crop((0, HUD, VIEW_W, HUD + VIEW_H))
        picture.paste(view, (m[CAMERA_X], m[CAMERA_Y]))
    m[DISABLED] = 0
    return picture


def photographs(args):
    rom, keys = args
    g = Game(rom)
    g.new_game()
    for group, room in keys:
        if group in PROPERTIES:                 # light the dark ones
            at = PROPERTIES[group] + room
            g.gb.memory[HALF + 1, at] = g.gb.memory[HALF + 1, at] & 0x7F
    pictures = {}
    for key in keys:
        g.heal()
        enter(g, *key)
        if g.state[:2] != key:
            raise RuntimeError(f"cannot enter room {key[0]}:{key[1]:02x}")
        pictures[key] = photograph(g)
    g.close()
    return pictures


def main():
    rom, level, out = sys.argv[1], SLOTS[int(sys.argv[2]) - 1], sys.argv[3]
    group = 4 if level < 7 else 5
    rows, cellars = plan(rom, level)
    at = {(group, r): (x, y) for y, row in enumerate(rows) for x, r in enumerate(row) if r}
    left, top = min(x for x, _ in at.values()), min(y for _, y in at.values())
    width, height = max(x for x, _ in at.values()) - left + 1, max(y for _, y in at.values()) - top + 1
    keys = list(at) + [(group + 2, r) for r in cellars]
    n = os.cpu_count()
    with multiprocessing.Pool(n) as pool:
        pictures = {k: p for part in pool.map(photographs, [(rom, keys[i::n]) for i in range(n)])
                    for k, p in part.items()}
    step = H + TITLE
    fits = max(1, height * H // step)
    columns = -(-len(cellars) // fits)
    im = Image.new("RGB", (width * W + columns * (W + GAP), max(height * H, step)))
    for key, (x, y) in at.items():
        im.paste(pictures[key], ((x - left) * W, (y - top) * H))
    draw, font = ImageDraw.Draw(im), ImageFont.load_default(14)
    for i, r in enumerate(cellars):
        x, y = width * W + GAP + i // fits * (W + GAP), i % fits * step
        draw.text((x + 2, y + 3), f"Cellar {r & 0x7F:02X}", "white", font)
        im.paste(pictures[group + 2, r], (x, y + TITLE))
    im.save(out)


if __name__ == "__main__":
    main()
