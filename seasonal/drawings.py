"""Pictures drawn for this project, for items whose Seasons counterpart looks wrong.

8x16, in the game's sprite colours: "." clear, "O" dark, "o" the main colour, "-" light.
"""
DRAWINGS = {
    "recorder": """
        ..OOOO..
        .OoOOoO.
        .O-oooO.
        .O-OOoO.
        .O-OO-O.
        .O----O.
        .OoOO-O.
        .OoOO-O.
        .Oo---O.
        .OoOO-O.
        .OoOO-O.
        .Ooo--O.
        .OoOO-O.
        .OoOO-O.
        .OooooO.
        ..OOOO..""",
}


def drawing(name):
    """Rows of colour numbers, as finish.dots() gives them."""
    return [[".Oo-".index(c) for c in row] for row in DRAWINGS[name].split()]
