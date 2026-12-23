#!/usr/bin/env python3
"""Make the page that builds the ROM in a browser: one file, nothing to install.

    python tools/make_page.py [OUT.html] [--pyodide pyodide-X.tgz]

Puts page/page.html, the package `seasonal` and Pyodide (Python for the browser) into one
HTML file that also works without the internet. Pyodide comes from npm, once; it is kept
in build/. No ROM is needed here, and nothing of one is in the page.
"""
import argparse
import base64
import gzip
import hashlib
import io
import os
import tarfile
import urllib.request
import zipfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
VERSION = "0.29.5"
URL = f"https://registry.npmjs.org/pyodide/-/pyodide-{VERSION}.tgz"
SHA512 = "TkYrUv9m8QmfImADKRmpwZulL48E0uUaBSO+dvRQKyAJc0qh9gu7jn8btyHPh3NZm1r2IH2YrJhIr7Q2B9urAw=="
PACKED = "pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "pyodide-lock.json"


def pyodide(path):
    path = path or os.path.join(ROOT, "build", f"pyodide-{VERSION}.tgz")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with urllib.request.urlopen(URL) as r:
            data = r.read()
        with open(path, "wb") as f:
            f.write(data)
    with open(path, "rb") as f:
        data = f.read()
    if base64.b64encode(hashlib.sha512(data).digest()).decode() != SHA512:
        raise SystemExit(f"{path} is not Pyodide {VERSION} as published")
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        return {n: t.extractfile("package/" + n).read() for n in (*PACKED, "python_stdlib.zip")}


def package():
    """The builder as a zip that Python can import from; the same bytes for the same source."""
    out, folder = io.BytesIO(), os.path.join(ROOT, "seasonal")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(os.listdir(folder)):
            if name.endswith(".py") and name != "__main__.py":
                with open(os.path.join(folder, name), "rb") as f:
                    z.writestr(zipfile.ZipInfo("seasonal/" + name), f.read(), zipfile.ZIP_DEFLATED)
    return out.getvalue()


def page(files):
    def text(name):
        with open(os.path.join(ROOT, "page", name), encoding="utf-8") as f:
            return f.read()
    parts = {n: gzip.compress(files[n], 9, mtime=0) for n in PACKED}
    parts.update({"python_stdlib.zip": files["python_stdlib.zip"], "seasonal.zip": package()})
    blocks = "\n".join(f'<script type="text/plain" data-part="{n}">{base64.b64encode(d).decode()}</script>'
                       for n, d in parts.items())
    html = text("page.html")
    for mark, inside in ("/*WORKER*/", text("worker.js")), ("/*MAIN*/", text("main.js")), ("<!--PARTS-->", blocks):
        if html.count(mark) != 1 or "</script" in inside.replace(blocks, ""):
            raise SystemExit(f"{mark} can't be filled in")
        html = html.replace(mark, inside)
    return html


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", nargs="?", default=os.path.join(ROOT, "build", "project-seasonal.html"))
    ap.add_argument("--pyodide", metavar="TGZ", help="use this copy instead of getting it from npm")
    args = ap.parse_args()
    html = page(pyodide(args.pyodide))
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"wrote {args.out} ({len(html) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
