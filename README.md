# Project Seasonal

Rebuilds the original NES adventure inside the *Oracle of Seasons* engine, as a
Game Boy Color ROM you build yourself from two ROMs you legally own.

**Status:** the NES map extractor works. There is no playable GBC ROM yet.

No game assets live in this repository. ROMs and everything extracted from them
are ignored by git; keep it that way.

## You need

- Python 3.9+ (no other packages for normal use)
- The NES game, US version, PRG0 or PRG1 (tested on PRG1)
- *Oracle of Seasons*, US version, MD5 `f2dc6c4e093e4f8c6cbea80e8dbd62cb`
  (not used yet)

## Use

    python -m seasonal extract path/to/nes.nes    # build/q1_world.json
    python -m seasonal render  path/to/nes.nes    # build/*.png maps
    python -m seasonal width   path/to/nes.nes    # effect of cropping to 15 columns

Add `--quest 2` for the second quest.

## Tests

    python -m pytest                              # no ROM needed
    python tools/crosscheck_6502.py path/to/nes.nes   # needs py65

The cross-check runs the game's own layout routines in a 6502 emulator and
compares every tile with the extractor.

See [docs/design.md](docs/design.md) for decisions and next steps.
