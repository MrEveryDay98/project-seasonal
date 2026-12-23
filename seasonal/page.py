"""What the page (page/page.html) asks of the builder: which game is this, and make the ROM.

The page runs this package in the browser, see tools/make_page.py. Everything that is said
to the player comes from here in plain words.
"""
import hashlib
import io
import os
import zipfile

from . import bossart, build, gbrom, options
from .nesrom import KNOWN_PRG, NesRom, RomError
from .world import World

SUFFIXES = ".nes", ".gbc", ".gb"
LIMIT = 8 << 20                                  # no game that we want is as big
NAMES = {"nes": "The Legend of Zelda", "seasons": "Oracle of Seasons",
         "ages": "Oracle of Ages", "awakening": "Link's Awakening DX"}
CHECKSUMS = {                                    # MD5 of the files to look for, as the page lists them
    "nes": "f4095791987351be68674a9355b266bc",      # with the 16 bytes that .nes files start with
    "seasons": gbrom.MD5, "ages": bossart.AGES_MD5, "awakening": bossart.AWAKENING_MD5S[2]}
TITLES = {b"ZELDA DIN": "seasons", b"ZELDA NAYRU": "ages", b"ZELDA": "awakening"}    # in the ROM


def identify(data, name):
    """[{name, slot, data, note, error, music}] for a file: a ROM, or a zip with ROMs in it.
    `music`: whether the music setting can have this game's."""
    if data[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                inside = [i for i in z.infolist() if i.filename.lower().endswith(SUFFIXES)
                          and i.file_size <= LIMIT]
                found = [one for i in inside for one in identify(z.read(i), os.path.basename(i.filename))]
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError):      # broken, or has a password
            return [_no(name, "This zip can't be opened. Unzip it yourself and add the ROM.")]
        return found or [_no(name, "There is no NES or Game Boy ROM in this zip.")]
    if data[:4] == b"NES\x1a":
        return [_nes(data, name)]
    if len(data) >= 0x150 and data[0x104:0x108] == b"\xCE\xED\x66\x66":      # the logo
        return [_game_boy(data, name)]
    return [_no(name, "This isn't an NES or Game Boy ROM.")]


def _no(name, error, slot=None):
    return dict(name=name, slot=slot, data=b"", note="", error=error, music=False)


def _yes(name, slot, data, note, music=True):
    return dict(name=name, slot=slot, data=data, note=note, error="", music=music)


def _nes(data, name):
    try:
        rom = NesRom(data)
    except RomError:
        return _no(name, "This NES ROM isn't an unmodified US copy of The Legend of Zelda.", "nes")
    known = rom.sha1 in KNOWN_PRG
    return _yes(name, "nes", data, "US version" if known
                else "Not the version this was tested with, but it should work")


def _game_boy(data, name):
    title = bytes(data[0x134:0x13F]).rstrip(b"\0")
    slot = TITLES.get(title)
    if title == b"SEASONAL":
        return _no(name, "This is a Project Seasonal ROM. Add the original games instead.")
    if not slot:
        return _no(name, "This Game Boy game isn't one of the four that can be used.")
    good = {"seasons": [gbrom.MD5], "ages": [bossart.AGES_MD5],
            "awakening": list(bossart.AWAKENING_MD5S)}[slot]
    md5 = hashlib.md5(data).hexdigest()
    if md5 not in good:
        return _no(name, f"This is {NAMES[slot]}, but not the unmodified US version.", slot)
    if slot == "awakening":
        number = good.index(md5)
        return _yes(name, slot, data, f"US version 1.{number}" + ("" if number == 2 else ", not tested. No music"),
                    music=number == 2)
    return _yes(name, slot, data, "US version")


def make(folder, slots, settings, boss_art, tell):
    """Build from `folder`/<slot>.rom. Returns the ROM, or raises ValueError in plain words."""
    path = {s: os.path.join(folder, s + ".rom") for s in slots}
    art = dict(style=boss_art, ages=path.get("ages"), awakening=path.get("awakening"))
    try:
        world = World(NesRom.load(path["nes"]), 1)
        return build.build(world, path["seasons"], art, options.parse(settings), tell)[0]
    except RomError as e:
        raise ValueError(str(e)) from e
