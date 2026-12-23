"""The NES look's scenery and menus, without any ROM."""
import pytest

from seasonal import nesmap, nesmenus, nestiles, nestitle, options, title
from seasonal.asm import assemble
from seasonal.neslook import HEADERS

SOME = [[(x * y + x) % 4 for x in range(8)] for y in range(8)]


def letters():
    """Tiles with made-up pictures: a letter is a block with a hole, a line is a line."""
    t = object.__new__(nesmenus.Tiles)
    t.common = [nestiles.tile([[int(x < 7 and y < 7 and (x, y) != (3, n % 7)) for x in range(8)]
                               for y in range(8)]) for n in range(256)]
    ends = {"tl": (3, 8, 3, 8), "h": (0, 8, 3, 5), "tr": (0, 5, 3, 8), "v": (3, 5, 0, 8), "br": (0, 5, 0, 5),
            "bl": (3, 8, 0, 5)}
    for name, (x0, x1, y0, y1) in ends.items():
        t.common[nesmenus.CORNERS[name]] = nestiles.tile(
            [[int(x0 <= x < x1 and y0 <= y < y1 and (x in (3, 4) or y in (3, 4))) for x in range(8)] for y in range(8)])
    t.levels, t.black = t.common, nestiles.tile([[nesmenus.VOID] * 8] * 8)
    return t


def test_dots_give_back_the_tile():
    assert nestiles.dots(nestiles.tile(SOME)) == SOME


def test_recoloured_changes_every_dot():
    order = 3, 2, 1, 0
    assert nestiles.dots(nestiles.recoloured(nestiles.tile(SOME), order)) == [[order[d] for d in r] for r in SOME]


def test_a_sign_is_as_wide_as_asked_even_when_its_word_is_moved_over():
    t = letters()
    for left in None, 8, 9:
        assert len(t.sign("QUIT", 5, left=left)) == 2 * 5 * 16
    assert len(t.headline("MAP")) == 2 * 16 * 16


def test_letter_and_bracket_fit_in_one_tile():
    upper, lower, *arms = (nestiles.dots(data) for data in letters().bracket("B"))
    rows, first, last = upper + lower, *nesmenus.BOX
    assert all(row[5] == nesmenus.VOID for row in rows)                    # they do not touch
    assert all((row[6] == nesmenus.LINE) == (first <= y <= last) for y, row in enumerate(rows))
    # a bomb is as wide as its square and in lines 6 to 13: the bracket leaves it free
    assert all(row[7] == nesmenus.VOID and set(arm) == {nesmenus.VOID}
               for row, arm in list(zip(rows, arms[0] + arms[1]))[6:14])
    behind = nestiles.dots(letters().bracket("B", behind=True)[0])
    assert all(row[1] == row[7] == nesmenus.VOID for row in behind) and behind[4][0] == nesmenus.LINE


def test_a_joint_leaves_by_the_sides_asked_for():
    joint = nestiles.dots(letters().joint("left", "right", "down"))
    assert joint[3] == [nesmenus.LINE] * 8
    assert joint[7][3] == nesmenus.LINE and joint[0] == [nesmenus.VOID] * 8


def test_pictures_of_things_are_all_different_and_have_room():
    slots = {sprite for sprite, _ in nesmenus.THINGS.values()}
    assert len(slots) <= (0x30 - 6) // 2 - 1
    assert nesmenus.TRIFORCE not in slots


def test_the_map_keeps_the_commonest_colours():
    colours = [(i, i, i) for i in range(5)]
    rows = [[0, 0, 0, 1], [1, 2, 2, 3], [3, 3, 4, 2]]
    picture = nesmap._limited([[colours[c] for c in row] for row in rows])
    assert {c for row in picture for c in row} == set(colours[:4])
    assert picture[2][2] == colours[3]                     # the most like it


def test_map_palettes_hold_their_pictures():
    pictures = [[[1, 2]], [[2, 3, 4]], [[1, 5, 6]], [[7]]]
    sets = nesmap._palettes(pictures)
    assert all(any(set(p[0]) <= set(s) for s in sets) for p in pictures)
    assert all(len(s) <= 4 for s in sets)
    with pytest.raises(ValueError, match="palettes"):
        nesmap._palettes([[[4 * i, 4 * i + 1, 4 * i + 2, 4 * i + 3]] for i in range(7)])


def test_the_title_fits_the_screen():
    assert len(nestitle.FRAME_COLUMNS) == len(nestitle.LOW_COLUMNS) == title.W
    assert len(nestitle.FRAME_ROWS) + 3 + len(nestitle.ROCKS) == title.H


def test_loaders_ask_the_setting():
    code, _ = assemble(HEADERS, 0x18A6)
    assert b"\xFA" + options.LOOK.to_bytes(2, "little") in code
