"""Tests for the levels' room builder that need no game data."""
from seasonal.dungeons import (BLOCK, DITCH, FLOOR, LAVA, LOCKED, STATUE, WADING, WADING_AT, WALL, WATER,
                               fit, room_layout)
from seasonal.asm import assemble

GROUND, SOLID = (0x24,) * 4, (0xB0,) * 4


def room(grid=None, **other):
    return dict(grid=grid or [[GROUND] * 12 for _ in range(7)], monsters=[], push_block=False,
                trigger=0, dark=False, item=3) | other


def doors(**kinds):
    return dict.fromkeys("NESW", "wall") | kinds


def test_fit_keeps_order_and_repeats_one_column_and_two_rows():
    xs, ys = fit(room()["grid"])
    assert len(xs) == 13 and xs == sorted(xs) and set(xs) == set(range(12))
    assert len(ys) == 9 and ys == sorted(ys) and set(ys) == set(range(7))


def test_fit_leaves_ditches_one_square_wide():
    grid = room()["grid"]
    for y in range(7):
        grid[y][5] = (DITCH,) * 4
    for x in range(12):
        grid[2][x] = (DITCH,) * 4
    xs, ys = fit(grid)
    assert xs.count(5) == 1 and ys.count(2) == 1


def test_room_has_walls_doors_and_blocks():
    grid = room()["grid"]
    grid[3][2] = SOLID
    out, at = room_layout(room(grid), doors(N="key", E="open"), WATER)
    assert out[0][7] == LOCKED and out[5][14] == FLOOR
    assert out[0][3] == WALL and out[10][7] == WALL + 2 and out[5][0] == WALL + 3
    assert BLOCK in out[5] and STATUE not in out[5] and "block" not in at


def test_ditch_is_water_or_lava():
    grid = room()["grid"]
    grid[0] = [(DITCH,) * 4] * 12
    for moat in (WATER, LAVA):
        out, _ = room_layout(room(grid), doors(), moat)
        assert set(out[1][1:14]) <= set(moat)
        assert out[4][1:14] == bytes([FLOOR]) * 13


def test_wall_test_fits_its_gap():
    assert WADING_AT + len(assemble(WADING, WADING_AT)[0]) <= 0x3F00
