"""Tests for the outline and shading of NES sprites; made-up shapes, no game data."""
from seasonal import finish, items
from seasonal.drawings import DRAWINGS, drawing
from seasonal.finish import DARK, EDGED, LIGHT, MAIN, Finish


def grid(text):
    rows = [[".#o-".index(c) for c in line] for line in text.split()]
    return rows + [[0] * len(rows[0])] * (16 - len(rows))


def test_dots_and_tiles_are_opposites():
    rows = [[(x * y + x) % 4 for x in range(16)] for y in range(16)]
    assert finish.dots(finish.tiles(rows)) == rows


def test_outline_and_light():
    how = Finish((EDGED, MAIN, LIGHT))
    assert finish.finish(grid("........ ..###... ........"), how)[:3] == grid(
        "..###... .#-oo#.. ..###...")[:3]


def test_rows_and_columns_are_dropped_to_make_room():
    how = Finish((MAIN, MAIN, MAIN), rows=(None, 0, *range(2, 16)), columns=(None, 0, *range(2, 8)))
    out = finish.finish(grid("######## ........ ........"), how)
    assert out[0] == [0] + [DARK] * 7
    assert out[1] == [DARK] + [MAIN] * 7


def test_every_picture_fits_its_box_with_an_outline_all_around():
    """Whatever the NES sprites are, no colour touches the edge without an outline."""
    full = [[3] * 16 for _ in range(16)]
    for how in (finish.RAFT, finish.LADDER):
        out = finish.finish(full, how)
        assert (len(out), len(out[0])) == (16, 16)
        assert all(c in (0, DARK) for c in out[0] + out[15])
    for how in (finish.CANDLE, finish.BOW, finish.ARROW):
        out = finish.finish([row[:8] for row in full], how)
        assert (len(out), len(out[0])) == (16, 8)
        assert all(c in (0, DARK) for c in out[0] + out[15])


def test_drawings_fill_one_sprite():
    for name in DRAWINGS:
        rows = drawing(name)
        assert [len(row) for row in rows] == [8] * 16
        assert finish.dots(finish.tiles(rows)) == rows


def test_no_two_item_pictures_share_a_slot():
    wide = {"arrow across", *items.WIDE}
    pictures = {**items.ICONS, **items.BORROWED}
    slots = [a.slot + i for name, a in pictures.items() for i in range(1 + (name in wide))]
    assert len(slots) == len(set(slots))
    assert all(-16 <= n < 16 for n in slots)
    # still in use on the second sheet: swords, shields, bracelet, boomerangs, bomb
    assert not {n + 16 for n in slots if n < 0} & {0, 1, 2, 3, 4, 5, 9, 12, 13, 14}
