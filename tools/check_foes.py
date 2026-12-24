"""Fight every kind of dungeon monster in the built ROM.

    python tools/check_foes.py nes.nes build/seasonal.gbc [pictures.png] [--only NN,NN]

Goes to the first room of the levels that has the monster, checks that it is there,
moves and hurts Link, beats it with what an NES player would use (the sword, bombs
for Dodongo, arrows for Gohma, the flute and the sword for Digdogger, the sword and
a silver arrow for Ganon), and checks that the room then counts as empty. Bosses
have to stop their music, set the room's flag and stay away afterwards, and must
not be hurt by the wrong weapon. Runs on all processors. Exits non-zero if a check
fails.
"""
import io
import multiprocessing
import os
import sys

sys.path[:0] = [os.path.dirname(__file__), os.path.join(os.path.dirname(__file__), "..")]
from check_dungeons import ENEMIES, Dungeon  # noqa: E402
from playtest import HEALTH, ITEM_B, LAYOUT, LINK_X, LINK_Y, QUEST, SWORD_LEVEL, TEXT_ACTIVE  # noqa: E402
from seasonal.dungeons import LAVA, SPITTING, WATER, Levels  # noqa: E402
from seasonal.foes import DUNGEON_KINDS, STATUE, WALLMASTER  # noqa: E402
from seasonal.items import ARROWS, BOW, SILVER_ARROWS  # noqa: E402
from seasonal.nesrom import NesRom  # noqa: E402
from seasonal.world import World  # noqa: E402

ITEM_A, FACING, MUSIC, LEVEL_MUSIC = 0xC681, 0xD008, 0xCC51, 0xCC62
OWNED, RUPEES, SHUT = 0xC692, 0xC6A5, 0xCCAD
BOMBS, FLUTE = 3, 0x0E
SWORD, SHOTS, FEED, BLOW, GANON = "sword", "arrows", "bombs", "flute", "ganon"
WAY = {0x31: FEED, 0x32: FEED, 0x33: SHOTS, 0x34: SHOTS, 0x38: BLOW, 0x39: BLOW, 0x3E: GANON}
BOSSES = {0x31, 0x32, 0x33, 0x34, 0x38, 0x39, 0x3A, 0x3B, 0x3C, 0x3D, 0x3E, 0x41,
          0x42, 0x43, 0x44, 0x45, 0x47, 0x48}
COUNTED = {k.id for k in DUNGEON_KINDS.values() if k.counts}
QUIET = {0x41}                              # no boss to Seasons: no music, comes back
FIREBALL = 0x31
STILL = {0x37, 0x3F, 0x40}
CLINGING = 0x0D                             # what a Gel does instead of hurting
FRAMES = 9000                               # at most, for a fight


class Arena(Dungeon):
    @property
    def m(self):
        return self.gb.memory

    def foes(self, ids):
        return [a for a in range(0xD080, 0xE080, 0x100) if self.m[a] and self.m[a + 1] in ids]

    def own(self, treasure):
        self.m[OWNED + treasure // 8] |= 1 << treasure % 8

    def hold(self, item):
        self.m[ITEM_B] = item

    def stand(self, y, x, facing):
        self.m[LINK_Y], self.m[LINK_X], self.m[FACING] = y, x, facing

    def beside(self, a, distance):
        """Stand in front of a monster, below it if there is room, facing it. Not in lava,
        if there is any other side."""
        y, x = self.m[a + 0x0B], self.m[a + 0x0D]
        sides = [(y + distance, x, 0), (y - distance, x, 2), (y, x + distance, 3), (y, x - distance, 1)]
        if y + distance > 0x98:
            sides[:2] = sides[1::-1]
        dry = [s for s in sides if 0x18 <= s[0] <= 0x98 and 0x18 <= s[1] <= 0xD8
               and self.m[LAYOUT + (s[0] & 0xF0 | s[1] >> 4)] not in WATER + LAVA]
        self.stand(*(dry or sides)[0])

    def at(self, a):
        return self.m[a + 0x0B], self.m[a + 0x0D]

    def health(self, ids):
        return sum(self.m[a + 0x29] for a in self.foes(ids))


def alone(g, ids):
    """Take the other kinds in the room away."""
    for a in range(0xD080, 0xE080, 0x100):
        if g.m[a] and g.m[a + 1] not in ids:
            if g.m[a + 1] in COUNTED and g.m[ENEMIES]:
                g.m[ENEMIES] -= 1
            for i in range(0x40):
                g.m[a + i] = 0


def targets(g, ids):
    """Monsters that can be hit now, the weakest first."""
    m = g.m
    can = [a for a in g.foes(ids) if m[a + 0x24] & 0x80 and m[a + 0x29] and not m[a + 0x2B]
           and (m[a + 0x1A] & 0x80 or m[a + 1] == 0x04) and 0x10 < m[a + 0x0B] < 0xA4 and 0x0C < m[a + 0x0D] < 0xE4]
    return sorted(can, key=lambda a: (m[a + 0x25] == 0x09, m[a + 0x29], a))


def swing(g, a):
    g.hold(5)
    g.beside(a, 14)
    g.press("b", hold=3, wait=11)


def shoot(g, a):
    g.hold(BOW)
    g.m[RUPEES] = 0x50
    g.beside(a, 30)
    g.press("b", hold=3, wait=17)


def feed(g, a):
    """Put a bomb down in Dodongo's way and leave."""
    m = g.m
    if m[a + 4] not in (10, 11):
        g.gb.tick(4, True)
        return
    side = (m[a + 9] + 4 >> 3) & 3
    dy, dx = ((-1, 0), (0, 1), (1, 0), (0, -1))[side]
    y, x = m[a + 0x0B] + 34 * dy, m[a + 0x0D] + 34 * dx
    if not (0x24 <= y <= 0x8C and 0x24 <= x <= 0xCC):
        g.stand(0x90 if m[a + 0x0B] < 0x58 else 0x20, 0x78, 0)      # or it stays in its corner
        g.gb.tick(4, True)
        return
    g.hold(BOMBS)
    m[0xC6AA] = m[0xC6AB] = 8
    g.stand(y, x, side ^ 2)
    g.press("b", hold=2, wait=20)            # lifts it
    g.press("b", hold=2, wait=14)            # and throws it at the feet of Dodongo
    g.stand(0x20 if y > 0x58 else 0x90, 0x78, 0)
    g.gb.tick(90, True)


def fight(g, number, ids, left, frames=FRAMES):
    """Until no more than `left` is counted. Returns whether that worked."""
    m, way, start = g.m, WAY.get(number, SWORD), g.gb.frame_count
    shot = start
    while g.gb.frame_count - start < frames:
        if m[ENEMIES] <= left:
            return True
        g.heal()
        if g.gb.frame_count - shot > 90 and len(g.shots) < 3:
            g.shot()
            shot = g.gb.frame_count
        foes = targets(g, ids)
        if way == BLOW and foes and m[foes[0] + 0x25] == 0x09:
            m[ITEM_A] = FLUTE
            m[0xC6AF] = 1
            g.stand(0x90, 0x78, 0)
            g.press("a", wait=150)
        elif not foes:
            g.gb.tick(4, True)
        elif way == FEED:
            feed(g, foes[0])
        elif way == SHOTS or way == GANON and m[foes[0] + 0x25] == 0x42:
            shoot(g, foes[0])
        else:
            swing(g, foes[0])
    return False


def check_kind(g, number, key):
    m, kind = g.m, DUNGEON_KINDS[number]
    name = f"{number:02X} {kind.name} in {key[0]}:{key[1]:02x}"
    ids = {kind.id} | {0x75: {0x32}, 0x34: {0x43}, 0x76: {0x77}}.get(kind.id, set())
    boss = number in BOSSES - QUIET
    g.shots = []
    g.heal()
    g.enter(*key)
    g.close_text()
    if kind.id == WALLMASTER:                # comes when Link is by the wall
        g.stand(0x20, 0x68, 0)
        g.gb.tick(200, True)
    if not g.check(f"{name}: it is there", g.foes({kind.id})):
        return
    if kind.name == "Zelda":                 # to reach her is to win: see play_through.py
        quiet = not m[TEXT_ACTIVE]
        g.stand(0x68, 0x78, 0)
        g.gb.tick(150, True)
        g.check(f"{name}: she thanks Link when he comes to her", quiet and m[TEXT_ACTIVE])
        g.check(f"{name}: she stays", g.foes({0x76}))
        return
    count = m[ENEMIES]
    if kind.counts:
        g.check(f"{name}: it counts", count)
    alone(g, ids)

    before = {a: g.at(a) for a in g.foes(ids)}
    if number not in STILL:
        if kind.id == 0x0E:                  # traps wait for Link to cross their way
            a = g.foes(ids)[0]
            g.stand(m[a + 0x0B], 0x78, 0)
        moved = False
        for _ in range(60):
            g.gb.tick(5, True)
            g.heal()
            moved = moved or any(g.at(a) != p for a, p in before.items())
        g.check(f"{name}: it moves", moved)

    hurt = False
    for _ in range(240):
        foes = targets(g, ids) if kind.id not in (0x15, 0x0E) else g.foes(ids)
        m[0xD02B] = 0
        if foes:
            g.stand(*g.at(foes[-1]), 0)
        g.gb.tick(3, True)
        hurt = (m[HEALTH] < m[HEALTH + 1] or m[0xD02B] or g.state[:2] != key
                or kind.id == 0x43 and any(m[a + 4] == CLINGING for a in g.foes(ids))
                or kind.id in (WALLMASTER, 0x24) and foes and not m[0xD01A] & 0x80
                or kind.id == 0x15 and m[0xCC89])
        if hurt or not g.foes(ids):
            break
    g.check(f"{name}: it hurts", hurt)
    g.gb.tick(30, True)
    g.heal()
    if g.state[:2] != key or kind.id in (WALLMASTER, 0x24):      # carried away, or swallowed
        g.enter(*key)
        g.stand(0x20, 0x68, 0)
        g.gb.tick(200, True)
        alone(g, ids)
    if not kind.counts:
        return

    if WAY.get(number) in (SHOTS, FEED) or number in (0x38, 0x39):
        full = g.health(ids)
        for _ in range(6):
            if foes := targets(g, ids):
                swing(g, foes[0])
            g.gb.tick(20, True)
            g.heal()
        g.check(f"{name}: the sword does nothing", g.health(ids) == full)
    left = int("block" in g.levels.places[key])      # a block to push counts as one more
    won = fight(g, number, ids, left)
    if not g.check(f"{name}: it can be beaten ({m[ENEMIES]} left, health {g.health(ids)}, "
                   f"{[(hex(f[0]), *f[1:]) for f in g.monsters()]})", won):
        g.shot()
        return
    g.gb.tick(60, True)
    g.check(f"{name}: nothing is left of it", not g.foes(ids))
    if boss:
        g.gb.tick(60, True)
        g.shot()
        g.check(f"{name}: the level's music plays", m[MUSIC] == m[LEVEL_MUSIC])
        g.check(f"{name}: the room knows", g.flags() & 0x80)
        g.close_text()
        g.enter(*key)
        g.check(f"{name}: it does not come back", not g.foes(ids) and m[ENEMIES] <= left)
        g.check(f"{name}: no boss music either", m[MUSIC] == m[LEVEL_MUSIC])


def check_statues(g, key):
    """The statues of a room shoot, and that hurts."""
    m, name = g.m, f"statues in {key[0]}:{key[1]:02x}"
    g.heal()
    g.enter(*key)
    alone(g, {STATUE})
    shots = hurt = False
    for _ in range(300):
        g.gb.tick(4, True)
        fly = [a for a in range(0xD0C0, 0xE0C0, 0x100) if m[a] and m[a + 1] == FIREBALL]
        shots = shots or bool(fly)
        if fly:
            g.stand(*g.at(fly[0]), 0)
        hurt = hurt or m[HEALTH] < m[HEALTH + 1]
    g.check(f"{name}: they shoot", shots)
    g.check(f"{name}: it hurts", hurt)


def check_doorways(g):
    """A Moldorm that gets into a doorway comes out again, whichever way it flies."""
    m, tried, caught = g.m, 0, []
    for key, room in sorted(g.levels.rooms.items()):
        if 0x41 not in room["monsters"] or key not in g.levels.places:
            continue
        g.enter(*key)
        g.close_text()
        heads = [a for a in g.foes({0x4F}) if m[a + 2] == 1]
        grid = g.levels.layouts[key]                    # Link out of the way, not on the stairs
        at = min((p for p in range(0x11, 0x9E) if 0 < p & 15 < 14 and grid[p] == 0xA0),
                 key=lambda p: abs((p >> 4) - 3) + abs((p & 15) - 3))
        g.stand(at & 0xF0 | 8, (at & 15) << 4 | 8, 0)
        start = io.BytesIO()
        g.gb.save_state(start)
        for y, x in (0x08, 0x78), (0xA8, 0x78), (0x58, 0x08), (0x58, 0xE8):
            if m[0xCE00 + (y & 0xF0 | x >> 4)]:         # wRoomCollisions: this side is shut
                continue
            for angle in range(0, 32, 2):
                for off in -2, 2:
                    start.seek(0)
                    g.gb.load_state(start)
                    for a in heads:
                        m[a + 0x0B], m[a + 0x0D] = (y, x + off) if x == 0x78 else (y + off, x)
                        m[a + 0x09] = angle
                    for _ in range(20):
                        g.heal()
                        g.gb.tick(16, True)
                    tried += 1
                    if not all(0x10 <= m[a + 0x0B] < 0xA0 and 0x10 <= m[a + 0x0D] < 0xE0 for a in heads):
                        caught.append((*key, y, x, angle, off))
    g.check(f"41 Moldorm: out of the doorway again {len(caught)} not, of {tried} {caught[:3]}", tried and not caught)


def run(args):
    nes, rom, jobs = args
    g = Arena(rom, Levels(World(NesRom.load(nes), QUEST)))
    m = g.m
    m[SWORD_LEVEL], m[HEALTH + 1] = 2, 64
    for treasure in (5, BOMBS, FLUTE, BOW, ARROWS, SILVER_ARROWS):
        g.own(treasure)
    m[ITEM_B] = 5
    pictures = []
    for number, key in jobs:
        if number == STATUE:
            check_statues(g, key)
            continue
        if number == 0x41:                      # before any of them is beaten: it stays away then
            check_doorways(g)
        check_kind(g, number, key)
        pictures.append((number, g.shots))
    g.close()
    return g.failures, g.seen, pictures


def main():
    args, only = sys.argv[1:], None
    if "--only" in args:
        i = args.index("--only")
        only = {int(n, 16) for n in args[i + 1].split(",")}
        del args[i:i + 2]
    nes, rom, picture = args[0], args[1], args[2] if len(args) > 2 else None
    levels = Levels(World(NesRom.load(nes), QUEST))
    where = {}
    for key in sorted(levels.rooms, key=lambda k: levels.level_of[k]):
        for number in levels.rooms[key]["monsters"]:
            if number in DUNGEON_KINDS:
                where.setdefault(number, key)
        if levels.rooms[key]["layout"] in SPITTING:
            where.setdefault(STATUE, key)
    jobs = [(n, k) for n, k in where.items() if only is None or n in only]
    # The long fights first, then share the rest out
    jobs.sort(key=lambda j: (j[0] not in BOSSES, j[0]))
    with multiprocessing.Pool() as pool:
        results = pool.map(run, [(nes, rom, jobs[i:i + 2]) for i in range(0, len(jobs), 2)], 1)
    failures = [f for r in results for f in r[0]]
    print("\n".join("FAIL  " + f for f in failures))
    print(f"{len(jobs)} kinds, {sum(r[1] for r in results) - len(failures)} checks passed, "
          f"{len(failures)} failed")
    if picture:
        from PIL import Image
        rows = sorted((n, shots) for r in results for n, shots in r[2] if shots)
        im = Image.new("RGB", (160 * 8, 144 * ((len(rows) + 1) // 2)))
        for i, (_, shots) in enumerate(rows):
            for j, s in enumerate(shots[:4]):
                im.paste(s, ((i % 2 * 4 + j) * 160, i // 2 * 144))
        im.save(picture)
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
