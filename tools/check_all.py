"""Run every check on built ROMs, several at a time.

    python tools/check_all.py NES.nes SEASONS.gbc both.gbc [first.gbc] [--logs FOLDER] [--only play,look]

`both.gbc` has both quests and `first.gbc`, if given, only the first. The long checks come
first, so that none is left running alone at the end. Prints a line for each as it ends and
exits non-zero if any fails. What they printed is in the folder of logs.
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
# The arguments of each: n the NES game, s Seasons, r the ROM. In the order of their length.
CHECKS = {
    "play": ("play_through.py", "nsr"), "dungeons": ("check_dungeons.py", "nr"), "look": ("check_look.py", "nsr"),
    "secrets": ("check_secrets.py", "nsr"), "foes": ("check_foes.py", "nr"), "sprites": ("check_sprites.py", "nr"),
    "shield": ("check_shield.py", "r"), "doors": ("check_caves.py", "nr", "doors"), "sound": ("check_sound.py", "nr"),
    "saves": ("check_saves.py", "r"), "wares": ("check_caves.py", "nr", "wares"), "second": ("check_second.py", "nr"),
    "quests": ("check_quests.py", "r"), "rooms": ("check_rooms.py", "nsr"), "options": ("check_options.py", "r"),
    "crash": ("check_crash.py", "r"), "keys": ("check_caves.py", "nr", "keys"), "map": ("check_map.py", "r"),
    "labels": ("check_labels.py", "nsr"),
    "playtest": ("playtest.py", "r"), "title": ("check_title.py", "r"),
    "shots": ("check_shots.py", "nr"), "damage": ("check_damage.py", "nr"),
}


def run(name, quest, kind, files, logs):
    script, needs, *more = CHECKS[name]
    log = os.path.join(logs, f"{name}-{kind}-{quest}.txt")
    start = time.time()
    with open(log, "w") as f:
        code = subprocess.run([sys.executable, os.path.join(HERE, script), *(files[k] for k in needs), *more],
                              stdout=f, stderr=subprocess.STDOUT, env=os.environ | {"QUEST": str(quest)}).returncode
    with open(log) as f:
        last = (f.read().strip().splitlines() or [""])[-1]
    return not code, f"{'ok  ' if not code else 'FAIL'}  {name}, {kind}, quest {quest}: {time.time() - start:.0f} s. {last}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("nes")
    p.add_argument("seasons")
    p.add_argument("both")
    p.add_argument("first", nargs="?")
    p.add_argument("--logs")
    p.add_argument("--only", type=lambda s: s.split(","), default=list(CHECKS))
    a = p.parse_args()
    logs = a.logs or tempfile.mkdtemp()
    os.makedirs(logs, exist_ok=True)
    jobs = []
    for name in (n for n in CHECKS if n in a.only):
        jobs += [(name, 2, "both", a.both)]
        if name != "second":
            jobs += [(name, 1, "both", a.both)]
            if a.first and name != "quests":
                jobs += [(name, 1, "first", a.first)]
    failed, start = 0, time.time()
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        going = [pool.submit(run, name, quest, kind, {"n": a.nes, "s": a.seasons, "r": rom}, logs)
                 for name, quest, kind, rom in jobs]
        for done in as_completed(going):
            ok, line = done.result()
            failed += not ok
            print(line, flush=True)
    print(f"{len(jobs) - failed} of {len(jobs)} passed in {(time.time() - start) / 60:.1f} minutes; logs in {logs}")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
