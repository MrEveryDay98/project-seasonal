"""The end of the adventure: what Ganon leaves, the way to Zelda, the closing scene.

Entering Ganon's room Link holds up his Triforce, as on the NES. Beaten, Ganon turns to
ashes with the Triforce of Power on them; taking it opens the door to Zelda. Once Link
stands before her the closing scene runs, then the credits: the game's own scenery and
scrolling, with the names of the NES game. The file is saved as one that starts on the
second quest, and the game returns to its title.

All the words come from the NES ROM. The objects here are more kinds of the keeper
(dungeons.py), whose code jumps to bank $55 for them.
"""
import re

from . import art, finish, items, options, quests
from .asm import assemble
from .caves import game_text
from .items import ITEMS
from .soundcode import LAST_FANFARE
from .sprites import NesSprites

BANK = 0x55
POWER, POSE, SCENE, SHOWN = 0x78, 0x79, 0x7A, 0x7B        # subids of the keeper
TRIFORCE_OF_POWER = 0x0E                                  # NES item number
ITEM_FLAG, BEATEN = 0x20, 0x80                            # flags of a room
GANON, FIRE = 0x04, 0x77                                  # ids of enemies
ZELDA_AT = 0x58, 0x78

FOUND, SAVED, CREDITS = LAST_FANFARE, 0x38, 0x2A           # music

CODE = f"""
main:                       ; d = the object
    ld e,$42
    ld a,(de)
    cp {POWER}
    jp z,power
    cp {POSE}
    jp z,pose
    cp {SCENE}
    jp z,scene

    ld e,$44                ; SHOWN: only a picture, whose number is in $43
    ld a,(de)
    or a
    ret nz
    inc a
    ld (de),a
    ld e,$43
    ld a,(de)

look:                       ; look like item picture a, for good
    ld h,d
    ld l,$41
    ld (hl),$60
    inc l
    ld b,(hl)
    ld (hl),a
    push bc
    call $15E9              ; interactionInitGraphics
    pop bc
    ld h,d
    ld l,$42
    ld (hl),b
    dec l
    ld (hl),keeper
    jp $1E15                ; objectSetVisible80

freeze:
    ld a,$81                ; nothing else moves
thaw_a:
    ld ($CCA4),a
    ld ($CBCA),a
    ret
thaw:
    xor a
    jr thaw_a

music:
    ld ($CC51),a            ; wActiveMusic
    jp $0C74

state:
    ld e,$44
    ld a,(de)
    or a
    ret
next:                       ; the next state in a frames, for those who count
    ld e,$46
    ld (de),a
    ld h,d
    ld l,$44
    inc (hl)
    ret

hold:                       ; Link holds something up with both hands
    ld a,1
    ld ($CC6B),a
    ld a,4
    ld ($CC6A),a            ; wLinkForceState
    ret

; --- what Ganon leaves ---

power:
    call state
    jr nz,po_1
    call $1956
    and {ITEM_FLAG}
    jr nz,open
    ld hl,$D081             ; stay where he is
po_find:
    ld a,(hl)
    cp {GANON}
    jr z,po_here
    inc h
    ld a,h
    cp $E0
    jr nz,po_find
    ld a,($C4AB)
    or a
    ret nz
    call $24AD              ; objectCreatePuff
    ld a,ashes
    call look
    call $1E30              ; objectSetVisible83: on the floor
    ld a,70
    jp next
po_here:
    dec l
    ld a,(hl)
    or a
    ret z
    ld l,$8B
    ld a,(hl)
    ld b,$38
    ld c,$80
    call within
    ld e,$4B
    ld (de),a
    ld l,$8D
    ld a,(hl)
    ld b,$38
    ld c,$B8
    call within
    ld e,$4D
    ld (de),a
    ret

within:                     ; a, but no less than b and no more than c
    cp b
    jr nc,wi_1
    ld a,b
wi_1:
    cp c
    ret c
    ld a,c
    ret

open:
    ld hl,$CCBA             ; wActiveTriggers: opens the door
    set 0,(hl)
    jp $3AD9

po_1:
    dec a
    jr nz,po_2
    call $2387              ; interactionDecCounter1
    ret nz
    call $3AC6              ; getFreeInteractionSlot
    ret nz
    ld (hl),$60
    inc l
    ld (hl),power_treasure
    inc l
    ld (hl),power_subid
    call $21FD              ; objectCopyPosition
    ld a,$4D
    call $0C74
    jp next
po_2:
    dec a
    jr nz,po_3
    call $1956
    and {ITEM_FLAG}
    ret z
    call freeze
    ld a,{FOUND}
    call $0C74
    ld a,180
    jp next
po_3:
    dec a
    ret nz
    ld a,($CBA0)            ; wTextIsActive
    or a
    ret nz
    call $2387
    ret nz
    call thaw
    ld a,level_music
    call music
    ld hl,$CCBA
    set 0,(hl)
    jp next

; --- before the fight ---

pose:                       ; a dark room, but not for long
    call state
    jr nz,ps_1
    ld a,($C4AB)            ; wPaletteThread_mode
    or a
    ret nz
    ld e,$46
    ld a,(de)
    inc a
    ld (de),a
    cp 64
    ret c
    call $31FB              ; brightenRoom
    call $1956
    and {BEATEN}
    jp nz,$3AD9
    ld a,1
    jp next
ps_1:
    dec a
    jr nz,ps_2
    ld a,($C4AB)
    or a
    ret nz
    call freeze
    ld a,{FOUND}
    call $0C74
    call hold
    ld a,triforce
    call over_link
    ld a,128
    jp next
ps_2:
    call $2387
    ret nz
    call thaw
    jp $3AD9

over_link:                  ; show picture a over his head
    push af
    ld hl,$D00B
    ld e,$4B
    ld a,(hl)
    sub $0E
    ld (de),a
    ld l,$0D
    ld e,$4D
    ld a,(hl)
    ld (de),a
    pop af
    jp look

; --- before Zelda ---

scene:
    ld e,$44
    ld a,(de)
    add a,a
    ld c,a
    ld b,0
    ld hl,scenes
    add hl,bc
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    jp hl
wipe:                       ; an object
    push hl
    ld b,$40
    xor a
wi_2:
    ld (hl+),a
    dec b
    jr nz,wi_2
    pop hl
    ret
scenes:
    dw sc_wait,sc_place,sc_thanks,sc_hold,sc_peace,sc_leave,sc_credits

sc_wait:                    ; until he stands before her
    ld a,($C4AB)
    or a
    ret nz
    ld a,($CCA4)
    or a
    ret nz
    ld hl,$D00B
    ld a,(hl)
    sub {ZELDA_AT[0] - 0x12}
    cp $25
    ret nc
    ld l,$0D
    ld a,(hl)
    sub {ZELDA_AT[1] - 0x10}
    cp $21
    ret nc
    ld l,$0F
    ld a,(hl)
    or a
    ret nz
    ld a,($CC34)            ; wLinkDeathTrigger
    or a
    ret nz
    call freeze
    ld a,{SAVED}
    call music
    call $3144              ; fadeoutToWhite
    jp next

sc_place:
    ld a,($C4AB)
    or a
    ret nz
    ld h,$D0
pl_1:                       ; the fires are out
    ld l,$81
    ld a,(hl)
    cp {FIRE}
    jr nz,pl_3
    dec l
    call wipe
pl_3:
    inc h
    ld a,h
    cp $E0
    jr nz,pl_1
    ld hl,$D00B             ; Link beside her, face to face
    ld (hl),{ZELDA_AT[0]}
    ld l,$0D
    ld (hl),{ZELDA_AT[1] + 0x12}
    ld l,$08
    ld (hl),3
    call $3171              ; fadeinFromWhite
    ld a,60
    jp next

sc_thanks:
    ld a,($C4AB)
    or a
    ret nz
    call $2387
    ret nz
    ld c,thanks
    ld b,text_group
    call $184B              ; showText
    jp next

sc_hold:
    ld a,($CBA0)
    or a
    ret nz
    call hold
    ld a,triforce
    call over_link
    call $3AC6
    jr nz,ho_1
    ld (hl),keeper          ; hers
    inc l
    ld (hl),{SHOWN}
    inc l
    ld (hl),power_picture
    ld l,$4B
    ld (hl),{ZELDA_AT[0] - 0x12}
    ld l,$4D
    ld (hl),{ZELDA_AT[1]}
ho_1:
    ld a,$4D
    call $0C74
    call $3171              ; a flash of light
    ld a,192
    jp next

sc_peace:
    call $2387
    ret nz
    ld c,peace
    ld b,text_group
    call $184B
    jp next

sc_leave:
    ld a,($CBA0)
    or a
    ret nz
    ld a,$FB                ; SNDCTRL_MEDIUM_FADEOUT
    call $0C74
    call $3144
    jp next

sc_credits:
    ld a,($C4AB)
    or a
    ret nz
    ld h,$D0                ; everyone has left
cr_1:
    ld l,$80
    call wipe
    ld l,$C0                ; and what the fires left
    call wipe
    inc h
    ld a,h
    cp $E0
    jr nz,cr_1
    ld hl,$D000             ; and Link
    call wipe
    push de
    call start_again
    pop de
    xor a
    ld ($CD30),a            ; wAnimationState: the floor stands still
    ld a,$0A
    ld ($CC04),a            ; wCutsceneTrigger
    ld a,{CREDITS}
    call $0C74
    jp next
""" + quests.START_AGAIN


# --- words -----------------------------------------------------------------------

THANKS, PEACE = 0xA959, 0xAB07                # in bank 2 of the NES
LINES, LINE_COUNT, NAMES = 0xAC2E, 23, 12
FIRST_QUEST = [12, 13], [15]                  # what follows the names. "The End" waits for a
SECOND_QUEST = [16, None], [18, 19], [20, 21], [22]      # button without being told, so not 14
SIGNATURE = "NNNNN - NNN"                     # the player's name and deaths, line 17, come here
CREDIT_CHARS = {0x24: " ", 0x62: "-", 0x63: ".", 0xFC: "\xA9", 0x28: ",", 0x29: "!", 0x2D: '"'}


def closing_words(rom):
    """What is said when Zelda is saved, and what follows."""
    from .world import TEXT_CHARS
    out = []
    for at in THANKS, PEACE:
        text = ""
        for c in rom.read(2, at, 120):
            text += TEXT_CHARS[c & 0x3F] + (" " if c & 0xC0 else "")
            if c & 0xC0 == 0xC0:
                break
        else:
            raise ValueError("no end to the closing words")
        out.append(" ".join(text.split()))
    return out


def credit_lines(rom):
    """The lines of the credits, dots and all."""
    from .world import TEXT_CHARS
    lines = []
    for n in range(LINE_COUNT):
        at = rom.read(2, LINES + n, 1)[0] | rom.read(2, LINES + LINE_COUNT + n, 1)[0] << 8
        length = rom.read(2, at, 1)[0]
        lines.append("".join(CREDIT_CHARS.get(c) or TEXT_CHARS[c]
                             for c in rom.read(2, at + 2, length)))
    return lines


def pages(lines, second_quest=False):
    """The credits as [(what, [who])]; what and who are lines of words. `what` is
    empty for the last ones, which are about the player."""
    out, heading = [([lines[0].strip()], [])], []
    for line in lines[1:NAMES]:
        what, dots, who = re.match(r"([^.]*)(\.\.+)?(.*)", line).groups()
        if not dots:
            heading.append(line.strip())
        elif what.strip():
            out.append((heading + [what.strip()], [who.strip()]))
            heading = []
        else:
            out[-1][1].append(who.strip())
    return out + [([], [SIGNATURE if n is None else lines[n].strip() for n in group])
                  for group in (SECOND_QUEST if second_quest else FIRST_QUEST)]


# --- the credits screen --------------------------------------------------------

PAGES, PAGES_END = 0x4000, 0x4568 + 0x35      # bank $14
WAITS = 0x6DD2, 16                            # bank $0A: words, then $FF
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ."       # of the game's font for this screen
MORE = "0123456789\xA9\"!,-"                    # ours, in the space after it
MORE_AT = 0x20                                # 8x16 sprites from here on
COPYRIGHT = ("..####..", ".#....#.", "#..##..#", "#.#....#", "#.#....#", "#..##..#", ".#....#.", "..####..")
ACROSS = 10                                   # sprites that fit side by side
FONT = 0x4720                                 # bank $1C: letters of the text box
LETTERS_AT, CREDITS_GFX = (0x19, 0x7800), 0x95      # where they are kept; a graphics header
WHITE, CYAN = 0, 1                            # palettes
SPACING, TOP = 9, -0x58
SPARE = 0xCF00                                # the room's layout; there is no room
SIGN_AT = 0x0A, 0x7C80


def rows_of(words):
    """Rows short enough to show: a line of the screen holds ten sprites."""
    out = []
    for word in " ".join(words).split():
        if out and len((out[-1] + word).replace(" ", "")) <= ACROSS and len(out[-1] + word) < 16:
            out[-1] += " " + word
        else:
            out.append(word)
    return out


def _tile(c):
    return 2 * (LETTERS.index(c) if c in LETTERS else MORE_AT + MORE.index(c))


def _page(what, who):
    """The sprites of one page as (y, x, tile, palette), and its height."""
    out, y = [], TOP
    for block, colour in (what, CYAN), (who, WHITE):
        for line in block:
            for row in rows_of([line]):
                x = 8 - len(row) * SPACING // 2
                for c in row:
                    if c != " ":
                        out.append((y, x, _tile(c), colour))
                    x += SPACING if c != "." else SPACING - 3
                y += 16
        y += 8 if block else 0
    if y > 0:
        raise ValueError("too much on one page of the credits")
    return out, y - TOP


def _timing(listing):
    """How many frames to wait before each page. They rise a pixel every two frames; no
    more than forty sprites may be in sight at once."""
    waits, start, above = [0x20], 0, []
    for page, height in listing:
        above.append((start, page))
        waits.append(2 * height + 64)
        while True:
            later = above + [(start + waits[-1], listing[len(above)][0])] if len(above) < len(listing) else []
            if all(sum((0xE8 - (t - s) // 2 + y) % 256 < 0xA0 for s, page in later if s <= t < s + 0x1D0
                       for y, *_ in page) <= 40 for t in range(start, start + 0x400, 8)):
                break
            waits[-1] += 16
        start += waits[-1]
    return waits[:-1]


SIGN = f"""
page:                       ; h = the object, b and c = where it is
    ld l,$43
    ld a,(hl)
    cp signed
    jp nz,$3E6E             ; draws a page
    push bc
    call $3E6E
    push de
    ld bc,$0300             ; letters so far; b = 3 for " - "
    ld hl,{quests.NAME}
si_1:
    ld a,(hl+)
    or a
    jr z,si_2
    inc c
    ld a,c
    cp 5
    jr nz,si_1
si_2:
    ld a,c
    add a,b
    ld b,a
    call digits
    add a,b                 ; signs in all, {SPACING} dots each
    ld b,a
    add a,a
    add a,a
    add a,a
    add a,b
    srl a
    cpl
    add a,9
    ld b,c                  ; b letters
    ld c,a                  ; c = x of the next one
    ld hl,{SPARE + 1}
    ld de,{quests.NAME}
    inc b
    jr si_4
si_3:
    ld a,(de)
    inc de
    push hl
    and $7F
    add a,letters_low
    ld l,a
    ld a,letters_high
    adc a,0
    ld h,a
    ld a,(hl)
    pop hl
    call put
si_4:
    dec b
    jr nz,si_3
    ld a,$FF
    call put
    ld a,dash
    call put
    ld a,$FF
    call put
    call digits
    ld b,a
    cp 3
    jr c,si_5
    ld a,({quests.DEATHS + 1})
    call digit
si_5:
    ld a,b
    cp 2
    jr c,si_6
    ld a,({quests.DEATHS})
    swap a
    call digit
si_6:
    ld a,({quests.DEATHS})
    call digit
    ld a,l
    srl a
    srl a
    ld hl,{SPARE}
    ld (hl),a
    pop de
    pop bc
    push de
    call $0D3D              ; addSpritesToOam_withOffset
    pop de
    ret

digits:                     ; a = how many the deaths have
    ld a,({quests.DEATHS + 1})
    and $0F
    ld a,3
    ret nz
    ld a,({quests.DEATHS})
    and $F0
    ld a,2
    ret nz
    ld a,1
    ret

digit:
    and $0F
    add a,a
    add a,zero
put:                        ; tile a at x c, or nothing for $FF
    cp $FF
    jr z,pu_1
    push af
    ld (hl),row
    inc hl
    ld (hl),c
    inc hl
    pop af
    ld (hl+),a
    ld (hl),{WHITE}
    inc hl
pu_1:
    ld a,c
    add a,{SPACING}
    ld c,a
    ret
"""


def _signature(gb, page, row):
    """The code for the page that has the player's name on it."""
    letters = bytearray(b"\xFF" * 0x80)
    for i in range(0x21, 0x80):
        c = chr(i).upper()
        if c in LETTERS + MORE:
            letters[i] = _tile(c)
    code, _ = assemble(SIGN, SIGN_AT[1], dict(
        signed=page, row=row & 0xFF, dash=_tile("-"), zero=_tile("0"),
        letters_low=(SIGN_AT[1] - 0x80) & 0xFF, letters_high=(SIGN_AT[1] - 0x80) >> 8))
    gb.write_free(SIGN_AT[0], SIGN_AT[1] - 0x80, letters + code)
    gb.write(SIGN_AT[0], 0x6DCF, b"\xC3" + SIGN_AT[1].to_bytes(2, "little"), expect=b"\xC3\x6E\x3E")


def _credits(gb, lines, second_quest):
    texts = pages(lines, second_quest)
    listing = [_page(*page) for page in texts]
    table, data, waits = b"", b"", _timing(listing)
    for n, (what, who) in enumerate(texts):
        if SIGNATURE in who:
            row = max(y for y, *_ in listing[n][0])
            listing[n] = [s for s in listing[n][0] if s[0] != row], listing[n][1]
            _signature(gb, n, row)
    for page, _ in listing:
        table += (PAGES + 2 * len(listing) + len(data)).to_bytes(2, "little")
        data += bytes([len(page)]) + b"".join(bytes(v & 0xFF for v in sprite) for sprite in page)
    if PAGES + len(table + data) > PAGES_END or len(waits) > WAITS[1]:
        raise ValueError("the credits do not fit")
    gb.write(0x14, PAGES, table + data)
    gb.write(0x0A, WAITS[0], b"".join(w.to_bytes(2, "little") for w in waits) + b"\xFF")


def _letters(gb):
    """Our letters: those of the text box, bold, with this font's black edge."""
    out = b""
    for c in MORE.encode("latin-1"):
        ink = [[not b >> i & 1 for i in range(7, -1, -1)] for b in gb.read(0x1C, FONT + 16 * c, 16)]
        if c == 0xA9:                 # the text box does not have this one
            ink = [[False] * 8] * 5 + [[d == "#" for d in row] for row in COPYRIGHT] + [[False] * 8] * 3
        out += finish.tiles([[1 if ink[y][x] else
                              3 if any(ink[j][i] for j in range(max(y - 1, 0), min(y + 2, 16))
                                       for i in range(max(x - 1, 0), min(x + 2, 8))) else 0
                              for x in range(8)] for y in range(16)])
    return out


def _screens(gb):
    """The credits screen gets our letters in place of the names it had as pictures. The
    last screen used to go on to a secret for another game; now it leads to the title."""
    letters = _letters(gb)
    gb.write_free(*LETTERS_AT, letters)
    bank, at = art.GFX_TABLE
    at = int.from_bytes(gb.read(bank, at + 2 * CREDITS_GFX, 2), "little") + 6
    gb.write(bank, at, bytes([LETTERS_AT[0]]) + LETTERS_AT[1].to_bytes(2, "big") +
             b"\x84\x00" + bytes([0x80 | len(letters) // 16 - 1]), expect=b"\xF6\x71\xFC\x84\x00\xBF")
    code, _ = assemble("""
        ld a,($C4AB)            ; faded out?
        or a
        ret nz
        jp $0169                ; resetGame""", 0x62BD)
    # The credits begin with the scrolling names, not with what comes before them.
    gb.write(3, 0x5E8A, b"\x6D\x60", expect=b"\x92\x5E")
    gb.write(3, 0x62BD, code, expect=b"\xFA\xAB\xC4\xB7\xC0\xCD")


# --- putting it in -----------------------------------------------------------------

ASHES_TILE = 0xEA                             # of the NES monsters in the last level
SHEET, SHEET_AT = 0x1F, (0x1A, 0x7C00)        # one that foes.py leaves unused
ASHES_PICTURE, POWER_PICTURE = 0x6A, 0x6B     # subids of interaction $60


def _pictures(gb, rom):
    sprites = NesSprites(rom, 9)
    ashes = finish.dots(sprites.tile(ASHES_TILE) + sprites.tile(ASHES_TILE + 2))
    power = art.decompress(gb, *items.ICONS["triforce"].where)      # with its own dark edge
    gb.write_free(*SHEET_AT, finish.tiles(finish.finish(ashes, finish.ASHES)) + power)
    gb.write(0x3F, 0x5AFB + 3 * SHEET, bytes([SHEET_AT[0]]) + (SHEET_AT[1] | 0x8000).to_bytes(2, "big"))
    for picture, tile, palette in (ASHES_PICTURE, 0, items.ORANGE), (POWER_PICTURE, 4, items.RED):
        gb.write(0x3F, 0x66DC + 3 * picture, bytes([SHEET, tile, palette << 4 | items.TWO]),
                 expect=b"\0\0\0")


def install(gb, rom, texts, keeper, box, music, second_quest=False):
    """`texts` takes the words, `keeper` is the id of the object, `box` how text is
    shown, `music` that of the last level."""
    thanks, peace = (texts.add(box + game_text(line) + b"\0") for line in closing_words(rom))
    names = dict(look_setting=options.LOOK, keeper=keeper, thanks=thanks, peace=peace, text_group=texts.GROUP, level_music=music,
                 ashes=ASHES_PICTURE, power_picture=POWER_PICTURE,
                 triforce=ITEMS[0x1B].picture, power_treasure=ITEMS[TRIFORCE_OF_POWER].treasure,
                 power_subid=ITEMS[TRIFORCE_OF_POWER].subid)
    gb.write(BANK, 0x4000, assemble(CODE, 0x4000, names)[0])
    _pictures(gb, rom)
    _credits(gb, credit_lines(rom), second_quest)
    _screens(gb)
