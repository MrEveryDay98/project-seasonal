// Runs the builder: Python (Pyodide) with the package `seasonal`, away from the page itself.
let py, page;

const open64 = async (text, packed) => {
  const raw = atob(text), bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  if (!packed) return bytes;
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
};

async function start(parts) {
  const text = async (name) => new TextDecoder().decode(await open64(parts[name], true));
  // Pyodide asks for its files by name; they are all in the page already.
  const files = {
    "pyodide.asm.wasm": ["application/wasm", await open64(parts["pyodide.asm.wasm"], true)],
    "python_stdlib.zip": ["application/zip", await open64(parts["python_stdlib.zip"], false)],
    "pyodide-lock.json": ["application/json", await open64(parts["pyodide-lock.json"], true)],
  };
  self.fetch = async (what) => {
    const name = String(what.url || what).split("/").pop().split("?")[0];
    if (!files[name]) throw new Error("not in the page: " + name);
    return new Response(files[name][1], { headers: { "Content-Type": files[name][0] } });
  };
  (0, eval)(await text("pyodide.js"));
  (0, eval)(await text("pyodide.asm.js") + "\n;globalThis._createPyodideModule = _createPyodideModule;");
  py = await self.loadPyodide({ indexURL: "https://in.the.page/" });
  py.FS.writeFile("/seasonal.zip", await open64(parts["seasonal.zip"], false));
  py.FS.mkdir("/roms");
  py.runPython("import sys; sys.path.insert(0, '/seasonal.zip')");
  page = py.pyimport("seasonal.page");
}

const plain = (e) => {               // the words of a ValueError are meant for the player
  const last = String(e.message || e).trim().split("\n").pop();
  const m = /^ValueError: (.*)/.exec(last);
  return { error: m ? m[1] : "Something went wrong inside the builder.", details: String(e.message || e) };
};

const jobs = {
  start: ({ parts }) => start(parts).then(() => ({})),
  identify({ name, data }) {
    const found = page.identify(py.toPy(new Uint8Array(data)).tobytes(), name);
    const out = [];
    for (const one of found) {
      const slot = one.get("slot"), error = one.get("error");
      if (!error) {
        const rom = one.get("data").toJs();
        py.FS.writeFile(`/roms/${slot}.rom`, rom);
      }
      out.push({ name: one.get("name"), slot: slot || null, note: one.get("note"), error, music: one.get("music") });
    }
    found.destroy();
    return { found: out };
  },
  build({ slots, settings, art, alone }) {
    const tell = (done, what) => postMessage({ tell: { done, what } });
    const rom = page.make("/roms", py.toPy(slots), settings, art, alone, tell);
    const bytes = rom.toJs();
    rom.destroy();
    return { rom: bytes };
  },
};

let line = Promise.resolve();        // one thing at a time
onmessage = ({ data: { id, job, ...rest } }) => {
  line = line.then(async () => {
    try { postMessage({ id, ...(await jobs[job](rest)) }); }
    catch (e) { postMessage({ id, ...plain(e) }); }
  });
};
