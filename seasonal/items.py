"""Every NES item and the Seasons treasure that stands in for it.

`ITEMS` is the one table to use for anything that hands out, sells or asks for an
item. The rest of this file installs what the table promises: pictures, names,
pick-up lines and treasure objects.

A treasure object is spawned as interaction $60 with `treasure` and `subid`; ours
lie still, are held up when touched and set the room's "item taken" flag ($20).
Code that gives an item directly calls the game's giveTreasure with a = treasure
and c = param. Whether Link has it: checkTreasureObtained with a = treasure.
"""
from typing import NamedTuple


class Item(NamedTuple):
    name: str
    treasure: int
    param: int          # giveTreasure's c: a level, an amount in BCD, ...
    subid: int          # of our treasure object
    picture: int        # subid of interaction $60 that shows it
    grab: int           # held up in 1 one hand or 2 both hands; 0 not at all


SHIELD, BOMBS, SWORD, BOOMERANG, ROD, FLUTE = 0x01, 0x03, 0x05, 0x06, 0x07, 0x0E
BOW, BRACELET, CANDLE, EMBERS, RUPEES = 0x13, 0x16, 0x19, 0x20, 0x28
HEARTS, HEART_CONTAINER, POTION, SMALL_KEY = 0x29, 0x2A, 0x2F, 0x30
COMPASS, MAP, TRIFORCE_PIECE = 0x32, 0x33, 0x40
# These belonged to Seasons' own quest. Each is one flag, saved with the file.
MAGIC_KEY, BAIT, RAFT, BOOK, LADDER, LETTER = 0x44, 0x47, 0x4B, 0x4C, 0x4E, 0x54
BLUE_RING, RED_RING, ARROWS, SILVER_ARROWS = 0x50, 0x51, 0x52, 0x4F
SECOND_DOSE = 0x4D                  # a red potion leaves a blue one behind

OURS = 0x20                         # subids from here on are ours for any treasure

ITEMS = {
    0x00: Item("4 Bombs", BOMBS, 0x04, OURS, 0x05, 2),
    0x01: Item("Wooden Sword", SWORD, 1, OURS, 0x10, 1),
    0x02: Item("White Sword", SWORD, 2, OURS + 1, 0x11, 1),
    0x03: Item("Magical Sword", SWORD, 3, OURS + 2, 0x12, 1),
    0x04: Item("Bait", BAIT, 0, OURS, 0x75, 2),
    0x05: Item("Recorder", FLUTE, 0x0B, OURS, 0x23, 2),
    0x06: Item("Blue Candle", CANDLE, 1, OURS, 0x70, 2),
    0x07: Item("Red Candle", CANDLE, 2, OURS + 1, 0x71, 2),
    0x08: Item("Arrows", ARROWS, 0, OURS, 0x73, 2),
    0x09: Item("Silver Arrows", SILVER_ARROWS, 0, OURS, 0x74, 2),
    0x0A: Item("Bow", BOW, 1, OURS, 0x72, 2),
    0x0B: Item("Magical Key", MAGIC_KEY, 0, OURS, 0x43, 2),
    0x0C: Item("Raft", RAFT, 0, OURS, 0x76, 2),
    0x0D: Item("Stepladder", LADDER, 0, OURS, 0x77, 2),
    0x0F: Item("5 Rupees", RUPEES, 0x03, OURS, 0x29, 0),
    0x10: Item("Magical Rod", ROD, 7, OURS, 0x1E, 1),
    0x11: Item("Book of Magic", BOOK, 0, OURS, 0x78, 2),
    0x12: Item("Blue Ring", BLUE_RING, 0, OURS, 0x79, 1),
    0x13: Item("Red Ring", RED_RING, 0, OURS, 0x7A, 1),
    0x14: Item("Power Bracelet", BRACELET, 0, OURS, 0x19, 2),
    0x15: Item("Letter", LETTER, 0, OURS, 0x26, 2),
    0x16: Item("Compass", COMPASS, 0, OURS, 0x41, 2),
    0x17: Item("Map", MAP, 0, OURS, 0x40, 2),
    0x18: Item("Rupee", RUPEES, 0x01, OURS + 1, 0x28, 0),
    0x19: Item("Key", SMALL_KEY, 1, OURS, 0x42, 0),
    0x1A: Item("Heart Container", HEART_CONTAINER, 0x04, OURS, 0x3B, 2),
    0x1B: Item("Triforce Piece", TRIFORCE_PIECE, 0, OURS, 0x7B, 2),   # param: piece 0-7
    0x1C: Item("Magical Shield", SHIELD, 2, OURS, 0x14, 2),
    0x1D: Item("Boomerang", BOOMERANG, 1, OURS, 0x1C, 2),
    0x1E: Item("Magical Boomerang", BOOMERANG, 2, OURS + 1, 0x1D, 2),
    0x1F: Item("Blue Potion", POTION, 0, OURS, 0x6D, 2),
    0x20: Item("Red Potion", POTION, 1, OURS + 1, 0x6C, 2),
}
