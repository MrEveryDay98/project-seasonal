"""Tests for the ending that need no game data."""
from seasonal.ending import _page, _timing, rows_of


def test_rows_fit_on_a_line_of_sprites():
    rows = rows_of(["ONE AND TWO AND", "THREE AND FOUR"])
    assert " ".join(rows).split() == "ONE AND TWO AND THREE AND FOUR".split()
    assert all(len(row.replace(" ", "")) <= 10 for row in rows)


def test_no_more_than_forty_sprites_are_in_sight():
    listing = [_page(["PRODUCER"], ["SOME BODY", "ANY BODY"]) for _ in range(12)]
    waits, start, sprites = _timing(listing), 0, []
    for wait, (page, _) in zip(waits, listing):
        start += wait
        sprites += [(start, 0xE8 + y) for y, *_ in page]       # they come in at the bottom
    most = max(sum(at <= frame and 0 < y - (frame - at) // 2 < 0xA0 for at, y in sprites)
               for frame in range(0, start + 400))
    assert 20 < most <= 40
