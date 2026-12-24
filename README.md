# Project Seasonal

Rebuilds the original NES adventure inside the *Oracle of Seasons* engine, as a
Game Boy Color ROM you build yourself from two ROMs you legally own.

**[Build it in your browser](https://mreveryday98.github.io/project-seasonal-builder/)**:
drop your ROMs on the page, choose the options and save the ROM. Nothing to install, and your
ROMs never leave your computer.

**Status:** the ROM builds, boots, and holds both quests from start to finish: the overworld
and its nine levels, the monsters, items, secrets and caves, and Zelda to save. A script plays
each quest from the sword to the credits; no person has done so yet.

The second quest begins on a file when its first quest is won, or at once on a new file with
the name ZELDA.

No game assets live in this repository. ROMs and everything extracted from them
are ignored by git; keep it that way.

## You need

- Python 3.9+ (no other packages for normal use)
- The NES game, US version, PRG0 or PRG1 (tested on PRG1)
- *Oracle of Seasons*, US version, MD5 `f2dc6c4e093e4f8c6cbea80e8dbd62cb`

## Use

### In a browser

The [builder page](https://mreveryday98.github.io/project-seasonal-builder/) is ready to use.
To make your own copy of it, which also works offline:

    python tools/make_page.py                     # build/project-seasonal.html

This makes one file that holds the whole builder. Open it (a double click will do), drop the
ROMs or zips on it, choose the options and save the ROM. It needs neither Python nor the
internet, and the ROMs stay on the computer. The first run gets Pyodide from npm. The page
itself is in `page/`.

### On the command line

    python -m seasonal build   path/to/nes.nes path/to/seasons.gbc   # build/seasonal.gbc

Seasons has nothing that looks like two of the bosses, Patra and Lanmola, and only near
matches for some items. By default the bosses look like related monsters of Seasons. You
can choose something else:

    --boss-art nes          # both bosses as in your NES ROM
    --ages ROM              # Patra, the book and the bait: from Oracle of Ages, US, MD5 c4639cc61c049e5a085526bb6cac03bb
    --awakening ROM         # Lanmola, the rod and the letter: from Link's Awakening DX, US, MD5 7351daa3c0a91d8f6fe2fbcca6182478

The last two need those ROMs, are optional and can be combined; they change how
those bosses and items look, and add music. Version 1.2 of Link's Awakening DX was tested; 1.0 and 1.1 are accepted
if their sprites are in the same place. The builder prints what it used.

The same ROMs add their music as a choice. `--settings music=nes,sound=nes` starts a new
cartridge with the NES music and sounds; `music` can be seasons, nes, ages or awakening,
`sound` seasons or nes.
`look=nes` draws everything with Zelda 1's own graphics, `sword=stab` makes the sword a thrust, and with
`walk=four` Link walks in four directions instead of eight. All of these are on the
SETTINGS screen of the file menu as well.

Other commands inspect the NES data:

    python -m seasonal extract path/to/nes.nes    # build/q1_world.json
    python -m seasonal render  path/to/nes.nes    # build/*.png maps
    python -m seasonal width   path/to/nes.nes    # effect of cropping to 15 columns

Add `--quest 2` for the second quest. `build` always makes both.

## If the game crashes

Instead of starting over it shows a blue screen full of numbers. Wait some 20 seconds, until its
first line says `ROM OK` or `ROM BAD`, and take a photo: the numbers tell where the fault is.
`ROM BAD` means that the cartridge does not hold the file as it was built, so copy it again.
START begins again. `seasonal/crash.py` explains the lines.

The one crash seen on a real console so far should not end the game any more: the fault is caught,
and the game goes on with the next frame. A short buzz for no reason is the sign that it happened.

To find out whether a crash has to do with a cartridge, build with `--one-quest`. That ROM has only
the first quest, half the size, and it changes banks exactly as *Seasons* does. It keeps saves in
the same place.

## Tests

    python -m pytest                              # no ROM needed

All of those below at once, several at a time, on a ROM with both quests and one with only the first:

    python tools/check_all.py path/to/nes.nes path/to/seasons.gbc both.gbc first.gbc

They play the game in an emulator: in mGBA, which is the faster, if there is a C compiler and its
library (`apt install gcc libmgba-dev`), or else in PyBoy (`pip install pyboy`). A few need PyBoy.
`tools/emulator.py` chooses; put `EMULATOR=pyboy` before a check to have it the other way.

One by one, they look at the first quest; put `QUEST=2` before them for the second.

    python tools/crosscheck_6502.py path/to/nes.nes   # needs py65
    python tools/playtest.py build/seasonal.gbc       # needs pillow
    python tools/check_caves.py path/to/nes.nes build/seasonal.gbc doors   # or wares, keys
    python tools/check_secrets.py path/to/nes.nes path/to/seasons.gbc build/seasonal.gbc   # items, secrets, crossings
    python tools/check_foes.py path/to/nes.nes build/seasonal.gbc   # fights every dungeon monster
    python tools/check_dungeons.py path/to/nes.nes build/seasonal.gbc   # every room of every level
    python tools/play_through.py path/to/nes.nes path/to/seasons.gbc build/seasonal.gbc   # the whole game
    python tools/dungeon_map.py build/seasonal.gbc 1 level1.png   # a picture of a whole level
    python tools/check_quests.py build/seasonal.gbc   # files of both quests side by side
    QUEST=2 python tools/check_second.py path/to/nes.nes build/seasonal.gbc   # what only the second quest has
    python tools/check_map.py build/seasonal.gbc      # the same
    python tools/check_labels.py path/to/nes.nes path/to/seasons.gbc build/seasonal.gbc   # the levels' numbers on it
    python tools/check_title.py build/seasonal.gbc    # the title screen
    python tools/check_options.py build/seasonal.gbc  # the settings
    python tools/check_shield.py build/seasonal.gbc   # what the shield stops, and from where
    python tools/check_shots.py path/to/nes.nes build/seasonal.gbc   # what stops a shot
    python tools/check_saves.py build/seasonal.gbc    # saved games, with the power turned off
    python tools/check_crash.py build/seasonal.gbc    # what a crashed game shows
    python tools/world_map.py path/to/nes.nes build/seasonal.gbc world.png   # the overworld with its monsters
    python tools/check_look.py path/to/nes.nes path/to/seasons.gbc build/seasonal.gbc   # the NES look
    python tools/check_sound.py path/to/nes.nes build/seasonal.gbc   # music and sounds; needs py65
    python tools/check_rooms.py path/to/nes.nes path/to/seasons.gbc build/seasonal.gbc

`playtest.py` starts a new game, gets the sword and walks between rooms; `check_rooms.py`
loads all 128 rooms and compares layout and collision with the NES map.

The cross-check runs the game's own layout routines in a 6502 emulator and
compares every tile with the extractor.

See [docs/design.md](docs/design.md) for decisions and next steps.

Starting another project with NES or Game Boy Color ROMs? [docs/lessons.md](docs/lessons.md) has what
this one taught: methods, tools, traps, and a checklist.
