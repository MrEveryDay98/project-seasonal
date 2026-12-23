"""Can the 16-column overworld lose one edge column to fit a 15-column room?

Dropping the same edge column everywhere keeps north/south neighbours aligned,
so only side-to-side crossings, paths within a room, and squares that sit in
the dropped column can break. Walkability is judged per 16x16 square, ignoring
items such as the raft and ladder, and with secrets unopened.
"""
from .world import COLS, ROWS


def _components(walk):
    comp, n = {}, 0
    for y in range(ROWS):
        for x in range(len(walk[0])):
            if walk[y][x] and (x, y) not in comp:
                todo = [(x, y)]
                comp[x, y] = n
                while todo:
                    cx, cy = todo.pop()
                    for q in ((cx+1, cy), (cx-1, cy), (cx, cy+1), (cx, cy-1)):
                        if (0 <= q[0] < len(walk[0]) and 0 <= q[1] < ROWS
                                and walk[q[1]][q[0]] and q not in comp):
                            comp[q] = n
                            todo.append(q)
                n += 1
    return comp


def _partition_changed(before, after, shift):
    """Did any two squares surviving the crop stop being connected?"""
    seen = {}
    for (x, y), c in after.items():
        seen.setdefault(before[x + shift, y], set()).add(c)
    return any(len(v) > 1 for v in seen.values())


def analyse(world, drop):
    assert drop in (0, COLS - 1)
    shift = 1 if drop == 0 else 0
    rooms = [world.overworld_room(r) for r in range(0x80)]
    walk = [[[world.square_walkable_ow(s) for s in row] for row in r["grid"]] for r in rooms]
    crop = [[row[shift:shift + COLS - 1] for row in w] for w in walk]
    report = dict(drop=drop, lost=[], gained=[], split=[], special=[], entrance=[])
    for r in range(0x80):
        if r % 16 != 15:
            old = {y for y in range(ROWS) if walk[r][y][-1] and walk[r+1][y][0]}
            new = {y for y in range(ROWS) if crop[r][y][-1] and crop[r+1][y][0]}
            if old - new:
                report["lost"].append(dict(room=r, rows=sorted(old - new), closed=not new))
            if new - old:
                report["gained"].append(dict(room=r, rows=sorted(new - old), opened=not old))
        if _partition_changed(_components(walk[r]), _components(crop[r]), shift):
            report["split"].append(r)
        for x, y, what in rooms[r]["special"]:
            if x == drop:
                report["special"].append(dict(room=r, y=y, what=what))
        for y in range(ROWS):
            sq = rooms[r]["grid"][y][drop]
            if sq[0] == 0x70 or sq == (0x24,) * 4:
                report["entrance"].append(dict(room=r, y=y))
    return report
