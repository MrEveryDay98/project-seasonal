# Working with NES and Game Boy Color ROMs: lessons from Project Seasonal

Written in December 2026. When a later project teaches something new, or shows that something
here is wrong, change this file.

Project Seasonal rebuilt the first *Legend of Zelda* (NES) inside the engine of *Oracle of Seasons* (Game Boy Color). Most of its serious mistakes came from trusting one source of truth, or one kind of test. These notes are for the next agent who works with NES or Game Boy Color data.

## Nine rules to start with

1. **Build from the user's ROMs, at build time.** The repository holds code and tables of numbers. ROMs, extracted art, screenshots and game text stay out of it, from the first commit.
2. **Read the disassembly first, then prove your reader.** Run the game's own code in a CPU emulator and compare every result with yours. Reading alone misses special cases.
3. **When the question is how something looks, run the original.** A palette table said Aquamentus was teal. The user said green, and the running game agreed with the user.
4. **Make every patch state what it expects to find.** Check the old bytes before writing, and check that free space is really free. A wrong address then stops the build instead of breaking the game later.
5. **Keep looks apart from behaviour.** Same maps, same collisions, same object code, different pictures. That is what made a full second graphics mode possible late in the project.
6. **Build and test every variant.** Each optional ROM or setting changes what lies where. One late build failure happened only with the optional ROMs added. One rare boss bug was found only because every version was played through.
7. **When a check fails, find out why before you run it again.** Many failures were faults in the test. A few were real bugs that show up once in hundreds of tries, and a second run would have hidden them.
8. **Look at the picture.** Tests can pass on a screen that looks wrong. Take screenshots and compare them with rooms from the original game.
9. **Say what was not tested.** Here that is real hardware, sound judged by ear, and a person playing from start to finish.

## What was built

A Python program with no other dependencies turns two ROMs into one bootable 4 MB Game Boy Color ROM in about 10 seconds. It holds both quests from the first screen to the credits.

| Part | What it does |
| --- | --- |
| World | All 128 overworld screens, the caves and shops, and nine levels for each quest, read from the NES ROM |
| Look | *Seasons* art by default, or Zelda 1's own graphics everywhere, switched in the game's SETTINGS |
| Other settings | Sword swing or stab; music from *Seasons*, Zelda 1, *Ages* or *Awakening*; sounds from *Seasons* or Zelda 1 |
| Optional ROMs | *Oracle of Ages* and *Link's Awakening DX* add music, and art for two bosses and four items |
| Second quest | A complete second image in the same ROM, chosen when a file is loaded |
| Builder page | One HTML file that runs the same Python in the browser, so the ROMs never leave the computer |

On the final ROMs the scripted play-through passed 984 checks for the first quest and 883 for the second. It ran in three versions: plain, with both extra ROMs, and with those plus the Zelda 1 look. The room-by-room check of the levels passed 29,641 and 28,140 checks.

## The order of work that held up

1. **Identify the ROMs.** Record the checksum and revision of each. Check that key tables are where the disassembly says, because the user may have another revision.
2. **Write the reader for the old game** and cross-check it against the original code. All 768 room layouts matched before anything was built on them.
3. **Settle the mismatches between the machines on paper.** Screen width, room size, item slots and sound channels. Measure each option over the whole game before choosing.
4. **Get one room running in the new engine.** Boot it in an emulator from a script. This proves the patching, the bank expansion and the test tools together.
5. **Make one complete slice.** One screen, one cave, one item, with saving and dying. Then widen it.
6. **Split the rest by area**, and give each worker its own banks, addresses and files (see below).
7. **Merge often, and run every check after each merge.**
8. **Play it through by script, then fix what that finds.** Rooms that pass one by one can still add up to a level that cannot be finished.

### Tools worth using again

| Tool | Used for |
| --- | --- |
| [aldonunez/zelda1-disassembly](https://github.com/aldonunez/zelda1-disassembly) | NES tables, formats and rules |
| [Stewmath/oracles-disasm](https://github.com/Stewmath/oracles-disasm) | The *Oracle* engine: addresses, object code, text, sound |
| py65 | Running NES routines one at a time to cross-check a reader |
| cynes | Running the whole NES game from Python: true colours and behaviour |
| PyBoy | Running the built ROM from Python: buttons, memory, saved states, screenshots |
| mGBA (`libmgba`) | The same through a small C file, [`tools/emulator.c`](../tools/emulator.c), in less than half the time |
| [`seasonal/asm.py`](../seasonal/asm.py) | A small Game Boy assembler in Python, so the builder needs no toolchain |
| Pyodide and Playwright | Running the Python builder in a web page, and testing that page |

### Splitting the work between agents

- Hand out address space before anyone starts: banks, the free tail of each original bank, bank 0 bytes, work memory. Two workers will otherwise pick the same gap.
- Name one owner for each feature. The key that opens every lock was written twice, by two workers.
- Give each worker its own git worktree and branch.
- Read their pictures and check results yourself before merging. A worker's report tells you what they believe.

## Reading NES data

NES games of this age pack several meanings into each byte and patch their own tables while running. A plain table dump is therefore wrong in places.

### General lessons

- **File layout.** Skip the 16-byte iNES header, and 512 more bytes if the trainer bit is set. Bank *b*, address *a* is at `b × 0x4000 + a − 0x8000`, or `− 0xC000` for the fixed last bank.
- **Revisions.** The user's ROM was revision 1, not the revision 0 we expected. All the tables we needed were at the same addresses. The loader checks a few known pointers and refuses anything else.
- **Data hidden in code.** The second quest is partly a list of changes and partly fixed values inside a routine. Search the code that loads a table for writes to it afterwards.
- **State that carries over.** In room columns, a "repeat this square" flag runs on from one column into the next. Copy such habits exactly.
- **Out-of-range on purpose.** One second-quest offset runs past the end of its own table. Don't tidy it away.
- **Stored numbers and shown numbers differ.** Several second-quest levels sit in swapped slots. Decide early which number each table uses, and convert only for display.
- **Colour.** The console puts out a picture, not RGB values, so any palette is a convention. Pick a published one, keep it in one file, and use it for everything.
- **Palettes change by room.** The fourth sprite palette is swapped for certain bosses and pushed stones. The level's own palette table does not show this.
- **Sound.** Port the game's sound driver, not only its note data. Run it frame by frame, note volume, pitch and duty for each channel, then turn that into voices for the other machine.

### Zelda 1 facts to keep

| Topic | Fact |
| --- | --- |
| Rooms | 16 × 11 squares outdoors. Level floors are 12 × 7 squares inside the walls |
| Attributes | Six tables of 128 bytes for each block of rooms: exits, doors, monsters, layout, item, flags |
| Levels | Two blocks of 128 rooms, one for Levels 1–6 and one for 7–9, for each quest |
| Secrets by quest | The top two bits of attribute 5: 0 works in both quests, 1 in the first only, 2 in the second only |
| Walking | Link collides with the lower half of a square only |
| Carried items | An item is held by the first monster of the room if that is a Stalfos, a Gibdo or a Like-Like |
| Black floor | Some black squares are floor. Check the walking test before calling anything a pit |

Addresses are in [`seasonal/world.py`](../seasonal/world.py) and [`seasonal/nesrom.py`](../seasonal/nesrom.py). The cross-check is [`tools/crosscheck_6502.py`](../tools/crosscheck_6502.py).

## Changing a Game Boy Color game

Patching the user's ROM directly, with new code in new banks, worked better than rebuilding from the disassembly. It needs no toolchain and the repository holds none of the original game.

### Safe patching

- Use three kinds of write: over known bytes (give the old bytes), into free tails of original banks (check they are filler), and into new banks (check they are empty). [`seasonal/gbrom.py`](../seasonal/gbrom.py) has all three.
- In *Oracle of Seasons* the filler byte of a bank is the bank's own number, not zero.
- After growing the ROM, set the size byte at `$0148` and redo both checksums, `$014D` and `$014E`.
- Put big code and data in new banks. Keep hooks in original banks down to a call.
- Bank 0 is the scarcest space, because it is always visible. Plan it byte by byte.
- Never fix the address of new code just past data whose length depends on the user's options.
- Keep a list of every hook, bank and byte of memory in use. Ours is [`docs/design.md`](design.md).

### Fitting one game into another

- **Use the engine's own parts first.** Doors, keys, warps, saving, text and object lists all worked once fed the right data. New code went only where the engine had nothing.
- **Blank what the old game leaves behind.** Its lists of chests, warps, objects and tile changes are keyed by room number and will act on your rooms.
- **Tile numbers carry behaviour.** Some mean water, diggable, door or grave to the engine. Choose numbers by what the square must do.
- **Screen width.** NES screens are 16 squares wide and the engine's large rooms 15. Dropping the leftmost column everywhere closed no crossing and lost no secret. We measured that for every screen before choosing it.
- **Free memory must be proven free.** Fill it with a marker, play through menus, warps and a new game, then see whether it survived. Several bytes that looked unused were not.
- **Settings outside the save files.** Sixteen bytes after the last file were spare. Store settings there with a mark and a checksum, and fall back to defaults if they are damaged.

### Two games in one ROM

Both images are 2 MB, so they fit the 4 MB that the largest original games had: one in banks `$00`–`$7F`, the other in `$80`–`$FF`. *Seasons* sets a bank with the same three bytes everywhere, so the build turns each of them into a call of a short routine that adds `$80` for the second quest. Keep that routine in RAM and as short as it can be: up to a hundred bank changes happen in a frame. Bank 0, and any bank running at the moment of the switch, must be identical in both images. The build compares bank 0 and stops if the two differ. Do not use the ninth bank bit at `$3000` for this, tempting as it is: it needs no such routine, but it failed on a real flash cartridge.

### Assembly traps

- A block copy with length 0 copies 64 KiB.
- A call can change `b`, `h` and `l`. Load them again after it, or save them. This caused the worst bug of the project.
- Work memory is banked too (`$FF70`). Code and tests that read `$D000`–`$DFFF` must know which bank is in.
- Some scratch bytes in high memory belong to the random number generator. Look up each one before using it.
- Forty sprites a screen and ten a line are hard limits. Count them for the busiest frame.
- Time in busy rooms is short. Put the new test on a path that is rarely taken, so the original mode loses no speed.

## Graphics: what the user corrected

Most corrections from the user were about art, and nearly all had one cause: tiles used without studying how the original game places them.

| What went wrong | What the user saw | What fixed it |
| --- | --- | --- |
| Used the first tiles that seemed to fit | "I am fairly certain it has ALL the sprites you would need" | Went through every tileset in the ROM first, and listed what each has |
| Changed a shared palette | Black holes inside cliffs | Used the game's own palette, which also draws the rims |
| Cliffs with uneven heights and cut-off edges | "Unprofessional and lazy" | Studied real rooms: one face height, end pieces only where a cliff meets open ground |
| Scaled or cropped art to fit | The tip of a sword was cut off | Checked the whole outline of each picture after converting it |
| Raw NES icons beside *Seasons* icons | They did not match | Added a black outline and light from the upper left, like the game's own icons |
| Boss colours taken from a table | "I am fairly certain he is green" | Recorded colours from the running NES game and compared them with ours |

### Habits that worked

- **Offer choices as pictures.** Render three to six labelled options of the real scene. The user answered with a letter or a mix of letters within one message.
- **Render offline first.** A script that draws rooms from the ROM's tiles is much faster than building and booting. Confirm it once against the running game.
- **Compare numbers, not impressions.** For the Zelda 1 look, a tool compares each sprite and square on screen with the NES tile it should be. The colour check covers 646 tiles in 121 rooms of the second quest.
- **Four colours per tile, eight palettes.** Let the build fail when a picture breaks that, and name the square.
- **Decoration must never block a route.** Solid decor goes only where all eight squares around it are open.
- **Let the user draw.** The user drew one item themselves, and their first question was its dimensions (16 × 16). Offer that up front.

## Testing

Scripts that press buttons in an emulator did nearly all the testing. The full set for one quest is 18 or 19 checks and takes under ten minutes on four cores.

### Four layers, each finding what the others miss

1. **Reader against original code.** Is the data read correctly?
2. **Built ROM against the NES data.** Enter every room and compare squares, monsters, items and doors.
3. **Each thing used as a player would.** Every secret, boss, shop, crossing, menu and save, with the real item and real buttons.
4. **The whole game in order.** One part per level, side by side. Each starts with exactly what the earlier parts end with. This also searches each level for ways to run out of keys.

### Traps in the tests

- **PyBoy hangs on a blank screen with sound emulation off.** Pass `sound_emulated=True`, even when silent.
- **PyBoy hooks replace a byte in the ROM.** Put them on the first byte of an instruction. They also take only 8-bit bank numbers.
- **Stray objects push Link.** Clear shots and boomerangs before measuring where he walks.
- **Reading memory at the wrong moment.** Wait until the normal memory bank is in, or objects read as garbage. Do it in one place, where the emulator is wrapped; writes at the wrong moment are worse, as they spoil the game.
- **Test setup that skips the game's own steps.** Setting hearts or items by hand can miss flags that the game sets along the way.
- **A win counted too early.** An empty room also happens when Link falls down the stairs. Check where he is as well.
- **A test that relies on chance.** One monster only grabbed Link because it happened to walk his way. Steer it to him, from every side.
- **A slow emulator.** Nearly all the time of a check is emulation. Try a fast emulator early: with the same interface as the first one, the checks need no change. A second emulator also shows which checks lean on exact timing.
- **Hidden build errors.** Piping a build into `tail` hides its failure, and you then test the old ROM. Use `set -o pipefail` and compare checksums.

### Rare faults

- Treat one failure in many runs as real until it is explained.
- Save the emulator's state just before the failure, then replay it and log every change of the values involved.
- Find the moment the state first goes wrong. It is usually earlier than the symptom.
- Prove the fix with a count. For the boss bug that was 2,400 heads on the old ROM and 2,400 on the new one: 8 faults, then 0.
- After any fix, rebuild every variant and confirm that what you send is byte for byte what you tested.

## Bugs worth remembering

The first three were in ROMs already given to the user, after every check had passed. The user found the first, fourth and fifth by playing.

| Symptom | Cause | Lesson |
| --- | --- | --- |
| On a real console, a saved game came up in the wrong quest's rooms, with Link stuck in a wall | The second quest lay in banks above `$FF`. That takes the ninth bit of the bank number, which hardly any game ever set, and the flash cartridge seems to get it wrong: forcing that bit in an emulator gave exactly what the user saw | Stay within what the original games used: 4 MB, banks `$00-$FF`. Emulators do not show what a flash cartridge does with the rest |
| On a real console, the game broke off in the middle of a fight with "can be played only on Game Boy Color" | Not found yet. A photo of the crash report showed an intact ROM. The likely story, not proven: a blank bank was in sight for a moment while the game looked whether Link stands on a warp, and the processor ran through the zeros into video memory; what it did there hid the first fault. An audit of all bank changes, the depth of the stacks and a run of both kinds of ROM side by side showed nothing wrong. The message only says that the program ran into the start of the ROM: the start of *Seasons* finds no console number there and takes the console for an old one. Hours of simulated fights, also from the player's own save, never did it | Have a crash report from the first build that leaves the emulator: stack, bank, room, monsters, and a sum of the ROM, on a screen that can be photographed (`seasonal/crash.py`). Fill blank ROM with `$FF`, which calls the report at once, and let each bank hold its number, so that the report tells the bank that was there from the bank the game meant. To tell a fault of the game from one between game and cartridge, build a variant without the suspect part (`--one-quest`: 2 MB, banks changed as *Seasons* does it) |
| Now and then a boss could not be beaten | A head's setup code called other routines, then used `b` and `h` as if they still held their old values. Rarely, the head came loose before the fight | List what each call changes. Search all similar code for the same pattern |
| Opened chests stood in rooms after an item was taken (20 rooms in the first quest) | The engine's own chest list still applied to our room numbers | Go back into rooms after changing them, and compare again |
| Rarely, a room's monsters could not all be beaten: one had flown into an open doorway and hung there, out of sight | A monster of *Seasons* turns back at walls, and a doorway is no wall to it. Many full runs passed; a chance one did not | Ask what each borrowed part relied on in its old home. Then try every angle and place on purpose, with a loop, instead of waiting for chance |
| Blows and rupees were now and then silent | Sounds share channels, and the engine drops one that ranks below what is playing. The sword's beam held the channel for a second | Every sound had been tested alone. Test them on top of each other |
| Link seemed to block while he swung his sword | The shield was down, and the test proved it, but the engine's blade also knocks shots away | Test what the player sees, not the flag behind it |
| The build stopped once *Ages* and *Awakening* were added | New code had a fixed address, and longer art lists reached it | Build every variant after each change of layout |
| A locked door in Level 1 stopped opening | A table's row size was changed, but one level's table lay outside the main block | Search for every user of a table before changing its shape |
| Link was trapped by walls that open from one side only | The engine has no such wall, and the first version opened it at the wrong time | Test both directions, and arriving as well as leaving |
| The map showed the wrong level number in one look | Stored and shown numbers were mixed up in one menu | Check every place a number is displayed, in every look |
| New art did not appear, and other data was damaged | It was written to the wrong bank | Always state the bytes expected at the target |
| The page offered music that one version of a ROM cannot supply | The file was accepted, but its version was not passed on | Tie each choice to what that exact file can do |

## Rights, privacy and publishing

Assume from the first commit that the repository will be public one day.

- **Ignore by default.** Put ROM, save and image types in `.gitignore` before the first build. Add files to a commit by name.
- **One slip lasts.** A test screenshot was committed by accident and had to be erased from the history. Rewriting history is not the end of it: GitHub can keep old commits reachable by their number, and only GitHub Support can clear them.
- **Audit before publishing.** Look through the whole history for binaries, long blocks of data, email addresses, local paths and keys. We also searched for byte runs shared with each ROM; the longest was 17 bytes, by coincidence.
- **Measurements count too.** Files recorded from a user's ROM, even plain numbers, stay on the user's side.
- **Keep the publisher's names out of the repository's name.** Say plainly that it is a fan project.
- **List the exact ROM versions and checksums needed.** Never say where to get ROMs.
- **A browser page suits this kind of tool.** The ROMs stay on the user's computer, and nothing has to be installed. Check that it builds the same bytes as the command line.
- **Decide on a license.** The code has none yet, so others have no clear right to reuse it.

## Working with the user

The user knew both games well, and their memory was often better evidence than a table.

- **Show progress as pictures.** Whole-level maps, side-by-side looks and world overviews got quick, useful answers.
- **Take "I'm fairly certain" as a bug report.** Check it against the running original before defending your version.
- **Ask one question with a recommendation.** One reply, "Use my suggested picks", then settled several points at once.
- **Expect the design to grow.** Settings, a second look, music and the second quest all came after the first plan. Keeping data, art and behaviour apart made each one affordable.
- **Say what differs from the original, and why.** For example, monsters are on the screen at once where the NES has them walk in from the edges.
- **Report your own mistakes plainly,** including those in files already delivered.

## Not tested yet

- [ ] A real Game Boy Color with a flash cartridge (a first try found the ninth-bit bug above; the fix is not confirmed there yet; a crash seen there is not explained)
- [ ] A person playing either quest from start to finish (the script removes ordinary monsters and heals Link, so it says nothing about difficulty)
- [ ] Music and sounds judged by ear
- [ ] Save files made with older builds
- [ ] The builder page in Firefox and Safari
- [ ] *Link's Awakening DX* versions 1.0 and 1.1

## Checklist for the next project

Copy this list into the new project and tick it off there.

- [ ] ROM checksums and revisions recorded; other versions refused with a clear message
- [ ] `.gitignore` covers ROMs, saves, images and build output
- [ ] A disassembly found for each game, and its addresses checked against the user's ROM
- [ ] Reader cross-checked against the original code, for every room or record
- [ ] Original game running in a scripted emulator, for looks and behaviour
- [ ] Patch functions check old bytes, free space and new banks
- [ ] Map of banks, hooks and memory started, and shared with every worker
- [ ] The host engine's leftover lists found and blanked
- [ ] One complete slice working, with saving and dying, before widening
- [ ] Screenshots compared with real rooms of the original
- [ ] Scripted play-through from start to end, run on every variant
- [ ] Files sent to the user are byte for byte the files tested
- [ ] Untested things listed for the user

## Where things are

| What | Where |
| --- | --- |
| Builder, checks and tests | [MrEveryDay98/project-seasonal](https://github.com/MrEveryDay98/project-seasonal) |
| Hooks, banks, formats and design decisions | [docs/design.md](design.md) |
| All check scripts | [tools/](../tools) |
| Builder page | [Live page](https://mreveryday98.github.io/project-seasonal-builder/) and [its repository](https://github.com/MrEveryDay98/project-seasonal-builder) |
