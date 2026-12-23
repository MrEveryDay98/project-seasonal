# Project Seasonal

Rebuilds the original NES adventure inside the *Oracle of Seasons* engine, as a
Game Boy Color ROM you build yourself from two ROMs you legally own.

**Status:** the ROM builds, boots, and lets you walk the whole first-quest
overworld, fight its monsters and visit its caves: shops, gifts, hints and the money
game. There are no dungeons yet, many items do nothing yet, and caves behind secrets stay
shut. The title screen and intro are still Seasons'.

No game assets live in this repository. ROMs and everything extracted from them
are ignored by git; keep it that way.

## You need

- Python 3.9+ (no other packages for normal use)
- The NES game, US version, PRG0 or PRG1 (tested on PRG1)
- *Oracle of Seasons*, US version, MD5 `f2dc6c4e093e4f8c6cbea80e8dbd62cb`

## Use

    python -m seasonal build   path/to/nes.nes path/to/seasons.gbc   # build/seasonal.gbc

Other commands inspect the NES data:

    python -m seasonal extract path/to/nes.nes    # build/q1_world.json
    python -m seasonal render  path/to/nes.nes    # build/*.png maps
    python -m seasonal width   path/to/nes.nes    # effect of cropping to 15 columns

Add `--quest 2` for the second quest.

## Tests

    python -m pytest                              # no ROM needed
    python tools/crosscheck_6502.py path/to/nes.nes   # needs py65
    python tools/playtest.py build/seasonal.gbc       # needs pyboy, pillow
    python tools/check_caves.py path/to/nes.nes build/seasonal.gbc doors   # or wares
    python tools/check_map.py build/seasonal.gbc      # the same
    python tools/check_rooms.py path/to/nes.nes path/to/seasons.gbc build/seasonal.gbc

The last two run the built ROM in an emulator: one starts a new game, gets the
sword and walks between rooms, the other loads all 128 rooms and compares layout and collision
with the NES map.

The cross-check runs the game's own layout routines in a 6502 emulator and
compares every tile with the extractor.

See [docs/design.md](docs/design.md) for decisions and next steps.
