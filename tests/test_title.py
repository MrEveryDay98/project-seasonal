import pytest

from seasonal import title


def test_triforce_points_down():
    rows = title.triforce(64, 55)
    widths = [sum(c is not None for c in row) for row in rows]
    assert widths == sorted(widths, reverse=True)
    assert widths[0] == 64 and widths[-1] <= 2


def test_pack_gives_back_the_picture():
    p = title.Picture()
    p.put(4, 4, title.triforce(64, 55))
    tiles, numbers, attrs, palettes = title.pack(p)
    for y in range(8 * title.H):
        for x in range(8 * title.W):
            i = y // 8 * title.W + x // 8
            tile = title._dots(tiles[(numbers[i] ^ 0x80) | (attrs[i] & 8) << 5])
            assert palettes[attrs[i] & 7][tile[y % 8][x % 8]] == p.dots[y][x]


def test_pack_refuses_five_colours_in_a_square():
    p = title.Picture()
    p.put(0, 0, [[title.WHITE, title.RED, title.GOLD, title.INK]])
    with pytest.raises(ValueError, match="square 0, 0"):
        title.pack(p)
