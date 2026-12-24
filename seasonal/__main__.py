import argparse
import json
import os
import sys

from . import build, options, render, width
from .nesrom import NesRom, RomError
from .world import COLS, World


def main():
    ap = argparse.ArgumentParser(prog="python -m seasonal")
    ap.add_argument("command", choices=["extract", "render", "width", "build"])
    ap.add_argument("nes_rom")
    ap.add_argument("seasons_rom", nargs="?", help="needed for build")
    ap.add_argument("--quest", type=int, choices=[1, 2], default=1)
    ap.add_argument("--out", default="build")
    art = ap.add_argument_group("art (build)", "looks of what Seasons does not have")
    art.add_argument("--boss-art", choices=["nes", "seasons"], default="seasons",
                     help="draw Patra and Lanmola from related Seasons monsters (default) or "
                     "from the NES ROM")
    art.add_argument("--ages", metavar="ROM", help="Oracle of Ages, for Patra, the book and the bait")
    art.add_argument("--awakening", metavar="ROM",
                     help="Link's Awakening DX 1.2, for Lanmola, the rod and the letter")
    ap.add_argument("--one-quest", action="store_true",
                    help="only the first quest, with banks set as Seasons does it: to look for faults of a cartridge")
    ap.add_argument("--settings", default="", metavar="NAME=VALUE,...",
                    help="what the settings start out as: " + "; ".join(
                        f"{n}={'|'.join(v)}" for n, v in options.SETTINGS.items()))
    args = ap.parse_args()
    try:
        rom = NesRom.load(args.nes_rom)
    except (OSError, RomError) as e:
        sys.exit(f"error: {e}")
    print(f"NES ROM: {rom.revision}")
    world = World(rom, args.quest)
    os.makedirs(args.out, exist_ok=True)
    base = os.path.join(args.out, f"q{args.quest}")

    if args.command == "build":
        if not args.seasons_rom:
            ap.error("build needs both ROMs: NES first, then Seasons")
        try:
            data, ts = build.build(rom, args.seasons_rom,
                                   dict(style=args.boss_art, ages=args.ages, awakening=args.awakening),
                                   options.parse(args.settings), alone=args.one_quest)
        except (OSError, ValueError) as e:
            sys.exit(f"error: {e}")
        with open(os.path.join(args.out, "seasonal.gbc"), "wb") as f:
            f.write(data)
        print("boss art: Patra from {}, Lanmola from {}".format(*(a.source for a in ts.boss_art)))
        if ts.borrowed:
            print("item art from them:", ", ".join(ts.borrowed))
        print(f"wrote {args.out}/seasonal.gbc "
              f"(metatiles per region: {[len(m) for m in ts.metatiles]}, {len(ts.gfx)} extra tiles)")
    elif args.command == "extract":
        data = dict(quest=args.quest,
                    overworld=[world.overworld_room(r) for r in range(0x80)],
                    caves=[world.cave_layout(n) for n in range(3)],
                    dungeons={n: dict(number=world.level_number(n), start=world.levels[n][0x2F], triforce=world.levels[n][0x30],
                                      boss=world.levels[n][0x3E],
                                      rooms=[world.dungeon_room(n, r) for r in world.dungeon_rooms(n)])
                              for n in range(1, 10)})
        with open(base + "_world.json", "w") as f:
            json.dump(data, f)
        print(f"wrote {base}_world.json: 128 overworld rooms, dungeon rooms "
              + ", ".join(f"L{d['number']}={len(d['rooms'])}" for d in data["dungeons"].values()))
    elif args.command == "render":
        render.render_overworld(world, base + "_overworld.png")
        render.render_overworld(world, base + "_overworld_15wide.png", drop=0)
        for n in range(1, 10):
            render.render_dungeon(world, n, f"{base}_level{world.level_number(n)}.png")
        print(f"wrote maps to {args.out}/")
    else:
        for drop in (0, COLS - 1):
            r = width.analyse(world, drop)
            with open(f"{base}_width_drop{drop}.json", "w") as f:
                json.dump(r, f, indent=1)
            print(f"\ndrop column {drop}:")
            print("  side crossings fully closed:", [hex(x["room"]) for x in r["lost"] if x["closed"]])
            print("  side crossings newly opened:", [hex(x["room"]) for x in r["gained"] if x["opened"]])
            print("  side crossings changed in part:",
                  len({x["room"] for x in r["lost"] if not x["closed"]}
                      | {x["room"] for x in r["gained"] if not x["opened"]}))
            print("  rooms split into separate areas:", [hex(x) for x in r["split"]])
            print("  hidden squares lost:", [(hex(x["room"]), x["what"]) for x in r["special"]])
            print("  entrances lost:", [hex(x["room"]) for x in r["entrance"]])


main()
