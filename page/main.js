"use strict";
const $ = (id) => document.getElementById(id);
const make = (tag, props = {}, ...inside) => {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...inside);
  return e;
};

const GAMES = [
  { slot: "nes", name: "The Legend of Zelda", what: "NES. Needed", shell: "#aaa69c", label: "#c9a13b", kind: "nes",
    version: "US version, Rev 1", md5: "f4095791987351be68674a9355b266bc" },
  { slot: "seasons", name: "Oracle of Seasons", what: "Game Boy Color. Needed", shell: "#b9342b", label: "#f0c057",
    version: "US version", md5: "f2dc6c4e093e4f8c6cbea80e8dbd62cb" },
  { slot: "ages", name: "Oracle of Ages", what: "Optional. Adds its music, and art for Patra, the book and the bait", shell: "#2f62ab", label: "#a9cdf0",
    version: "US version", md5: "c4639cc61c049e5a085526bb6cac03bb" },
  { slot: "awakening", name: "Link's Awakening DX", what: "Optional. Adds its music, and art for Lanmola, the rod and the letter", shell: "#3c3a40", label: "#6fae5c",
    version: "US version 1.2", md5: "7351daa3c0a91d8f6fe2fbcca6182478" },
];
const CHOICES = [
  { name: "quests", title: "Quests", options: [["first", "First quest only"], ["both", "Both quests"]] },
  { name: "look", title: "Graphics", options: [["seasons", "Oracle of Seasons"], ["nes", "Zelda 1"]] },
  { name: "sword", title: "Sword", options: [["swing", "Swing"], ["stab", "Stab"]] },
  { name: "walk", title: "Walking", options: [["eight", "8 directions"], ["four", "4 directions"]] },
  { name: "music", title: "Music", options: [["seasons", "Oracle of Seasons"], ["nes", "Zelda 1"], ["ages", "Oracle of Ages"], ["awakening", "Link's Awakening"]] },
  { name: "sound", title: "Sounds", options: [["seasons", "Oracle of Seasons"], ["nes", "Zelda 1"]] },
  { name: "art", title: "Patra and Lanmola", options: [["seasons", "Redrawn from Seasons"], ["nes", "From the NES"]] },
];
const have = {}, trouble = {}, cards = {};
let ready = false, broken = "", checking = 0, building = false, rom = null;

// --- the builder ------------------------------------------------------------------
const waiting = new Map();
let worker, next = 0;
function ask(job, rest = {}, move = []) {
  return new Promise((done) => {
    waiting.set(++next, done);
    worker.postMessage({ id: next, job, ...rest }, move);
  });
}
async function begin() {
  if (typeof WebAssembly !== "object" || typeof DecompressionStream !== "function") {
    broken = "This browser is too old for the builder. Use a current version of Chrome, Edge, Firefox or Safari.";
    return show();
  }
  try {
    worker = new Worker(URL.createObjectURL(new Blob([$("worker").textContent], { type: "text/javascript" })));
  } catch (e) {
    broken = "This browser doesn't let the page run the builder. Try Chrome, Edge or Firefox.";
    return show();
  }
  worker.onmessage = ({ data }) => {
    if (data.tell) return progress(data.tell.done, data.tell.what);
    const done = waiting.get(data.id);
    waiting.delete(data.id);
    done(data);
  };
  worker.onerror = (e) => { broken = "The builder stopped. Reload the page to try again."; console.error(e.message); building = false; show(); };
  const parts = {};
  for (const e of document.querySelectorAll("script[data-part]")) { parts[e.dataset.part] = e.textContent.trim(); e.remove(); }
  const answer = await ask("start", { parts });
  if (answer.error) { broken = "The builder couldn't start in this browser. Try another one."; console.error(answer.details); }
  ready = !answer.error;
  show();
}

// --- the games ---------------------------------------------------------------------
function draw() {
  for (const g of GAMES) {
    const state = make("p", { className: "state" }), what = make("p", { className: "what", textContent: g.what });
    const cart = make("div", { className: "cart " + (g.kind || "") });
    cart.style.setProperty("--shell", g.shell);
    cart.style.setProperty("--label", g.label);
    const pick = make("button", { type: "button", className: "pick", onclick: () => { $("file").value = ""; $("file").click(); } },
      make("div", { className: "well" }, cart), make("h3", { textContent: g.name }));
    const out = make("button", { type: "button", className: "link", textContent: "Remove", onclick: () => { delete have[g.slot]; stale(); pick.focus(); } });
    out.setAttribute("aria-label", "Remove " + g.name);
    const sum = make("p", { className: "sum" }, `MD5, ${g.version}`,
      make("code", {}, g.md5.slice(0, 16), make("wbr"), g.md5.slice(16)));
    const slot = make("div", { className: "slot" }, pick, state, what, out, sum);
    cards[g.slot] = { slot, state, what, out, pick };
    $("carts").append(slot);
  }
  for (const c of CHOICES) {
    const options = make("div", { className: "options" });
    options.setAttribute("role", "radiogroup");
    options.setAttribute("aria-label", c.title);
    c.options.forEach(([value, words], i) => options.append(make("label", {},
      make("input", { type: "radio", name: c.name, value, checked: !i }), make("span", { textContent: words }))));
    $("choices").append(make("fieldset", {}, make("div", { className: "name", textContent: c.title }), options,
      make("p", { className: "hint", id: "hint-" + c.name, hidden: true })));
  }
}
async function add(files) {
  if (building) return;
  for (const k of Object.keys(trouble)) delete trouble[k];
  const list = [...files], other = trouble.other = [];
  checking += list.length;
  show();
  for (const f of list) {
    let answer;
    if (f.size > 32 << 20) answer = { found: [{ name: f.name, error: "This file is too big to be one of the games." }] };
    else try {
      const data = await f.arrayBuffer();
      answer = await ask("identify", { name: f.name, data }, [data]);
    } catch (e) { answer = { error: "This file can't be read. If it's a folder, add the ROMs in it instead." }; }
    for (const one of answer.found || [{ name: f.name, error: answer.error }]) {
      if (!one.error) { have[one.slot] = one; delete trouble[one.slot]; }
      else if (one.slot && !have[one.slot]) trouble[one.slot] = one.error;
      else other.push([one.name, one.error]);
    }
    checking--;
    stale();
  }
}

// --- what is seen ---------------------------------------------------------------------
const chosen = (name) => document.querySelector(`input[name="${name}"]:checked`).value;
function stale() { rom = null; show(); }
function progress(done, what) {
  $("status").querySelector("strong").textContent = what;
  $("status").querySelector("i").style.width = Math.max(3, done * 100) + "%";
}
function say(title, small) {
  $("status").replaceChildren(make("strong", { textContent: title }), make("span", { className: "small", textContent: small || "" }));
}
function show() {
  for (const g of GAMES) {
    const c = cards[g.slot], one = have[g.slot];
    c.slot.className = "slot" + (one ? " full" : trouble[g.slot] ? " bad" : "");
    c.state.replaceChildren(...(one ? [make("i", { className: "tick" }), one.note] : [trouble[g.slot] || ""]));
    c.state.hidden = !one && !trouble[g.slot];
    c.what.hidden = !!one;
    c.out.hidden = !one || building;
    c.pick.disabled = building;
  }
  const other = trouble.other || [];
  $("trouble").hidden = !other.length;
  $("trouble").replaceChildren(...other.map(([name, words]) => make("p", {}, make("b", { textContent: name }), ": " + words)));

  for (const slot of ["ages", "awakening"]) {
    const input = document.querySelector(`input[name="music"][value="${slot}"]`);
    input.disabled = !(have[slot] && have[slot].music);
    if (input.disabled && input.checked) document.querySelector('input[name="music"]').checked = true;
  }
  const missing = GAMES.slice(2).filter((g) => !have[g.slot]).map((g) => g.name);
  $("hint-music").hidden = !missing.length;
  $("hint-music").textContent = `Add ${missing.join(" or ")} above to use its music.`;
  const lent = [have.ages && "Patra comes from Oracle of Ages", have.awakening && "Lanmola comes from Link's Awakening"].filter(Boolean);
  for (const i of document.querySelectorAll('input[name="art"]')) i.disabled = lent.length === 2;
  $("hint-art").hidden = false;
  $("hint-art").textContent = lent.length ? lent.join(", and ") + "." + (lent.length === 1 ? " This choice is for the other one." : "")
    : "Seasons has nothing like these two bosses. This can't be changed in the game.";
  $("hint-quests").hidden = false;
  $("hint-quests").textContent = "A first-quest save works in either ROM, so you can start with the first quest and add the second later.";
  $("choices").inert = building;

  const need = GAMES.slice(0, 2).filter((g) => !have[g.slot]).map((g) => g.name);
  $("go").hidden = !!rom;
  $("save").hidden = !rom;
  $("go").disabled = !ready || building || checking > 0 || need.length > 0;
  if (building) return;
  if (broken) say("The builder can't run", broken);
  else if (rom) say("Your ROM is ready", (rom.size > 0x200000 ? "4 MB, with both quests." : "2 MB, with the first quest.") + " Change anything above to build a different one.");
  else if (trouble.build) say("The ROM couldn't be built", trouble.build);
  else if (checking > 0) say(ready ? "Checking your games" : "Getting the builder ready", "Your games are checked as soon as it is.");
  else if (need.length) say(`Add ${need.join(" and ")} to begin`, ready ? "" : "The builder is getting ready in the meantime.");
  else if (!ready) say("Getting the builder ready", "This takes a few seconds.");
  else say("Ready to build", "This takes about half a minute.");
}

$("go").onclick = async () => {
  building = true;
  delete trouble.build;
  show();
  $("status").replaceChildren(make("strong", { textContent: "Starting" }), make("div", { className: "bar" }, make("i")));
  const settings = CHOICES.filter((c) => !["quests", "art"].includes(c.name)).map((c) => `${c.name}=${chosen(c.name)}`).join(",");
  const answer = await ask("build", { slots: Object.keys(have), settings, art: chosen("art"), alone: chosen("quests") === "first" });
  building = false;
  if (answer.error) { trouble.build = answer.error; console.error(answer.details); }
  else rom = new Blob([answer.rom], { type: "application/octet-stream" });
  show();
  (rom ? $("save") : $("go")).focus();
};
$("save").onclick = () => {
  const url = URL.createObjectURL(rom);
  make("a", { href: url, download: "project-seasonal.gbc" }).click();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
};
$("choices").onchange = stale;
$("choices").onsubmit = (e) => e.preventDefault();
$("file").onchange = (e) => add(e.target.files);
let inside = 0;
addEventListener("dragenter", (e) => { e.preventDefault(); inside++; $("over").hidden = building; });
addEventListener("dragleave", () => { if (--inside <= 0) { inside = 0; $("over").hidden = true; } });
addEventListener("dragover", (e) => e.preventDefault());
addEventListener("drop", (e) => { e.preventDefault(); inside = 0; $("over").hidden = true; add(e.dataTransfer.files); });

draw();
show();
begin();
