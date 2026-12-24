import io
import re
import zipfile
from pathlib import Path

from seasonal import page

LOGO = bytes.fromhex("CEED6666")
FOLDER = Path(__file__).parent.parent / "page"


def cartridge(title):
    data = bytearray(0x8000)
    data[0x104:0x108] = LOGO
    data[0x134:0x134 + len(title)] = title
    return bytes(data)


def only(data, name="a file"):
    [one] = page.identify(data, name)
    return one


def test_says_what_is_wrong():
    assert "isn't an NES or Game Boy" in only(b"hello")["error"]
    assert only(b"")["error"]
    changed = only(cartridge(b"ZELDA DIN"))
    assert changed["slot"] == "seasons" and "not the unmodified US version" in changed["error"]
    assert "four that can be used" in only(cartridge(b"TETRIS"))["error"]
    assert "original games" in only(cartridge(b"SEASONAL"))["error"]
    nes = only(b"NES\x1a" + bytes([8]) + bytes(200000))
    assert nes["slot"] == "nes" and nes["error"]


def test_looks_into_zips():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("folder/one.gbc", cartridge(b"ZELDA NAYRU"))
        z.writestr("read me.txt", "nothing")
        z.writestr("two.GB", cartridge(b"ZELDA"))
    assert [(o["name"], o["slot"]) for o in page.identify(out.getvalue(), "x.zip")] == [
        ("one.gbc", "ages"), ("two.GB", "awakening")]
    empty = io.BytesIO()
    with zipfile.ZipFile(empty, "w") as z:
        z.writestr("a.txt", "a")
    assert "no NES or Game Boy ROM" in only(empty.getvalue())["error"]
    assert "can't be opened" in only(out.getvalue()[:60])["error"]


def test_the_page_offers_what_the_builder_has():
    from seasonal import options
    script = (FOLDER / "main.js").read_text()
    for name, values in options.SETTINGS.items():
        line = re.search(rf'name: "{name}".*', script)[0]
        assert re.findall(r'\["(\w+)", ', line) == list(values)
    # and hands on all of them: whatever is not one of these two is a setting
    others = {"quests", "art"}
    assert set(re.findall(r'{ name: "(\w+)", title: "[^"]*", options', script)) == set(options.SETTINGS) | others
    left_out = re.search(r"CHOICES.filter\(\(c\) => !\[(.*?)\]", script)[1]
    assert set(re.findall(r'"(\w+)"', left_out)) == others
    assert dict(re.findall(r'slot: "(\w+)".*?md5: "(\w+)"', script, re.S)) == page.CHECKSUMS
