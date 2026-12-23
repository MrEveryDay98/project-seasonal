from seasonal import story


def test_every_line_has_a_margin():
    assert max(map(len, story.STORY)) <= story.W - 2


def test_lines_eight_apart_are_never_both_on_the_screen():
    # each frame draws two of eight places; a place holds one line at a time
    assert 8 * 16 >= 8 * story.SKY + 8 + 8


def test_letters_and_shadows_have_colours_of_their_own():
    for palette, colors in story.SKIES.items():
        assert colors[story.INK] == story.WHITE
        sky = {int(c) for how in story.BECOMES[palette] for c in how}
        assert story.INK not in sky
        assert story.SHADOW not in sky or colors[story.SHADOW] == story.NEAR      # only hills
