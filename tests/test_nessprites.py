"""The NES look's pictures and tiles, without any ROM."""
from seasonal import caves, nespictures as pictures, nessprites
from seasonal.asm import assemble


def flat(what):
    """Every plain picture in a nest of lists, choices and subids."""
    if isinstance(what, pictures.Picture):
        yield what
    elif isinstance(what, pictures.Timed):
        yield from (*flat(what.first), *flat(what.later))
    elif isinstance(what, pictures.If):
        yield from (*flat(what.then), *flat(what.other))
    elif isinstance(what, (list, dict)):
        for w in what.values() if isinstance(what, dict) else what:
            yield from flat(w)


def everything():
    frames, small, magic = pictures.link()
    for table in (pictures.ENEMIES, pictures.PARTS, pictures.ITEMS, pictures.INTERACTIONS, small, magic):
        yield from flat(table)


def test_pictures_fit_their_data():
    for p in everything():
        assert len(p.sprites) <= 15
        for s in p.sprites:
            assert 0 <= s.tile <= 0xFE and s.tile % 2 == 0
            assert -128 <= s.x + 8 < 128 and -128 <= s.y + 16 < 128
            assert not s.look & pictures.EXTRA or s.tile < 0x16


def test_no_picture_is_wider_than_a_line_of_sprites_allows():
    for p in everything():
        for y in {s.y for s in p.sprites}:
            assert sum(s.y <= y < s.y + 16 for s in p.sprites) <= 10


def test_everyone_in_a_cave_has_a_picture():
    for who in (caves.OLD_MAN, *caves.PEOPLE.values()):
        assert all(p.sprites for p in flat(pictures.INTERACTIONS[who]))


def test_mirroring_twice_changes_nothing():
    p = pictures.pair(0xB4, pictures.OWN)
    assert pictures.mirror(pictures.mirror(p)) == p


def test_link_has_a_pose_for_every_frame():
    frames, small, magic = pictures.link()
    assert len(frames) == 0xF8 and len(small) == len(magic) > max(frames)
    # Standing and both steps, with the shield held up, all four ways
    assert [frames[f] for f in range(0x54, 0x58)] == [0, 2, 4, 6]
    assert [frames[f] for f in range(0x80, 0x84)] == [1, 3, 5, 7]
    assert small[2:8] != magic[2:8] and small[:2] == magic[:2]


def test_the_straight_swords_are_not_slanted():
    for swing in pictures.SWINGS:
        for i, p in enumerate(swing):
            assert any(s.look & pictures.EXTRA for s in p.sprites) == bool(i % 2)


def test_same_data_is_kept_once():
    data = nessprites.Data(0x5000)
    a = data.picture(pictures.pair(0xB4))
    assert data.picture(pictures.pair(0xB4)) == a
    assert data.pointer(pictures.pair(0xB4)) == data.pointer(pictures.pair(0xB4)) == bytes([0, 0xFB])
    assert data.picture(pictures.pair(0xB8)) == a + 9


def test_dots_and_back():
    tiles = bytes(range(32))
    assert nessprites.undots(nessprites.dots(tiles)) == tiles


def test_slanted_fills_two_halves():
    assert len(nessprites.slanted(bytes([0x18, 0x18] * 16))) == 64
    assert not any(nessprites.slanted(bytes(32)))
