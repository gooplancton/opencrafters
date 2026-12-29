// OpenCrafters web app: a small single-page app with no build step.

const $app = document.getElementById("app");

// ---------------------------------------------------------------- helpers

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

async function api(path, opts = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).error || msg; } catch {}
    throw new Error(msg);
  }
  return res.status === 204 ? null : res.json();
}

function timeAgo(iso) {
  if (!iso) return "";
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 45) return "just now";
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

const DIFFICULTY = {
  very_easy: ["Very easy", "chip-green"],
  easy: ["Easy", "chip-green"],
  medium: ["Medium", "chip-amber"],
  hard: ["Hard", "chip-red"],
};
const difficultyChip = (d) => {
  if (!d) return "";
  const [label, cls] = DIFFICULTY[d] || [d, ""];
  return `<span class="chip ${cls}">${esc(label)}</span>`;
};

const LANG_COLORS = {
  python: "#ffd43b", javascript: "#f7df1e", typescript: "#5aa9ff", go: "#4dd0e1", rust: "#f4a37b",
  ruby: "#ff6b6b", java: "#f0a35e", c: "#a8b9cc", cpp: "#7fb0e0", csharp: "#b48cff", kotlin: "#c792ea",
  haskell: "#b39ddb", elixir: "#c792ea", zig: "#f7a41d", php: "#9fa8da", swift: "#ff8a65",
};
const langBadge = (l) =>
  `<span class="lang-badge" style="background:${LANG_COLORS[l.slug] || "#9aa1b5"}">${esc(l.slug.slice(0, 2).toUpperCase())}</span>`;

const COURSE_COLORS = ["#7c5cff", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#ec4899", "#14b8a6"];
const courseColor = (slug) => COURSE_COLORS[[...slug].reduce((a, c) => a + c.charCodeAt(0), 0) % COURSE_COLORS.length];

function toast(html, kind = "") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.innerHTML = html;
  document.getElementById("toasts").appendChild(el);
  setTimeout(() => el.remove(), 5000);
}

function cmdBlock(lines, prompt = "$") {
  const text = lines.join("\n");
  const html = lines.map((l) => `<span class="prompt">${prompt} </span>${esc(l)}`).join("\n");
  return `<div class="cmd"><pre>${html}</pre><button class="btn btn-sm copy" data-copy="${esc(text)}">Copy</button></div>`;
}

document.addEventListener("click", async (e) => {
  const copy = e.target.closest("[data-copy]");
  if (copy) {
    try {
      await navigator.clipboard.writeText(copy.dataset.copy);
      copy.textContent = "Copied!";
    } catch {
      copy.textContent = "Press Ctrl+C";
    }
    setTimeout(() => (copy.textContent = "Copy"), 1500);
    return;
  }
  const a = e.target.closest("a[href]");
  if (a && !e.defaultPrevented && a.origin === location.origin && !a.target && !e.metaKey && !e.ctrlKey && !e.shiftKey && !a.pathname.startsWith("/git/")) {
    e.preventDefault();
    navigate(a.pathname);
  }
});

// ---------------------------------------------------------------- ANSI -> HTML

class AnsiRenderer {
  constructor() { this.classes = new Set(); this.fg = null; this.carry = ""; }
  render(chunk) {
    let text = this.carry + chunk;
    this.carry = "";
    // Keep incomplete escape sequences (CSI, or OSC until its BEL) for the next chunk.
    const osc = text.lastIndexOf("\x1b]");
    if (osc >= 0 && text.indexOf("\x07", osc) < 0) { this.carry = text.slice(osc); text = text.slice(0, osc); }
    const partial = text.match(/\x1b(\[[0-9;]*)?$/);
    if (partial) { this.carry = partial[0] + this.carry; text = text.slice(0, partial.index); }
    let out = "";
    let last = 0;
    const re = /\x1b\[([0-9;]*)([A-Za-z])|\x1b\](\d+);([^\x07]*)\x07/g;
    let m;
    while ((m = re.exec(text))) {
      out += this.span(text.slice(last, m.index));
      last = re.lastIndex;
      if (m[2] === "m") this.apply(m[1]);
      // OSC 7777 carries a waveform (base64 JSON) emitted by hardware course testers.
      if (m[3] === "7777") out += renderWaveform(m[4]);
      // OSC 7779 carries pictures (base64 JSON), e.g. what a graphics card should show and what it shows.
      if (m[3] === "7779") out += renderImages(m[4]);
      // OSC 7780 carries a memory map and 7781 a cache replay (base64 of zlib-compressed JSON), drawn by their own elements.
      const picture = { 7780: "memory-map", 7781: "cache-replay" }[m[3]];
      if (picture && /^[A-Za-z0-9+/=]+$/.test(m[4])) out += `<${picture} data-content="${m[4]}"></${picture}>`;
      // OSC 7778 hide/show: text meant for terminals only (e.g. a text waveform).
      if (m[3] === "7778") this.hidden = m[4] === "hide";
    }
    out += this.span(text.slice(last));
    return out;
  }
  apply(params) {
    for (const p of (params || "0").split(";").map(Number)) {
      if (p === 0) { this.classes.clear(); this.fg = null; }
      else if (p === 1) this.classes.add("a-b");
      else if (p === 2) this.classes.add("a-d");
      else if (p === 3) this.classes.add("a-i");
      else if (p === 4) this.classes.add("a-u");
      else if (p === 22) { this.classes.delete("a-b"); this.classes.delete("a-d"); }
      else if (p === 39) this.fg = null;
      else if ((p >= 30 && p <= 37) || (p >= 90 && p <= 97)) this.fg = `fg-${p}`;
    }
  }
  span(s) {
    if (!s || this.hidden) return "";
    const cls = [...this.classes, this.fg].filter(Boolean).join(" ");
    return cls ? `<span class="${cls}">${esc(s)}</span>` : esc(s);
  }
}

// stageGroups splits a course's stages into "Base stages" and one group per
// extension, ordered by where each group's first stage falls in the course.
function stageGroups(c) {
  return [{ slug: "", name: "Base stages", description_html: "" }, ...c.extensions]
    .map((g) => ({ ...g, stages: c.stages.filter((s) => (s.extension || "") === g.slug) }))
    .filter((g) => g.stages.length)
    .sort((a, b) => a.stages[0].number - b.stages[0].number);
}

// ---------------------------------------------------------------- waveforms

// Renders {title, start, marker, signals: [{name, width, values, expected?}]}
// as an SVG timing diagram. Values are numbers, or null for X/unknown.
function renderWaveform(b64) {
  let w;
  try { w = JSON.parse(atob(b64)); } catch { return ""; }
  const n = Math.max(...w.signals.map((sig) => sig.values.length), 1);
  const nameW = 120, rowH = 30, top = 22;
  const cw = Math.max(10, Math.min(34, Math.floor(820 / n)));
  const width = nameW + n * cw + 10;
  const height = top + w.signals.length * rowH + 8;
  const x = (i) => nameW + i * cw;
  const hex = (v, width) => (v === null ? "x" : width === 1 ? String(v) : v.toString(16));
  let svg = "";

  // Cycle axis.
  const every = cw >= 24 ? 1 : cw >= 14 ? 5 : 10;
  for (let i = 0; i < n; i++) {
    const cycle = w.start + i;
    if (cycle % every === 0) {
      svg += `<line x1="${x(i)}" y1="${top - 4}" x2="${x(i)}" y2="${height}" class="wv-grid"/>`;
      svg += `<text x="${x(i) + 2}" y="${top - 8}" class="wv-axis">${cycle}</text>`;
    }
  }
  if (w.marker !== undefined && w.marker !== null) {
    const mi = w.marker - w.start;
    svg += `<rect x="${x(mi)}" y="${top - 4}" width="${cw}" height="${height - top + 4}" class="wv-marker"/>`;
  }

  w.signals.forEach((sig, r) => {
    const y0 = top + r * rowH + 4, y1 = y0 + rowH - 10;
    svg += `<text x="4" y="${(y0 + y1) / 2 + 4}" class="wv-name">${esc(sig.name)}${sig.width > 1 ? `[${sig.width - 1}:0]` : ""}</text>`;
    // Mismatches with the expected values.
    (sig.expected || []).forEach((e, i) => {
      if (e !== null && e !== undefined && e !== sig.values[i]) {
        svg += `<rect x="${x(i)}" y="${y0 - 2}" width="${cw}" height="${y1 - y0 + 4}" class="wv-bad"><title>cycle ${w.start + i}: expected ${hex(e, sig.width)}, got ${hex(sig.values[i], sig.width)}</title></rect>`;
      }
    });
    if (sig.width === 1) {
      let d = "";
      sig.values.forEach((v, i) => {
        if (v === null) {
          svg += `<rect x="${x(i)}" y="${y0}" width="${cw}" height="${y1 - y0}" class="wv-x"><title>cycle ${w.start + i}: x</title></rect>`;
          return;
        }
        const y = v ? y0 : y1;
        d += `${d ? "L" : "M"}${x(i)},${y}L${x(i + 1)},${y}`;
      });
      svg += `<path d="${d}" class="wv-bit"/>`;
    } else {
      // Buses: one hexagon per run of equal values.
      let i = 0;
      while (i < sig.values.length) {
        let j = i;
        while (j + 1 < sig.values.length && sig.values[j + 1] === sig.values[i]) j++;
        const a = x(i), b = x(j + 1), s = Math.min(4, (b - a) / 3), mid = (y0 + y1) / 2;
        const v = sig.values[i];
        svg += `<path d="M${a},${mid}L${a + s},${y0}L${b - s},${y0}L${b},${mid}L${b - s},${y1}L${a + s},${y1}Z" class="${v === null ? "wv-x" : "wv-bus"}"><title>cycles ${w.start + i}-${w.start + j}: ${hex(v, sig.width)}</title></path>`;
        const label = hex(v, sig.width);
        if (b - a > label.length * 7 + 6) svg += `<text x="${(a + b) / 2}" y="${mid + 4}" class="wv-val">${label}</text>`;
        i = j + 1;
      }
    }
  });
  return `<div class="wave"><div class="wave-title">${esc(w.title || "Waveform")}</div><div class="wave-scroll"><svg width="${width}" height="${height}" xmlns="http://www.w3.org/2000/svg">${svg}</svg></div></div>`;
}

// Renders {title, images: [{label, width, height, png}]} side by side. png is base64.
function renderImages(b64) {
  let p;
  try { p = JSON.parse(atob(b64)); } catch { return ""; }
  const images = (Array.isArray(p.images) ? p.images : []).filter((i) => /^[A-Za-z0-9+/=]+$/.test(i.png));
  if (!images.length) return "";
  const figures = images.map((i) => {
    const width = Number(i.width) || 1, height = Number(i.height) || 1;
    // Small pictures are enlarged by a whole factor, so their pixels stay sharp squares.
    const shown = width * Math.max(1, Math.min(8, Math.floor(400 / width)));
    return `<figure style="flex-basis:${Math.min(shown, images.length > 1 ? 400 : 640)}px"><img src="data:image/png;base64,${i.png}" width="${width}" height="${height}" alt="${esc(i.label || "")}"><figcaption>${esc(i.label || "")}</figcaption></figure>`;
  }).join("");
  return `<div class="wave"><div class="wave-title">${esc(p.title || "Picture")}</div><div class="pictures">${figures}</div></div>`;
}

// ---------------------------------------------------------------- pictures of memory

// Creates an element. Text from testers is never treated as HTML.
function make(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function makeSwatch(color, text, cls = "") {
  const item = make("span");
  const mark = make("i", cls);
  mark.style.background = color;
  item.append(mark, text);
  return item;
}

function makeButtons(label, names, choose) {
  const group = make("div", "mm-layers");
  group.setAttribute("role", "group");
  group.setAttribute("aria-label", label);
  const buttons = names.map((name, i) => {
    const b = make("button", "", name);
    b.addEventListener("click", () => choose(i));
    group.append(b);
    return b;
  });
  const select = (i) => buttons.forEach((b, k) => { b.classList.toggle("active", i === k); b.setAttribute("aria-pressed", i === k); });
  return { group, select };
}

// Pictures are elements of their own because logs are kept and inserted as HTML:
// they draw themselves whenever that happens. Subclasses have build(), which
// fills the element from this.content, and stop() for their animation.
class LogPicture extends HTMLElement {
  async connectedCallback() {
    if (this.content) return;
    try {
      const bytes = Uint8Array.from(atob(this.dataset.content), (c) => c.charCodeAt(0));
      const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate"));
      this.content = await new Response(stream).json();
      const term = this.closest("#terminal");
      const atBottom = term && term.scrollHeight - term.scrollTop - term.clientHeight < 40;
      this.build();
      if (atBottom) scrollTerminal(true);
    } catch (err) {
      this.textContent = `This picture can't be shown: ${err.message}`;
    }
  }

  disconnectedCallback() { this.stop(); }

  // A canvas with a tooltip on top, which scrolls if there's no space.
  makePlot() {
    this.canvas = make("canvas");
    this.canvas.setAttribute("role", "img");
    this.tip = make("div", "mm-tip");
    this.tip.hidden = true;
    const plot = make("div", "mm-plot");
    plot.append(this.canvas, this.tip);
    const scroll = make("div", "wave-scroll");
    scroll.append(plot);
    return scroll;
  }

  // Sets the canvas to this.width x this.height, sharp on any screen.
  startDrawing() {
    const scale = window.devicePixelRatio || 1;
    this.canvas.width = this.width * scale;
    this.canvas.height = this.height * scale;
    this.canvas.style.width = `${this.width}px`;
    this.canvas.style.height = `${this.height}px`;
    const g = this.canvas.getContext("2d");
    g.scale(scale, scale);
    g.font = "10px ui-monospace, Menlo, Consolas, monospace";
    g.textBaseline = "middle";
    return g;
  }

  showTip(x, y, size, value, rest) {
    this.tip.replaceChildren(make("b", "", value), ` ${rest}`);
    const right = x > this.width / 2; // stay inside
    this.tip.style.left = right ? "auto" : `${x + size + 4}px`;
    this.tip.style.right = right ? `${this.width - x + 4}px` : "auto";
    this.tip.style.top = `${Math.max(0, Math.min(y - 8, this.height - 30))}px`;
    this.tip.hidden = false;
  }
}

// ---------------------------------------------------------------- memory maps

// <memory-map> draws which parts of memory are used, and how it changes. The
// format is described in the README.
const MAP_RAMP = ["#0e3d7e", "#0f4a96", "#1757ac", "#1b64be", "#2370cd", "#257de0", "#338ced", "#519ced", "#6aabf1", "#84b9f3", "#9dc8f7", "#b6d5f8", "#cce3fd"];
const MAP_KINDS = ["#338ced", "#e76624", "#00a888"]; // any two can be told apart, also by colorblind people
const MAP_SEVERAL = "#efefef";
const MAP_EMPTY = "#1b2030";
const MAP_FILLED = "#2b4a78"; // holds a line, but nothing happens there right now
const MAP_HEAT = ["#5c2c14", "#7a3818", "#99451b", "#b8521f", "#e76624", "#f0854c", "#f7a77c", "#fcccb0"]; // the same hue as a miss

class MemoryMap extends LogPicture {
  build() {
    const map = (this.map = this.content);
    this.frame = 0;
    this.layer = 0;
    // All tiles that appear in any frame, by address.
    this.tiles = [...new Set(map.frames.flatMap((f) => Object.keys(f.tiles)))].sort((a, b) => (BigInt(a) < BigInt(b) ? -1 : 1));

    const box = make("div", "wave memmap");
    box.append(make("div", "wave-title", map.title));
    const controls = make("div", "mm-controls");
    if (map.layers.length > 1) {
      this.layers = makeButtons("What the colors show", map.layers.map((l) => l.name), (i) => { this.layer = i; this.update(); });
      controls.append(this.layers.group);
    }
    if (map.frames.length > 1) {
      const steps = make("div", "mm-steps");
      this.play = make("button", "", "Play");
      this.play.addEventListener("click", () => (this.timer ? this.stop() : this.start()));
      this.slider = make("input");
      Object.assign(this.slider, { type: "range", min: 0, max: map.frames.length - 1, step: 1, value: 0 });
      this.slider.setAttribute("aria-label", "Step");
      this.slider.addEventListener("input", () => { this.stop(); this.frame = Number(this.slider.value); this.update(); });
      this.counter = make("span", "mm-counter");
      steps.append(this.play, this.slider, this.counter);
      controls.append(steps);
    }
    this.label = make("div", "mm-label");
    this.note = make("div", "mm-note");
    this.legend = make("div", "mm-legend");
    const plot = this.makePlot();
    this.canvas.tabIndex = 0;
    this.canvas.addEventListener("pointermove", (e) => {
      const r = this.canvas.getBoundingClientRect();
      this.point(this.cellAt(e.clientX - r.left, e.clientY - r.top));
    });
    this.canvas.addEventListener("pointerleave", () => this.point(null));
    this.canvas.addEventListener("blur", () => this.point(null));
    this.canvas.addEventListener("keydown", (e) => {
      const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -map.columns, ArrowDown: map.columns }[e.key];
      if (!step) return;
      e.preventDefault();
      const cells = map.tile / map.cell;
      const at = this.selected ? this.selected.tile * cells + this.selected.cell + step : 0;
      if (at >= 0 && at < this.tiles.length * cells) this.point({ tile: Math.floor(at / cells), cell: at % cells });
    });

    box.append(controls, this.label, this.note, this.legend, plot);
    if (!map.complete) box.append(make("div", "mm-note", `Only ${this.tiles.length} of the ${this.size(map.tile)} parts of memory are shown.`));
    if (map.frames.length > 1) {
      const table = make("details", "mm-table");
      const list = make("ol");
      for (const f of map.frames) list.append(make("li", "", `${f.label}: ${f.note}`));
      table.append(make("summary", "", "All steps as text"), list);
      box.append(table);
    }
    this.replaceChildren(box);
    this.update();
  }

  size(bytes) { return bytes >= 1 << 20 ? `${bytes >> 20} MiB` : bytes >= 1024 ? `${bytes >> 10} KiB` : `${bytes} byte`; }

  start() {
    if (this.frame === this.map.frames.length - 1) this.frame = -1;
    const next = () => {
      this.frame++;
      this.update();
      if (this.frame === this.map.frames.length - 1) this.stop();
    };
    this.timer = setInterval(next, 1400);
    this.play.textContent = "Pause";
    next();
  }

  stop() {
    clearInterval(this.timer);
    this.timer = null;
    if (this.play) this.play.textContent = "Play";
  }

  // The value of a cell: a number up to 35, or null if there's no block.
  value(tile, cell) {
    const digit = this.map.frames[this.frame].tiles[this.tiles[tile]]?.[this.layer]?.[cell];
    return digit === undefined || digit === "." ? null : parseInt(digit, 36);
  }

  color(value) {
    if (value === null) return MAP_EMPTY;
    if (this.map.layers[this.layer].type === "scale") return MAP_RAMP[Math.round((value / 35) * (MAP_RAMP.length - 1))];
    return value === 35 ? MAP_SEVERAL : MAP_KINDS[value % MAP_KINDS.length];
  }

  describe(value) {
    const layer = this.map.layers[this.layer];
    if (value === null) return "no block";
    if (layer.type === "scale") return `${Math.round((value / 35) * layer.top)}${layer.unit || ""}`;
    return value === 35 ? layer.several : layer.labels[value];
  }

  // Where tiles go. A gap marks tiles that aren't next to each other in memory.
  layout() {
    const { cell, tile, columns } = this.map;
    const rows = tile / cell / columns;
    this.pitch = columns > 64 ? 5 : 11;
    this.left = 128;
    let y = 2;
    this.tops = this.tiles.map((address, i) => {
      if (i) y += BigInt(address) - BigInt(this.tiles[i - 1]) === BigInt(tile) ? (rows > 1 ? 4 : 0) : 12;
      const top = y;
      y += rows * this.pitch;
      return top;
    });
    this.width = this.left + columns * this.pitch;
    this.height = y + 2;
  }

  cellAt(x, y) {
    const { cell, tile, columns } = this.map;
    const column = Math.floor((x - this.left) / this.pitch);
    const rows = tile / cell / columns;
    const t = this.tops.findIndex((top) => y >= top && y < top + rows * this.pitch);
    if (t < 0 || column < 0 || column >= columns) return null;
    return { tile: t, cell: Math.floor((y - this.tops[t]) / this.pitch) * columns + column };
  }

  point(at) {
    this.selected = at;
    this.draw();
    this.tip.hidden = !at;
    if (!at) return;
    const { cell, columns } = this.map;
    const address = BigInt(this.tiles[at.tile]) + BigInt(at.cell * cell);
    const x = this.left + (at.cell % columns) * this.pitch, y = this.tops[at.tile] + Math.floor(at.cell / columns) * this.pitch;
    this.showTip(x, y, this.pitch, this.describe(this.value(at.tile, at.cell)), `0x${address.toString(16)}, ${this.size(cell)}${cell < 1024 ? "s" : ""}`);
  }

  update() {
    const { frames, layers } = this.map;
    const frame = frames[this.frame], layer = layers[this.layer];
    this.layers?.select(this.layer);
    if (this.slider) {
      this.slider.value = this.frame;
      this.slider.setAttribute("aria-valuetext", frame.label);
      this.counter.textContent = `${this.frame + 1} of ${frames.length}`;
    }
    this.label.textContent = frame.label;
    this.note.textContent = frame.note;
    this.canvas.setAttribute("aria-label", `${this.map.title} ${frame.label}: ${frame.note}`);

    const items = [makeSwatch(MAP_EMPTY, "no block")];
    if (layer.type === "scale") {
      const ends = [layer.low ?? `0${layer.unit || ""}`, layer.high ?? `${layer.top}${layer.unit || ""}`];
      const ramp = makeSwatch(`linear-gradient(90deg, ${MAP_RAMP.join(",")})`, ends[1], "ramp");
      ramp.prepend(ends[0]);
      items.push(ramp);
    } else {
      layer.labels.forEach((text, i) => items.push(makeSwatch(MAP_KINDS[i], text)));
      if (layer.several) items.push(makeSwatch(MAP_SEVERAL, layer.several));
    }
    this.legend.replaceChildren(...items);
    this.layout();
    this.point(this.selected ?? null);
  }

  draw() {
    const { cell, tile, columns } = this.map;
    const g = this.startDrawing();
    const cells = tile / cell, size = this.pitch - 1;
    this.tiles.forEach((address, t) => {
      const top = this.tops[t];
      g.fillStyle = "#9aa1b5";
      g.fillText(address, 6, top + (columns > 64 ? 8 : size / 2 + 0.5));
      for (let c = 0; c < cells; c++) {
        const x = this.left + (c % columns) * this.pitch, y = top + Math.floor(c / columns) * this.pitch;
        g.fillStyle = this.color(this.value(t, c));
        g.fillRect(x, y, size, size);
        if (this.selected?.tile === t && this.selected.cell === c) {
          g.strokeStyle = "#fff";
          g.lineWidth = 1.5;
          g.strokeRect(x - 0.5, y - 0.5, size + 1, size + 1);
        }
      }
    });
  }
}
customElements.define("memory-map", MemoryMap);

// ---------------------------------------------------------------- cache replays

// <cache-replay> plays the addresses that a program reads through simulated
// caches. A TLB is a cache too: its "lines" are pages. The format is described
// in the README.
const NOT_USED = 0, HIT = 1, FIRST = 2, PUSHED_OUT = 3;
const READ_COLORS = [MAP_EMPTY, MAP_KINDS[0], MAP_KINDS[2], MAP_KINDS[1]];
const READ_NAMES = ["not used", "hit", "first miss", "repeated miss, it had been pushed out"];

// A cache whose sets replace the line that wasn't used for the longest time.
class SimulatedCache {
  constructor(shape) {
    this.shape = shape;
    this.sets = Array.from({ length: shape.sets }, () => Array(shape.places).fill(null)); // {line, used}
    this.pushedOut = Array(shape.sets).fill(0); // misses of lines that had been there before, by set
    this.seen = new Set();
    this.clock = 0;
  }
  read(address) {
    const line = Math.floor(address / this.shape.line);
    const set = line % this.shape.sets, places = this.sets[set];
    this.clock++;
    let place = places.findIndex((p) => p?.line === line);
    let result = HIT;
    if (place < 0) {
      result = this.seen.has(line) ? PUSHED_OUT : FIRST;
      if (result === PUSHED_OUT) this.pushedOut[set]++;
      this.seen.add(line);
      place = places.indexOf(null);
      if (place < 0) place = places.reduce((oldest, p, i) => (p.used < places[oldest].used ? i : oldest), 0);
    }
    places[place] = { line, used: this.clock };
    return { result, set, place };
  }
}

class CacheReplay extends LogPicture {
  build() {
    const { title, caches, cases } = this.content;
    for (const c of cases) {
      c.reads = [c.start];
      for (const step of c.steps) c.reads.push(c.reads[c.reads.length - 1] + step);
      // What happens in each cache, for each read.
      c.results = caches.map((shape) => {
        const cache = new SimulatedCache(shape);
        return c.reads.map((address, i) => (this.uses(shape, c, i) ? cache.read(address).result : NOT_USED));
      });
    }
    this.shown = caches.filter((_, k) => cases.some((c) => c.results[k].some((r) => r !== NOT_USED)));
    this.current = 0;
    this.step = cases[0].reads.length; // start with the result, which says the most

    const box = make("div", "wave memmap");
    box.append(make("div", "wave-title", title));
    const controls = make("div", "mm-controls");
    if (cases.length > 1) {
      this.tabs = makeButtons("What is read", cases.map((c) => c.label), (i) => {
        this.stop();
        this.current = i;
        this.step = cases[i].reads.length;
        this.update();
      });
      controls.append(this.tabs.group);
    }
    const steps = make("div", "mm-steps");
    this.play = make("button", "", "Play");
    this.play.addEventListener("click", () => (this.timer ? this.stop() : this.start()));
    this.slider = make("input");
    Object.assign(this.slider, { type: "range", min: 0, step: 1 });
    this.slider.setAttribute("aria-label", "Read");
    this.slider.addEventListener("input", () => { this.stop(); this.step = Number(this.slider.value); this.update(); });
    this.counter = make("span", "mm-counter");
    steps.append(this.play, this.slider, this.counter);
    controls.append(steps);

    const legend = make("div", "mm-legend");
    legend.append(...[HIT, FIRST, PUSHED_OUT].map((r) => makeSwatch(READ_COLORS[r], READ_NAMES[r])), makeSwatch(MAP_FILLED, "in the cache"), makeSwatch(MAP_EMPTY, "empty"));
    this.label = make("div", "mm-label");
    this.summary = make("div", "mm-note");
    const plot = this.makePlot();
    this.canvas.addEventListener("pointermove", (e) => {
      const r = this.canvas.getBoundingClientRect();
      this.point(e.clientX - r.left, e.clientY - r.top);
    });
    this.canvas.addEventListener("pointerleave", () => (this.tip.hidden = true));
    this.canvas.addEventListener("click", (e) => {
      const r = this.canvas.getBoundingClientRect();
      const area = this.areaAt(e.clientX - r.left, e.clientY - r.top);
      if (area?.read !== undefined) { this.stop(); this.step = area.read + 1; this.update(); }
    });

    box.append(controls, this.label, this.summary, legend, plot);
    if (cases.length > 1) {
      const table = make("details", "mm-table");
      const list = make("ul");
      cases.forEach((c, i) => list.append(make("li", "", `${c.label}: ${this.describe(i, c.reads.length)}`)));
      table.append(make("summary", "", "All results as text"), list);
      box.append(table);
    }
    this.replaceChildren(box);
    this.update();
  }

  // Pages of different sizes have their own TLBs.
  uses(shape, c, i) { return !shape.pages || (shape.pages === "large") === (c.large?.[i] === "1"); }

  describe(index, step) {
    const c = this.content.cases[index];
    return this.shown.flatMap((shape) => {
      const results = c.results[this.content.caches.indexOf(shape)].slice(0, step);
      const count = (r) => results.filter((x) => x === r).length;
      if (results.every((r) => r === NOT_USED)) return [];
      const misses = count(FIRST) + count(PUSHED_OUT);
      return `${shape.name}: ${misses.toLocaleString("en")} miss${misses === 1 ? "" : "es"}, ${count(PUSHED_OUT).toLocaleString("en")} repeated`;
    }).join(". ") || "Nothing was read yet";
  }

  start() {
    const total = this.content.cases[this.current].reads.length;
    if (this.step >= total) this.step = 0;
    const jump = Math.max(1, Math.round(total / 250)); // about 10 seconds
    this.timer = setInterval(() => {
      this.step = Math.min(total, this.step + jump);
      this.update();
      if (this.step === total) this.stop();
    }, 40);
    this.play.textContent = "Pause";
  }

  stop() {
    clearInterval(this.timer);
    this.timer = null;
    if (this.play) this.play.textContent = "Play";
  }

  update() {
    const c = this.content.cases[this.current], total = c.reads.length;
    this.tabs?.select(this.current);
    this.slider.max = total;
    this.slider.value = this.step;
    this.slider.setAttribute("aria-valuetext", `after ${this.step} of ${total} reads`);
    this.counter.textContent = `${this.step.toLocaleString("en")} of ${total.toLocaleString("en")} reads`;
    this.label.textContent = c.label;
    this.summary.textContent = this.describe(this.current, this.step);
    this.canvas.setAttribute("aria-label", `${this.content.title} ${c.label}. ${this.summary.textContent}`);
    this.tip.hidden = true;
    this.draw();
  }

  draw() {
    const c = this.content.cases[this.current];
    const left = 128, pitch = 11, size = 10, small = 5, perRow = 128;
    const stripRows = Math.ceil(Math.max(...this.content.cases.map((x) => x.reads.length)) / perRow); // the same for all, so nothing jumps
    this.areas = []; // for tooltips and clicks: {x, y, size, value, text, read}

    // Measure first: a canvas has to know its size before drawing.
    const blocks = this.shown.map((shape) => {
      const rows = shape.sets > 1 ? shape.places : Math.ceil(shape.places / 64);
      return { shape, rows, height: 20 + (shape.sets > 1 ? 18 : 0) + rows * pitch + 8 + stripRows * small + 16 };
    });
    this.width = left + 64 * pitch;
    this.height = blocks.reduce((sum, b) => sum + b.height, 0);
    const g = this.startDrawing();
    const text = (s, x, y, color = "#9aa1b5") => { g.fillStyle = color; g.fillText(s, x, y); };
    const cell = (x, y, s, color, area) => {
      g.fillStyle = color;
      g.fillRect(x, y, s, s);
      this.areas.push({ x, y, size: s + 1, ...area });
    };

    let y = 0;
    for (const { shape, rows, height } of blocks) {
      const k = this.content.caches.indexOf(shape);
      const cache = new SimulatedCache(shape);
      let last = null;
      for (let i = 0; i < this.step; i++) if (c.results[k][i] !== NOT_USED) last = { ...cache.read(c.reads[i]), read: i };
      const bySet = shape.sets > 1;
      const unit = shape.unit || "line";
      let top = y + 10;
      text(shape.name, 6, top, "#e6e8ef");
      text(bySet ? `${shape.sets} sets with ${shape.places} places each` : `${shape.places} places`, left, top);
      top += 10;
      if (bySet) {
        // One glowing set and 63 dark ones: the blocks compete for the same places.
        const most = Math.max(this.mostPushedOut(k), 1);
        text("repeated misses", 6, top + 5);
        cache.pushedOut.forEach((n, set) => cell(left + set * pitch, top, size, n ? MAP_HEAT[Math.round((n / most) * (MAP_HEAT.length - 1))] : MAP_EMPTY,
          { value: `${n} repeated miss${n === 1 ? "" : "es"}`, text: `in set ${set}` }));
        top += 18;
      }
      text(bySet ? "places, by set" : "places", 6, top + 5);
      cache.sets.forEach((places, set) => places.forEach((p, i) => {
        const place = bySet ? i : i % 64;
        const x = left + (bySet ? set : place) * pitch, py = top + (bySet ? i : Math.floor(i / 64)) * pitch;
        const now = last && last.set === set && last.place === i;
        cell(x, py, size, now ? READ_COLORS[last.result] : p ? MAP_FILLED : MAP_EMPTY, p
          ? { value: `${unit} at 0x${(p.line * shape.line).toString(16)}`, text: bySet ? `in set ${set}` : "" }
          : { value: "empty", text: bySet ? `in set ${set}` : "" });
        if (now) { g.strokeStyle = "#fff"; g.lineWidth = 1.5; g.strokeRect(x - 0.5, py - 0.5, size + 1, size + 1); }
      }));
      top += rows * pitch + 8;
      text("reads, in order", 6, top + 5);
      c.results[k].forEach((r, i) => {
        const past = i < this.step;
        cell(left + (i % perRow) * small, top + Math.floor(i / perRow) * small, small - 1, past ? READ_COLORS[r] : "#141824",
          { value: past ? READ_NAMES[r] : "not read yet", text: `read ${i + 1}, 0x${c.reads[i].toString(16)}`, read: i });
      });
      y += height;
    }
  }

  // The scale for a case stays the same while it plays.
  mostPushedOut(k) {
    const c = this.content.cases[this.current];
    c.most ??= [];
    if (c.most[k] === undefined) {
      const cache = new SimulatedCache(this.content.caches[k]);
      c.reads.forEach((address, i) => c.results[k][i] !== NOT_USED && cache.read(address));
      c.most[k] = Math.max(...cache.pushedOut);
    }
    return c.most[k];
  }

  areaAt(x, y) { return this.areas.find((a) => x >= a.x && x < a.x + a.size && y >= a.y && y < a.y + a.size); }

  point(x, y) {
    const a = this.areaAt(x, y);
    if (a) this.showTip(a.x, a.y, a.size, a.value, a.text);
    else this.tip.hidden = true;
    this.canvas.style.cursor = a?.read !== undefined ? "pointer" : "";
  }
}
customElements.define("cache-replay", CacheReplay);

// ---------------------------------------------------------------- router

const routes = [
  [/^\/$/, catalogPage],
  [/^\/courses\/([^/]+)\/?$/, coursePage],
  [/^\/repos\/([^/]+)\/?$/, repoIndexPage],
  [/^\/repos\/([^/]+)\/setup\/?$/, setupPage],
  [/^\/repos\/([^/]+)\/stages\/([^/]+)\/?$/, stagePage],
  [/^\/repos\/([^/]+)\/stages\/([^/]+)\/feedback\/?$/, feedbackPage],
];

let routeToken = 0;

function navigate(path, replace = false) {
  if (replace) history.replaceState(null, "", path);
  else history.pushState(null, "", path);
  route();
}
window.addEventListener("popstate", route);

async function route() {
  const token = ++routeToken;
  const path = location.pathname;
  for (const [re, page] of routes) {
    const m = path.match(re);
    if (m) {
      try {
        await page(token, ...m.slice(1).map(decodeURIComponent));
      } catch (err) {
        if (token === routeToken) $app.innerHTML = `<div class="container"><div class="alert alert-red">${esc(err.message)}</div></div>`;
      }
      window.scrollTo(0, 0);
      return;
    }
  }
  leaveRepo();
  $app.innerHTML = `<div class="container empty"><h2>Page not found</h2><a href="/">Back to the catalog</a></div>`;
}

// ---------------------------------------------------------------- catalog

async function catalogPage(token) {
  leaveRepo();
  document.title = "OpenCrafters";
  $app.innerHTML = `<div class="loading">Loading courses…</div>`;
  const [{ courses, errors }, repos] = await Promise.all([api("/api/courses"), api("/api/repos")]);
  if (token !== routeToken) return;

  const repoCards = repos.map((r) => {
    const done = Object.keys(r.completed_stages).length;
    const pct = r.course.stage_count ? Math.round((done / r.course.stage_count) * 100) : 0;
    return `
      <a class="card repo-card" href="/repos/${esc(r.id)}">
        <div class="row">${langBadge(r.language)}<span class="title">${esc(r.course.name)}</span><span class="spacer"></span><span class="chip">${esc(r.language.name)}</span></div>
        <div class="progress"><div style="width:${pct}%"></div></div>
        <div class="row faint" style="font-size:13px"><span>${done} / ${r.course.stage_count} stages</span><span class="spacer"></span><span>${r.last_push_at ? "pushed " + timeAgo(r.last_push_at) : "not pushed yet"}</span></div>
      </a>`;
  });

  const courseCards = courses.map((c) => `
    <a class="card course-card" href="/courses/${esc(c.slug)}">
      <div class="row">
        <div class="course-icon" style="background:${courseColor(c.slug)}">${esc(c.short_name.slice(0, 1).toUpperCase())}</div>
        <div><div class="eyebrow">Build your own</div><h3>${esc(c.short_name)}</h3></div>
      </div>
      <div class="desc">${c.short_description_html}</div>
      <div class="row">
        ${difficultyChip(c.difficulty)}
        <span class="chip">${c.stages.length} stages</span>
        ${c.release_status && c.release_status !== "live" ? `<span class="chip chip-accent">${esc(c.release_status)}</span>` : ""}
        <span class="spacer"></span>
        <span class="lang-chips">${c.languages.slice(0, 5).map(langBadge).join("")}${c.languages.length > 5 ? `<span class="faint" style="font-size:12px">+${c.languages.length - 5}</span>` : ""}</span>
      </div>
    </a>`);

  $app.innerHTML = `
    <div class="container">
      <div class="hero">
        <div class="eyebrow">Challenges</div>
        <h1>Become a better engineer by<br>building things from scratch.</h1>
        <p>Pick a challenge, clone your repository and push your code. Every <code>git push</code> runs the tests and streams the results right back.</p>
      </div>
      ${errors.length ? `<div class="alert alert-amber">Some courses could not be loaded:<pre>${esc(errors.join("\n"))}</pre></div>` : ""}
      ${repoCards.length ? `<h2 class="section-title">Continue building</h2><div class="grid">${repoCards.join("")}</div>` : ""}
      <h2 class="section-title">All challenges</h2>
      ${courseCards.length ? `<div class="grid">${courseCards.join("")}</div>` : `
        <div class="card empty">
          <h3>No courses loaded yet</h3>
          <p>Add one from GitHub below, or start the server with a course directory.</p>
        </div>`}
      <h2 class="section-title">Add a challenge</h2>
      <form class="card card-pad install-form" id="install-form">
        <div class="muted" style="font-size:14px">Any course in the CodeCrafters course-sdk format works, including the official ones. Paste a git URL or a GitHub <code>owner/repo</code>.</div>
        <div class="row" style="margin-top:12px;flex-wrap:nowrap">
          <input id="install-source" type="text" spellcheck="false" placeholder="https://github.com/codecrafters-io/build-your-own-redis" required>
          <button class="btn btn-primary" type="submit">Add challenge</button>
        </div>
        <div class="row faint" style="font-size:13px;margin-top:10px">Try:
          ${["build-your-own-redis", "build-your-own-grep", "build-your-own-shell", "build-your-own-http-server"].map((r) => `<a href="#" data-example="codecrafters-io/${r}">${r.replace("build-your-own-", "")}</a>`).join("")}
        </div>
        <pre class="install-log" id="install-log" hidden></pre>
      </form>
    </div>`;

  const form = $app.querySelector("#install-form");
  const input = form.querySelector("#install-source");
  form.querySelectorAll("[data-example]").forEach((a) =>
    a.addEventListener("click", (e) => { e.preventDefault(); input.value = a.dataset.example; input.focus(); }));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const button = form.querySelector("button");
    const log = form.querySelector("#install-log");
    button.disabled = true;
    button.innerHTML = `<span class="spinner"></span> Installing…`;
    log.hidden = false;
    log.className = "install-log";
    log.textContent = "Cloning the course and fetching its tester. This can take a minute…";
    try {
      const res = await fetch("/api/courses", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ source: input.value }) });
      const body = await res.json();
      log.textContent = body.log || "";
      if (!res.ok) throw new Error(body.error);
      toast(`<b>Installed ${esc(body.course.name)}</b>`, "ok");
      navigate(`/courses/${body.course.slug}`);
    } catch (err) {
      log.className = "install-log error";
      log.textContent = `${log.textContent}\n${err.message}`.trim();
      button.disabled = false;
      button.textContent = "Add challenge";
    }
  });
}

// ---------------------------------------------------------------- course overview

async function coursePage(token, slug) {
  leaveRepo();
  $app.innerHTML = `<div class="loading">Loading…</div>`;
  const [c, repos] = await Promise.all([api(`/api/courses/${slug}`), api(`/api/repos?course=${encodeURIComponent(slug)}`)]);
  if (token !== routeToken) return;
  document.title = `${c.name} · OpenCrafters`;

  const groups = stageGroups(c);

  const stageGroupsHtml = groups.map((g) => `
    <div class="stage-group">
      <h3>${esc(g.name)}</h3>
      ${g.slug ? `<div class="group-desc">${g.description_html}</div>` : `<div class="group-desc"></div>`}
      <div class="card">
        ${g.stages.map((s) => `
          <div class="stage-row">
            <div class="stage-num">${s.number}</div>
            <div style="flex:1">
              <div class="row"><span class="name">${esc(s.name)}</span><span class="spacer"></span>${difficultyChip(s.difficulty)}</div>
              <div class="marketing">${s.marketing_html}</div>
            </div>
          </div>`).join("")}
      </div>
    </div>`).join("");

  let selected = c.languages[0]?.slug;
  $app.innerHTML = `
    <div class="container">
      <a href="/" class="faint" style="font-size:14px">← All challenges</a>
      <div class="course-layout" style="margin-top:14px">
        <div>
          <div class="course-head">
            <div class="row">${difficultyChip(c.difficulty)}${c.release_status ? `<span class="chip">${esc(c.release_status)}</span>` : ""}</div>
            <h1>${esc(c.name)}</h1>
            <div class="desc prose">${c.description_html}</div>
            <div class="stats">
              <div class="stat"><b>${c.stages.length}</b><span>stages</span></div>
              <div class="stat"><b>${c.extensions.length}</b><span>extensions</span></div>
              <div class="stat"><b>${c.languages.length}</b><span>languages</span></div>
              ${c.completion_percentage ? `<div class="stat"><b>${c.completion_percentage}%</b><span>completion rate</span></div>` : ""}
            </div>
          </div>
          ${stageGroupsHtml}
        </div>
        <aside class="card card-pad start-card">
          <h3>Start building</h3>
          <div class="muted" style="font-size:14px">Choose a language. We'll create a git repository with starter code for you.</div>
          ${c.runner === "docker" ? `<div class="alert ${c.docker_error ? "alert-amber" : "alert-info"}" style="margin-top:14px">🐳 Tests for this course run in a <b>Linux container</b>, so you need Docker${c.install_for_native ? `, or on this machine: ${c.install_for_native.map((h) => `${h.missing.map((m) => `<code>${esc(m)}</code>`).join(", ")} for ${esc(h.language.name)}`).join("; ")}` : ` (on macOS: Docker Desktop or <code>colima start</code>)`}.${c.docker_error ? `<pre>${esc(c.docker_error)}</pre>` : ""}</div>` : ""}
          ${c.tester_ready ? "" : `<div class="alert alert-amber" style="margin-top:14px">No tester is installed for this course yet, so pushes can't be tested.<pre id="tester-error">${esc(c.tester_error)}</pre><button class="btn btn-sm" id="fetch-tester" style="margin-top:10px">Fetch tester from GitHub</button></div>`}
          ${c.languages.length ? `
            <div class="lang-grid">
              ${c.languages.map((l) => `<button class="lang-option ${l.slug === selected ? "selected" : ""}" data-lang="${esc(l.slug)}">${langBadge(l)}${esc(l.name)}</button>`).join("")}
            </div>
            <button class="btn btn-primary" id="start" style="width:100%">Start ${esc(c.short_name)} challenge →</button>`
          : `<div class="alert alert-amber" style="margin-top:14px">This course has no starter code yet. Run <code>opencrafters course compile</code> in the course directory.</div>`}
          ${repos.length ? `
            <div class="resume-list">
              <div class="eyebrow">Your repositories</div>
              ${repos.map((r) => `<a class="resume-item" href="/repos/${esc(r.id)}">${langBadge(r.language)}<span>${esc(r.language.name)}</span><span class="spacer"></span><span class="faint" style="font-size:13px">${Object.keys(r.completed_stages).length}/${r.course.stage_count}</span></a>`).join("")}
            </div>` : ""}
        </aside>
      </div>
    </div>`;

  $app.querySelectorAll(".lang-option").forEach((b) =>
    b.addEventListener("click", () => {
      selected = b.dataset.lang;
      $app.querySelectorAll(".lang-option").forEach((x) => x.classList.toggle("selected", x === b));
    }));
  $app.querySelector("#fetch-tester")?.addEventListener("click", async (e) => {
    e.target.disabled = true;
    e.target.innerHTML = `<span class="spinner"></span> Fetching…`;
    const res = await fetch(`/api/courses/${c.slug}/tester`, { method: "POST" });
    const body = await res.json();
    if (res.ok) { toast("<b>Tester installed</b>", "ok"); route(); return; }
    document.getElementById("tester-error").textContent = `${body.log || ""}\n${body.error}`.trim();
    e.target.disabled = false;
    e.target.textContent = "Try again";
  });
  $app.querySelector("#start")?.addEventListener("click", async (e) => {
    e.target.disabled = true;
    e.target.textContent = "Creating repository…";
    try {
      const repo = await api("/api/repos", { method: "POST", body: JSON.stringify({ course: c.slug, language: selected }) });
      navigate(`/repos/${repo.id}/setup`);
    } catch (err) {
      toast(esc(err.message), "err");
      e.target.disabled = false;
      e.target.textContent = `Start ${c.short_name} challenge →`;
    }
  });
}

// ---------------------------------------------------------------- repo pages

// Shared state while viewing one repository.
const ctx = {
  repo: null,
  course: null,
  events: null,
  page: null, // { kind: "setup" } | { kind: "stage", slug, feedback? }
  log: null,  // { subId, bytes, renderer, pending, loading }
};

function leaveRepo() {
  if (ctx.events) ctx.events.close();
  Object.assign(ctx, { repo: null, course: null, events: null, page: null, log: null });
}

async function enterRepo(token, id) {
  if (ctx.repo?.id === id) return true;
  leaveRepo();
  $app.innerHTML = `<div class="loading">Loading…</div>`;
  const repo = await api(`/api/repos/${id}`);
  const course = await api(`/api/courses/${repo.course.slug}`);
  if (token !== routeToken) return false;
  Object.assign(ctx, { repo, course });
  ctx.events = new EventSource(`/api/repos/${id}/events`);
  ctx.events.onmessage = (e) => onEvent(JSON.parse(e.data));
  ctx.events.onopen = () => refreshRepo(); // resync after reconnects
  $app.innerHTML = `<div class="repo-layout"><aside class="sidebar" id="sidebar"></aside><section class="repo-main" id="main"></section></div>`;
  return true;
}

async function refreshRepo() {
  if (!ctx.repo) return;
  try {
    ctx.repo = await api(`/api/repos/${ctx.repo.id}`);
    renderSidebar();
  } catch {}
}

const stageStatus = (s) => {
  const r = ctx.repo;
  if (r.completed_stages[s.slug]) return "done";
  if (r.current_stage === s.slug) return "current";
  const cur = ctx.course.stages.find((x) => x.slug === r.current_stage);
  return cur && s.number < cur.number ? "done" : "locked";
};

function renderSidebar() {
  const el = document.getElementById("sidebar");
  if (!el || !ctx.repo) return;
  const { repo, course } = ctx;
  const done = Object.keys(repo.completed_stages).length;
  const pct = Math.round((done / course.stages.length) * 100);
  const groups = stageGroups(course);
  const active = ctx.page?.kind === "stage" ? ctx.page.slug : ctx.page?.kind;

  el.innerHTML = `
    <a class="course-link" href="/courses/${esc(course.slug)}">${esc(course.name)}</a>
    <div class="meta row">${langBadge(repo.language)}<span class="muted" style="font-size:13px">${esc(repo.language.name)}</span></div>
    <div class="progress-wrap">
      <div class="progress-label"><span>Progress</span><span>${done} / ${course.stages.length}</span></div>
      <div class="progress"><div style="width:${pct}%"></div></div>
    </div>
    <div class="side-group">
      <a class="side-item ${active === "setup" ? "active" : ""}" href="/repos/${esc(repo.id)}/setup">
        <span class="side-icon ${repo.setup_complete ? "done" : "current"}">${repo.setup_complete ? "✓" : "•"}</span>Repository setup
      </a>
    </div>
    ${groups.map((g) => `
      <div class="side-group">
        <div class="eyebrow">${esc(g.name)}</div>
        ${g.stages.map((s) => {
          const st = stageStatus(s);
          return `<a class="side-item ${st === "locked" ? "locked" : ""} ${active === s.slug ? "active" : ""}" href="/repos/${esc(repo.id)}/stages/${esc(s.slug)}">
            <span class="side-icon ${st}">${st === "done" ? "✓" : s.number}</span>${esc(s.name)}</a>`;
        }).join("")}
      </div>`).join("")}
    <div class="sidebar-footer">
      <button class="btn btn-ghost btn-sm" data-copy="${esc(repo.clone_url)}" style="justify-content:flex-start">Copy clone URL</button>
      <button class="btn btn-ghost btn-sm btn-danger" id="delete-repo" style="justify-content:flex-start">Delete repository</button>
    </div>`;

  el.querySelector("#delete-repo").addEventListener("click", async () => {
    if (!confirm(`Delete this repository and all its progress? Your local clone is not affected.`)) return;
    await api(`/api/repos/${repo.id}`, { method: "DELETE" });
    leaveRepo();
    navigate(`/courses/${course.slug}`);
  });
}

async function repoIndexPage(token, id) {
  if (!(await enterRepo(token, id))) return;
  navigate(ctx.repo.setup_complete ? `/repos/${id}/stages/${ctx.repo.current_stage}` : `/repos/${id}/setup`, true);
}

// ---------------------------------------------------------------- setup

async function setupPage(token, id) {
  if (!(await enterRepo(token, id))) return;
  ctx.page = { kind: "setup" };
  ctx.log = null;
  document.title = `Setup · ${ctx.course.name}`;
  renderSidebar();
  renderSetup();
}

function renderSetup() {
  const { repo, course } = ctx;
  const first = course.stages[0];
  document.getElementById("main").innerHTML = `
    <div class="stage-head">
      <div class="eyebrow">Getting started</div>
      <h1>Set up your repository</h1>
      <p class="muted">We've created a git repository with ${esc(repo.language.name)} starter code. You'll push to it to run tests.</p>
    </div>
    <div class="steps">
      <div class="step">
        <div class="step-num ${repo.setup_complete ? "done" : ""}">${repo.setup_complete ? "✓" : 1}</div>
        <div class="card card-pad">
          <h3>Clone the repository</h3>
          <div class="muted" style="font-size:14px">Run these commands in your terminal.</div>
          ${cmdBlock([`git clone ${repo.clone_url} ${repo.clone_dir}`, `cd ${repo.clone_dir}`])}
        </div>
      </div>
      <div class="step">
        <div class="step-num ${repo.setup_complete ? "done" : ""}">${repo.setup_complete ? "✓" : 2}</div>
        <div class="card card-pad">
          <h3>Push an empty commit</h3>
          <div class="muted" style="font-size:14px">When you push, OpenCrafters runs the tests and streams the results back to your terminal.</div>
          ${cmdBlock([`git commit --allow-empty -m 'test'`, `git push origin master`])}
        </div>
      </div>
      <div class="step">
        <div class="step-num ${repo.setup_complete ? "done" : ""}">${repo.setup_complete ? "✓" : 3}</div>
        <div class="card card-pad">
          ${repo.setup_complete
            ? `<div class="listening ok"><span class="dot"></span>Git push received!</div>
               <p class="muted" style="font-size:14px;margin:8px 0 14px">Your repository is ready. Time to start the first stage.</p>
               <a class="btn btn-primary" href="/repos/${esc(repo.id)}/stages/${esc(first.slug)}">Continue to Stage #1: ${esc(first.name)} →</a>`
            : `<div class="listening"><span class="dot pulse"></span>Listening for a git push…</div>
               <p class="muted" style="font-size:14px;margin:8px 0 0">This page updates automatically once your push arrives.</p>`}
        </div>
      </div>
    </div>`;
}

// ---------------------------------------------------------------- stage

async function stagePage(token, id, slug) {
  if (!(await enterRepo(token, id))) return;
  const stage = ctx.course.stages.find((s) => s.slug === slug);
  if (!stage) throw new Error(`Stage ${slug} not found`);
  ctx.page = { kind: "stage", slug };
  ctx.log = null;
  document.title = `Stage #${stage.number}: ${stage.name} · ${ctx.course.name}`;
  renderSidebar();

  const main = document.getElementById("main");
  main.innerHTML = `
    <div id="stage-head"></div>
    <div class="card card-pad"><div class="prose" id="instructions"><div class="faint">Loading instructions…</div></div></div>
    <div id="runner"></div>`;
  renderStageHead();
  renderRunner();

  const desc = await api(`/api/courses/${ctx.course.slug}/stages/${slug}?language=${encodeURIComponent(ctx.repo.language.slug)}`);
  if (token !== routeToken) return;
  document.getElementById("instructions").innerHTML = desc.description_html;
}

// ---------------------------------------------------------------- AI feedback

async function feedbackPage(token, id, slug) {
  if (!(await enterRepo(token, id))) return;
  const stage = ctx.course.stages.find((s) => s.slug === slug);
  if (!stage) throw new Error(`Stage ${slug} not found`);
  ctx.page = { kind: "stage", slug, feedback: { shown: null } };
  ctx.log = null;
  document.title = `AI feedback · Stage #${stage.number} · ${ctx.course.name}`;
  renderSidebar();
  document.getElementById("main").innerHTML = `<div id="stage-head"></div><div id="feedback"><div class="loading">Loading…</div></div>`;
  renderStageHead();
  await loadFeedback();
}

async function loadFeedback() {
  const page = ctx.page;
  const stage = viewedStage();
  if (!page?.feedback || !stage) return;
  const reviews = ctx.repo.completed_stages[stage.slug] ? await api(`/api/repos/${ctx.repo.id}/stages/${stage.slug}/reviews`) : null;
  if (ctx.page !== page) return;
  page.feedback.reviews = reviews;
  renderFeedback();
}

const SEVERITY = {
  important: ["Important", "chip-red"],
  suggestion: ["Suggestion", "chip-accent"],
  nit: ["Nit", ""],
};

function askForReview(stage) {
  return `
    ${cmdBlock([`/opencrafters-review ${stage.number}`], "›")}
    <details class="review-help">
      <summary>The command isn't there, or you use another AI tool?</summary>
      <p>Your clone needs the command's file, and repositories made by an older version of OpenCrafters don't have it. Add it from inside your clone:</p>
      ${cmdBlock(["opencrafters review install"])}
      <p>With any other AI coding tool, paste this instead:</p>
      ${cmdBlock([`Run "opencrafters review context ${stage.number}" and follow the instructions it prints.`], "›")}
    </details>`;
}

function renderFeedback() {
  const el = document.getElementById("feedback");
  const stage = viewedStage();
  if (!el || !stage || !ctx.page.feedback) return;
  const { reviews, shown } = ctx.page.feedback;

  if (!reviews) {
    el.innerHTML = `<div class="card card-pad"><h3 style="margin-top:0">Solve this stage first</h3><p class="muted" style="margin:0">Once its tests pass, you can ask an AI to review your code here.</p></div>`;
    return;
  }
  if (!reviews.length) {
    el.innerHTML = `
      <div class="card card-pad">
        <h3 style="margin-top:0">Get your solution reviewed</h3>
        <p class="muted" style="margin:0">Your tests pass. An AI can now read what you changed to solve this stage and comment on it, like a colleague reviewing a pull request. Open Claude Code inside your clone and type:</p>
        ${askForReview(stage)}
        <div class="listening" style="margin-top:18px"><span class="dot pulse"></span>Waiting for a review…</div>
      </div>`;
    return;
  }

  const rev = reviews.find((r) => r.id === shown) || reviews[0];
  const label = (r) => `${r.comments.length} comment${r.comments.length === 1 ? "" : "s"} · ${timeAgo(r.created_at)}`;
  const files = [...new Set(rev.comments.map((c) => c.path))];
  el.innerHTML = `
    <div class="card review-summary">
      <div class="runner-head">
        <h3>Review</h3>
        <span class="faint" style="font-size:13px">of commit <code>${esc(rev.commit.slice(0, 7))}</code></span>
        <span class="spacer"></span>
        ${reviews.length > 1
          ? `<select id="review-select" aria-label="Choose a review">${reviews.map((r) => `<option value="${esc(r.id)}" ${r === rev ? "selected" : ""}>${esc(label(r))}</option>`).join("")}</select>`
          : `<span class="faint" style="font-size:13px">${esc(label(rev))}</span>`}
      </div>
      <div class="card-pad"><div class="prose">${rev.summary_html}</div>
        ${rev.comments.length ? "" : `<div class="listening ok"><span class="dot"></span>Nothing to change.</div>`}
      </div>
    </div>
    ${files.map((path) => `
      <section class="review-file">
        <h3><code>${esc(path)}</code></h3>
        ${rev.comments.filter((c) => c.path === path).sort((a, b) => a.start_line - b.start_line).map(reviewComment).join("")}
      </section>`).join("")}
    <div class="card card-pad review-again">
      <h3 style="margin-top:0">Review again</h3>
      <p class="muted" style="margin:0">Comments on lines you have edited since are marked “Changed since”. A new review leaves out what you've already fixed.</p>
      ${askForReview(stage)}
    </div>`;
  el.querySelector("#review-select")?.addEventListener("change", (e) => {
    ctx.page.feedback.shown = e.target.value;
    renderFeedback();
  });
}

function reviewComment(c) {
  const [label, cls] = SEVERITY[c.severity] || [c.severity, ""];
  const lines = c.start_line === c.end_line ? `Line ${c.start_line}` : `Lines ${c.start_line}–${c.end_line}`;
  return `
    <article class="card review-comment">
      <div class="review-code"><table>${c.snippet.map((l) => `
        <tr class="${l.kind === "added" ? "added" : ""} ${l.number >= c.start_line && l.number <= c.end_line ? "target" : ""}"><td class="num">${l.number}</td><td class="mark">${l.kind === "added" ? "+" : ""}</td><td class="text">${esc(l.text)}</td></tr>`).join("")}</table></div>
      <div class="card-pad">
        <div class="row"><span class="chip ${cls}">${esc(label)}</span><span class="faint" style="font-size:13px">${lines}</span>${c.changed ? `<span class="chip chip-green">Changed since</span>` : ""}</div>
        <h4>${c.title_html}</h4>
        <div class="prose">${c.body_html}</div>
      </div>
    </article>`;
}

function viewedStage() {
  return ctx.page?.kind === "stage" ? ctx.course.stages.find((s) => s.slug === ctx.page.slug) : null;
}

function renderStageHead() {
  const el = document.getElementById("stage-head");
  const stage = viewedStage();
  if (!el || !stage) return;
  const st = stageStatus(stage);
  const ext = stage.extension && ctx.course.extensions.find((e) => e.slug === stage.extension);
  const next = ctx.course.stages.find((s) => s.number === stage.number + 1);
  const statusChip = { done: `<span class="chip chip-green">✓ Completed</span>`, current: `<span class="chip chip-accent">In progress</span>`, locked: `<span class="chip">Locked</span>` }[st];

  const feedback = !!ctx.page.feedback;
  const url = `/repos/${esc(ctx.repo.id)}/stages/${esc(stage.slug)}`;
  const comments = ctx.repo.reviews?.[stage.slug];
  const tabs = feedback || ctx.repo.completed_stages[stage.slug] ? `
    <nav class="tabs">
      <a class="tab ${feedback ? "" : "active"}" href="${url}">Instructions</a>
      <a class="tab ${feedback ? "active" : ""}" href="${url}/feedback">AI feedback${comments === undefined ? "" : ` <span class="chip">${comments}</span>`}</a>
    </nav>` : "";

  let banner = "";
  if (feedback) {
    // The feedback page is about the code: no progress banner.
  } else if (st === "done") {
    banner = `
      <div class="banner">
        <div class="icon">✓</div>
        <div style="flex:1"><b>You've completed this stage!</b><span class="muted" style="font-size:14px">${next ? "On to the next one." : `That was the last stage of ${esc(ctx.course.name)}. Congratulations!`}</span></div>
        ${next ? `<a class="btn btn-primary" href="/repos/${esc(ctx.repo.id)}/stages/${esc(next.slug)}">Next: ${esc(next.name)} →</a>` : ""}
      </div>`;
  } else if (st === "locked") {
    const cur = ctx.course.stages.find((s) => s.slug === ctx.repo.current_stage);
    banner = `
      <div class="banner locked">
        <div class="icon">🔒</div>
        <div style="flex:1"><b>This stage is locked</b><span class="muted" style="font-size:14px">You're previewing the instructions. Complete the earlier stages to unlock it.</span></div>
        ${cur ? `<a class="btn" href="/repos/${esc(ctx.repo.id)}/stages/${esc(cur.slug)}">Go to Stage #${cur.number}</a>` : ""}
      </div>`;
  } else if (!ctx.repo.setup_complete) {
    banner = `
      <div class="banner locked">
        <div class="icon">!</div>
        <div style="flex:1"><b>Your repository isn't set up yet</b><span class="muted" style="font-size:14px">Clone it and push a commit to get started.</span></div>
        <a class="btn" href="/repos/${esc(ctx.repo.id)}/setup">Repository setup</a>
      </div>`;
  }

  el.innerHTML = `
    <div class="stage-head">
      <div class="row"><span class="chip">Stage #${stage.number}</span>${difficultyChip(stage.difficulty)}${ext ? `<span class="chip chip-accent">${esc(ext.name)}</span>` : ""}<span class="spacer"></span>${statusChip}</div>
      <h1>${esc(stage.name)}</h1>
    </div>
    ${tabs}
    ${banner}`;
}

function stageSubmissions() {
  const stage = viewedStage();
  return stage ? ctx.repo.submissions.filter((s) => s.stage === stage.slug) : [];
}

const STATUS = {
  listening: `<span class="status status-listening"><span class="dot pulse"></span>Listening for a git push…</span>`,
  running: `<span class="status status-running"><span class="spinner"></span>Running tests…</span>`,
  passed: `<span class="status status-passed"><span class="dot"></span>Tests passed</span>`,
  failed: `<span class="status status-failed"><span class="dot"></span>Tests failed</span>`,
  error: `<span class="status status-error"><span class="dot"></span>Error</span>`,
};

function subLabel(s) {
  const what = s.kind === "push" ? `push ${s.commit ? s.commit.slice(0, 7) : ""}${s.commit_message ? ` “${s.commit_message.slice(0, 40)}”` : ""}` : "opencrafters test";
  return `${what} · ${timeAgo(s.created_at)} · ${s.status}`;
}

// renderRunner draws the test runner card. It keeps showing the submission
// whose log is loaded, unless a newer one has started for this stage.
function renderRunner(selectId) {
  const el = document.getElementById("runner");
  const stage = viewedStage();
  if (!el || !stage) return;
  const st = stageStatus(stage);
  if (st === "locked") { el.innerHTML = ""; return; }

  const subs = stageSubmissions();
  const shownId = selectId || ctx.log?.subId || subs[0]?.id;
  const shown = subs.find((s) => s.id === shownId);
  const status = shown ? shown.status : "listening";

  el.innerHTML = `
    <div class="card runner">
      <div class="runner-head">
        <h3>Test runner</h3>
        ${STATUS[status] || ""}
        <span class="spacer"></span>
        ${subs.length > 1 ? `<select id="sub-select">${subs.map((s) => `<option value="${esc(s.id)}" ${s.id === shownId ? "selected" : ""}>${esc(subLabel(s))}</option>`).join("")}</select>`
          : shown ? `<span class="faint" style="font-size:13px">${esc(subLabel(shown))}</span>` : ""}
      </div>
      <div class="terminal" id="terminal">${shown ? "" : `<div class="placeholder">${st === "done" ? "No test runs recorded for this stage." : "Logs from your next <code>git push</code> or <code>opencrafters test</code> will appear here, live."}</div>`}</div>
      ${st === "current" ? `
        <div class="runner-foot">
          Commit your changes and push them to run the tests:
          ${cmdBlock([`git commit -am "pass stage #${stage.number}"`, "git push origin master"])}
          <div style="margin-top:10px">Or test your working tree without committing: <code>opencrafters test</code></div>
        </div>` : ""}
    </div>`;

  el.querySelector("#sub-select")?.addEventListener("change", (e) => renderRunner(e.target.value));

  if (shown) {
    if (ctx.log?.subId === shown.id) {
      // Re-attach the already-rendered log.
      document.getElementById("terminal").innerHTML = ctx.log.html;
      scrollTerminal(true);
    } else {
      loadLog(shown.id);
    }
  } else {
    ctx.log = null;
  }
}

async function loadLog(subId) {
  const log = { subId, bytes: 0, html: "", renderer: new AnsiRenderer(), pending: [], loading: true };
  ctx.log = log;
  const res = await fetch(`/api/submissions/${subId}/logs`);
  const buf = await res.arrayBuffer();
  if (ctx.log !== log) return;
  log.bytes = buf.byteLength;
  appendLog(log, new TextDecoder().decode(buf));
  log.loading = false;
  for (const ev of log.pending) applyLogEvent(log, ev);
  log.pending = [];
  scrollTerminal(true);
}

function applyLogEvent(log, ev) {
  if (log.loading) { log.pending.push(ev); return; }
  const end = ev.offset + ev.length;
  if (end <= log.bytes) return; // already have it
  if (ev.offset > log.bytes) { loadLog(log.subId); return; } // missed something: reload
  let data = ev.data;
  if (ev.offset < log.bytes) {
    data = new TextDecoder().decode(new TextEncoder().encode(ev.data).slice(log.bytes - ev.offset));
  }
  log.bytes = end;
  appendLog(log, data);
}

function appendLog(log, text) {
  const html = log.renderer.render(text);
  log.html += html;
  const term = document.getElementById("terminal");
  if (!term || ctx.log !== log) return;
  const atBottom = term.scrollHeight - term.scrollTop - term.clientHeight < 40;
  if (term.querySelector(".placeholder")) term.innerHTML = "";
  term.insertAdjacentHTML("beforeend", html);
  if (atBottom) scrollTerminal(true);
}

function scrollTerminal(force) {
  const term = document.getElementById("terminal");
  if (term && force) term.scrollTop = term.scrollHeight;
}

// ---------------------------------------------------------------- live events

function upsertSubmission(sub) {
  const list = ctx.repo.submissions;
  const i = list.findIndex((s) => s.id === sub.id);
  if (i >= 0) list[i] = sub;
  else list.unshift(sub);
}

function onEvent(ev) {
  if (!ctx.repo || ev.repo_id !== ctx.repo.id) return;

  if (ev.type === "log") {
    if (ctx.log?.subId === ev.submission_id) applyLogEvent(ctx.log, ev);
    return;
  }

  if (ev.type === "submission") {
    const sub = ev.submission;
    const isNew = !ctx.repo.submissions.some((s) => s.id === sub.id);
    upsertSubmission(sub);
    const stage = viewedStage();
    if (stage && sub.stage === stage.slug) {
      if (isNew) {
        // Follow the new run live.
        ctx.log = { subId: sub.id, bytes: 0, html: "", renderer: new AnsiRenderer(), pending: [], loading: false };
        renderRunner(sub.id);
      } else if (ctx.log?.subId === sub.id) {
        renderRunner(sub.id);
      }
    }
    if (sub.status !== "running") {
      const s = ctx.course.stages.find((x) => x.slug === sub.stage);
      const name = s ? `Stage #${s.number}: ${esc(s.name)}` : esc(sub.stage);
      if (sub.status === "passed") toast(`<b>Tests passed</b><br><span class="muted">${name}</span>`, "ok");
      else if (sub.status === "failed") toast(`<b>Tests failed</b><br><span class="muted">${name}</span>`, "err");
    }
    return;
  }

  if (ev.type === "review") {
    const s = ctx.course.stages.find((x) => x.slug === ev.stage);
    if (s && !(ctx.page?.feedback && ctx.page.slug === s.slug)) {
      toast(`<b>AI feedback is ready</b><br><a href="/repos/${esc(ctx.repo.id)}/stages/${esc(s.slug)}/feedback">Stage #${s.number}: ${esc(s.name)}</a>`, "ok");
    } else if (s) {
      ctx.page.feedback.shown = null; // jump to the new review
      loadFeedback().catch(() => {});
    }
    return;
  }

  if (ev.type === "repo") {
    const wasSetup = ctx.repo.setup_complete;
    ctx.repo = { ...ev.repo, submissions: ctx.repo.submissions, clone_url: ctx.repo.clone_url };
    renderSidebar();
    if (ctx.page?.kind === "setup" && wasSetup !== ctx.repo.setup_complete) renderSetup();
    if (ctx.page?.kind === "stage") {
      renderStageHead();
      renderRunner();
      loadFeedback().catch(() => {}); // a push can change which comments still apply
    }
  }
}

route();
