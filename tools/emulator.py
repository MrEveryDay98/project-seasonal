"""The emulator the checks play the game in: `PyBoy`, or mGBA behind the same functions.

mGBA runs the game more than twice as fast. It is used if its library and a C compiler are
there (`apt install libmgba-dev gcc`), and PyBoy (`pip install pyboy`) if not. Put
`EMULATOR=pyboy` or `EMULATOR=mgba` before a check to choose. A few checks need PyBoy: what
is played on the sound channels, and what a grey Game Boy shows.

With both, a frame ends when the game's own variables can be seen. When the game is late it
may still be at work in another bank of memory, and a check would read and write that.
"""
import ctypes
import hashlib
import os
import subprocess
import tempfile
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
KEYS = {k: 1 << i for i, k in enumerate(("a", "b", "select", "start", "right", "left", "up", "down"))}
BATTERY = {0: 0, 2: 0x2000, 3: 0x8000, 4: 0x20000, 5: 0x10000}     # by a byte of the header
SOONER = 66                                     # frames: PyBoy shows the logo of the console first
HOOK = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_int)


def _library():
    source = os.path.join(HERE, "emulator.c")
    with open(source, "rb") as f:
        name = f"emulator-{hashlib.sha256(f.read()).hexdigest()[:12]}.so"
    folder = os.path.join(HERE, "..", "build")
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        handle, new = tempfile.mkstemp(dir=folder)
        os.close(handle)
        try:
            subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-w", source, "-o", new, "-lmgba"],
                           check=True, capture_output=True)
            os.replace(new, path)               # several checks may start at once
        except BaseException:
            os.remove(new)
            raise
    lib = ctypes.CDLL(path)
    lib.console_new.restype = ctypes.c_void_p
    lib.console_new.argtypes = ctypes.c_char_p, HOOK
    for f in ("free", "tick", "hook", "keys", "read", "write", "registers", "picture", "state_size",
              "save", "load", "battery", "insert"):
        getattr(lib, "console_" + f).argtypes = ctypes.c_void_p, *{
            "tick": [ctypes.c_int], "hook": [ctypes.c_int] * 2, "keys": [ctypes.c_int],
            "read": [ctypes.c_int] * 3 + [ctypes.c_char_p], "write": [ctypes.c_int] * 3 + [ctypes.c_char_p],
            "battery": [ctypes.c_char_p, ctypes.c_int], "insert": [ctypes.c_char_p, ctypes.c_int],
        }.get(f, [ctypes.c_char_p] if f in ("registers", "picture", "save", "load") else [])
    return lib


class Memory:
    def __init__(self, console):
        self.console = console

    @staticmethod
    def _where(key):
        bank, at = key if isinstance(key, tuple) else (-1, key)
        return bank, at, isinstance(at, slice)

    def __getitem__(self, key):
        bank, at, many = self._where(key)
        first, n = (at.start, at.stop - at.start) if many else (at, 1)
        out = ctypes.create_string_buffer(n)
        LIB.console_read(self.console, bank, first, n, out)
        return list(out.raw)[::at.step or 1] if many else out.raw[0]

    def __setitem__(self, key, value):
        bank, at, many = self._where(key)
        if many:
            data = bytes([value] * (at.stop - at.start) if isinstance(value, int) else value)
            if len(data) != at.stop - at.start or at.step not in (None, 1):
                raise ValueError("that does not fit")
            at = at.start
        else:
            data = bytes([value])
        LIB.console_write(self.console, bank, at, len(data), data)


class Mgba:
    """As much of PyBoy's interface as the checks use."""
    def __init__(self, path, window="null", cgb=True, sound_emulated=True):
        if not cgb:
            raise ValueError("only PyBoy plays the grey Game Boy")
        self.path, self.frame_count, self.held, self.later = path, 0, 0, []
        self.hooks, self.failed, self.early = {}, None, SOONER
        self._call = HOOK(self._hooked)         # must live as long as the console
        self.console = LIB.console_new(os.fsencode(path), self._call)
        if not self.console:
            raise OSError(f"cannot start {path}")
        self.memory = Memory(self.console)
        if os.path.exists(path + ".ram"):
            with open(path + ".ram", "rb") as f:
                data = f.read()
            LIB.console_insert(self.console, data, min(len(data), BATTERY[self.memory[0, 0x149]]))

    def set_emulation_speed(self, speed):
        pass

    def tick(self, count=1, render=True, sound=True):
        wait = min(count, self.early)           # so that both are as far after a tick
        self.early, self.frame_count, count = self.early - wait, self.frame_count + wait, count - wait
        while self.later and count:             # buttons that were only touched
            LIB.console_tick(self.console, 1)
            self.frame_count += 1
            count -= 1
            for name, left in self.later[:]:
                self.later.remove((name, left))
                if left > 1:
                    self.later.append((name, left - 1))
                else:
                    self.button_release(name)
        LIB.console_tick(self.console, count)
        self.frame_count += count
        if self.failed:
            failed, self.failed = self.failed, None
            raise failed
        return True

    def button_press(self, name):
        self.held |= KEYS[name]
        LIB.console_keys(self.console, self.held)

    def button_release(self, name):
        self.held &= ~KEYS[name]
        LIB.console_keys(self.console, self.held)

    def button(self, name, delay=1):
        self.button_press(name)
        self.later.append((name, delay))

    @property
    def screen(self):
        from PIL import Image
        out = ctypes.create_string_buffer(160 * 144 * 3)
        LIB.console_picture(self.console, out)
        return SimpleNamespace(image=Image.frombytes("RGB", (160, 144), out.raw).convert("RGBA"))

    @property
    def register_file(self):
        out = ctypes.create_string_buffer(12)
        LIB.console_registers(self.console, out)
        af, bc, de, hl, sp, pc = (int.from_bytes(out.raw[i:i + 2], "little") for i in range(0, 12, 2))
        return SimpleNamespace(A=af >> 8, F=af & 255, B=bc >> 8, C=bc & 255, D=de >> 8, E=de & 255,
                               HL=hl, SP=sp, PC=pc)

    def hook_register(self, bank, address, call, context):
        if (bank, address) in self.hooks:
            raise ValueError("there is a hook already")
        self.hooks[bank, address] = call, context
        LIB.console_hook(self.console, address, 1)

    def hook_deregister(self, bank, address):
        del self.hooks[bank, address]
        LIB.console_hook(self.console, address, -1)

    def _hooked(self, bank, address):
        if (known := self.hooks.get((bank, address))) and not self.failed:
            try:
                known[0](known[1])
            except Exception as e:              # it cannot pass through C
                self.failed = e

    def save_state(self, file):
        out = ctypes.create_string_buffer(LIB.console_state_size(self.console))
        if not LIB.console_save(self.console, out):
            raise OSError("cannot save the state")
        file.write(out.raw)

    def load_state(self, file):
        if not LIB.console_load(self.console, file.read()):
            raise OSError("cannot load the state")

    def stop(self, save=True):
        if self.console and save:
            size = BATTERY[self.memory[0, 0x149]]
            out = ctypes.create_string_buffer(size)
            LIB.console_battery(self.console, out, size)
            with open(self.path + ".ram", "wb") as f:
                f.write(out.raw)
        if self.console:
            LIB.console_free(self.console)
        self.console = None


def _pyboy():
    from pyboy import PyBoy as Original

    class Settled(Original):
        def tick(self, *args, **more):
            going = super().tick(*args, **more)
            if self.memory[0xFF70] & 7 > 1:
                going = super().tick(1, *args[1:], **more)
            return going
    return Settled


LIB, wanted = None, os.environ.get("EMULATOR", "")
if wanted not in ("", "mgba", "pyboy"):
    raise SystemExit("EMULATOR is mgba or pyboy")
if wanted != "pyboy":
    try:
        LIB = _library()
    except (OSError, subprocess.CalledProcessError):
        if wanted:
            raise
PyBoy = Mgba if LIB else _pyboy()
