"""Go into the nine levels one after the other and check the numbers on the map screen.

    python tools/check_labels.py nes.nes seasons.gbc build/seasonal.gbc [picture.png]

A level's number has to flash on its screen once Link has been inside, and not before: not when
he stands at the entrance, and not when he has just opened it. Between two flashes the screen's
own picture is there. Looks at both sets of graphics; QUEST=2 checks the second quest. Needs an
emulator, see emulator.py, and `pip install pillow`. Exits non-zero if a check fails.
"""
import sys
from multiprocessing import Pool

from check_secrets import LADDER, STEPS, Player, act
from playtest import QUEST
from seasonal import dungeons, mapscreen, options, secrets

LCDC, LEVELS = 0xFF40, range(1, 10)
X0, Y0 = mapscreen.X0, mapscreen.Y0
CYCLE, STEP = 64, 4                         # frames of the flashing, and how often to look


def square(picture, room):
    x, y = 8 * (X0 + room % 16), 8 * (Y0 + room // 16)
    return picture.crop((x, y, x + 8, y + 8))


def labels(picture):
    """Level -> room, read dot by dot."""
    out = {}
    for room in range(0x80):
        dots = square(picture, room).load()
        for n in LEVELS:
            found = {}
            for y, row in enumerate(mapscreen.label(n)):
                for x, kind in enumerate(row):
                    found.setdefault(kind, set()).add(dots[x, y])
            light, dark = found[mapscreen.LIGHT], found[mapscreen.DARK]
            if len(light) == len(dark) == 1 and sum(*light) > 600 and sum(*dark) < 100:
                out.setdefault(n, []).append(room)
    return out


class Visitor(Player):
    def map(self, look, away):
        """All that is seen on the map in one round of the flashing, with the cursor out of the way."""
        m = self.gb.memory
        m[options.LOOK] = look
        self.press("select", wait=90)
        for way in away:
            self.press(way, hold=2, wait=8)
        pictures = []
        for _ in range(CYCLE // STEP):
            self.gb.tick(STEP, True)
            pictures.append(self.gb.screen.image.convert("RGB").copy())
        self.press("b", wait=90)
        m[options.LOOK] = 0
        return pictures

    def walk_in(self, square):
        """Through the mouth or down the stairs, from any side that is open."""
        for button, (dy, dx) in STEPS.items():
            y, x = square[1] * 16 + 8 + dy, square[0] * 16 + 8 + dx
            if 0 < y < 0xB0 and not self.solid(y, x):
                self.peace()
                self.place(y, x)
                self.gb.button_press(button)
                self.gb.tick(30, True)
                self.gb.button_release(button)
                self.gb.tick(200, True)
                if self.state[1] >= 0x80:
                    return True
        return False


def run(args):
    roms, look, picture = args
    g = Visitor(roms)
    levels = dungeons.Levels(g.world)
    m, on = g.gb.memory, []
    g.gb.hook_register(mapscreen.BANK + (0x80 if QUEST == 2 else 0), mapscreen.LABELS,
                       lambda _: on.append(m[LCDC] >> 7), None)
    g.give(0x00, 0x05, 0x07, LADDER, 0x14)
    name = ("Seasons", "NES")[look]
    where = {cave: (room, kind, at) for room, (cave, kind, at, _) in g.entrances.items() if cave in LEVELS}
    hidden = {s[0]: s for s in secrets.secrets(g.world, g.ts) if s[1] != secrets.LYING}
    entered, opened = {}, 0

    def clear_way():
        """Presses that take the cursor to where it touches no level."""
        def path(to):
            dy, dx = (to >> 4) - (g.state[1] >> 4), (to & 15) - (g.state[1] & 15)
            return ["down" if dy > 0 else "up"] * abs(dy) + ["right" if dx > 0 else "left"] * abs(dx)
        free = [r for r in range(0x80) if all(max(abs((r >> 4) - (o >> 4)), abs((r & 15) - (o & 15))) > 1
                                              for o, _, _ in where.values())]
        return min(map(path, free), key=len)

    def flashes(what):
        nonlocal opened
        opened += 1
        pictures = g.map(look, clear_way())
        seen = [labels(p) for p in pictures]
        lit = [s for s in seen if s]
        g.check(f"{name}, {what}: levels {sorted(entered)} (got {lit[:1]})",
                all(s == entered for s in lit) and (len(lit) == len(seen) // 2 if entered else not lit))
        if picture and lit:
            pictures[seen.index(lit[0])].save(picture.replace(".png", f"_{name}.png"))
        return pictures, [p for p, s in zip(pictures, seen) if not s]           # all, and between two flashes

    flashes("at the start")
    for level in LEVELS:
        room, kind, at = where[level]
        g.go(room, *((0x88, 0x38) if kind == "flute" else (0x58, 0x78)))
        if kind != "open":
            act(g, *hidden[room][1:3])
            g.read()
        before, _ = flashes(f"at the way into Level {level}")
        g.check(f"{name}: into Level {level}", g.walk_in(at) and g.state[:2] == levels.start[level])
        g.read()
        entered[level] = [room]
        g.go(0x77, 0x58, 0x78)
        _, after = flashes(f"after Level {level}")
        after = {square(p, room).tobytes() for p in after}
        g.check(f"{name}: the picture under the {level} is still there",         # before, Link's marker flashed on it
                len(after) == 1 and after < {square(p, room).tobytes() for p in before})
    g.check(f"{name}: the screen is off when the numbers are loaded", len(on) == opened and not any(on))
    g.close()
    return g.results


def main():
    roms, picture = sys.argv[1:4], sys.argv[4] if len(sys.argv) > 4 else None
    with Pool(2) as pool:
        results = sum(pool.map(run, [(roms, look, picture) for look in (0, 1)]), [])
    for what, ok in results:
        print(("ok    " if ok else "FAIL  ") + what)
    failures = sum(not ok for _, ok in results)
    print(f"{len(results)} checks, {failures} failed")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
