"use strict";

const $ = (selector) => document.querySelector(selector);
const SVGNS = "http://www.w3.org/2000/svg";
const PAGE = 300;

const state = {
  meta: null,
  characters: [],
  filtered: [],
  shown: PAGE,
  current: null,
  mode: "animate",
  speed: 1,
  cut: null,
  order: null,
  flag: { flagged: false, corrected: false, needs_improvement: false, note: "" },
  applied: null,
};

const color = (i) => `hsl(${(i * 137.508) % 360} 62% 40%)`;
const clone = (value) => JSON.parse(JSON.stringify(value));
const normalizeStroke = (stroke) => ({
  ...stroke,
  // Older reviews only stored one path; regions are kept as ordered parts.
  parts: stroke.parts || [{ kind: "path", d: stroke.d }],
});

function element(name, attributes = {}, children = []) {
  const node = document.createElementNS(SVGNS, name);
  for (const [key, value] of Object.entries(attributes)) {
    if (value !== null && value !== undefined) node.setAttribute(key, value);
  }
  for (const child of [].concat(children)) {
    if (typeof child === "string") node.append(document.createTextNode(child));
    else if (child) node.append(child);
  }
  return node;
}

function distance(a, b) {
  return Math.hypot(a[0] - b[0], a[1] - b[1]);
}

function polylineLength(points) {
  let total = 0;
  for (let i = 1; i < points.length; i++) total += distance(points[i - 1], points[i]);
  return total;
}

function penFor(stroke, viewBox) {
  if (stroke.pen && stroke.pen.length >= 2) return stroke.pen;
  const match = stroke.d.match(/-?\d+(?:\.\d+)?/g) || [];
  const numbers = match.map(Number);
  const xs = numbers.filter((_, i) => i % 2 === 0);
  const ys = numbers.filter((_, i) => i % 2 === 1);
  const [width, height] = viewBox.split(" ").slice(2).map(Number);
  if (!xs.length || !ys.length) return [[width / 2, height / 2], [width / 2 + 1, height / 2]];
  return [[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]];
}

function mergePen(first, second) {
  if (!first || first.length < 2) return second;
  if (!second || second.length < 2) return first;
  const end = first[first.length - 1];
  return distance(end, second[0]) <= distance(end, second[second.length - 1])
    ? first.concat(second)
    : first.concat(second.slice().reverse());
}

function splitSubpaths(d) {
  const parts = d.match(/M[^M]*/g);
  return parts && parts.length > 1 ? parts : null;
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || response.statusText);
  return value;
}

function status(message, error = false) {
  const node = $("#status");
  node.textContent = message;
  node.classList.toggle("error", error);
}

/* ---------------------------------------------------------------- list */

const filters = ["flagged", "human", "corrected-only", "improve-only", "reviewed"];
let selection = 0;
let restoring = false;

function syncFragment(push = false) {
  if (restoring || !state.meta) return;
  const path = state.current ? `${state.current.unicode}/${state.mode}` : "";
  const params = new URLSearchParams({ shown: Math.min(state.shown, state.filtered.length) });
  if ($("#search").value) params.set("q", $("#search").value);
  if ($("#sort").value !== "unicode") params.set("sort", $("#sort").value);
  for (const id of filters) if ($(`#${id}`).checked) params.set(id, "1");
  const hash = `#${path}?${params}`;
  if (location.hash !== hash) {
    if (push) history.pushState(null, "", hash);
    else history.replaceState(null, "", hash);
  }
}

async function restoreFragment() {
  const [path, query] = location.hash.slice(1).split("?");
  const [code, tab] = path.split("/");
  const params = new URLSearchParams(query);
  const mode = [...document.querySelectorAll(".tabs button")].find(b => b.dataset.mode === tab)?.dataset.mode;
  const shown = Number(params.get("shown"));
  const unicode = state.characters.find(row => row.unicode === code.toUpperCase())?.unicode;
  const request = ++selection;
  restoring = true;
  state.draw?.pending?.abort();
  $("#search").value = params.get("q") || "";
  $("#sort").value = params.get("sort") || "unicode";
  if (!$("#sort").value) $("#sort").value = "unicode";
  for (const id of filters) $(`#${id}`).checked = params.has(id);
  filterList(Number.isSafeInteger(shown) && shown > 0 ? shown : PAGE, unicode);
  if (!unicode) {
    state.current = null;
    $("#view").hidden = true;
    $("#empty").hidden = false;
    $("#empty").textContent = code ? "Unknown character." : "Choose a character to review.";
    renderList();
  } else if (state.current?.unicode === unicode) {
    state.mode = mode || "animate";
    render();
  } else {
    await select(unicode, mode, request);
  }
  if (request !== selection) return;
  restoring = false;
  $("#list button.active")?.scrollIntoView({ block: "nearest" });
}

async function loadCharacters() {
  const data = await api("/api/characters");
  state.meta = { typeface: data.typeface, variant: data.variant };
  state.characters = data.characters;
  $("#font").textContent = `${data.typeface} · ${data.variant} · ${data.characters.length.toLocaleString()} characters`;
  window.addEventListener("hashchange", restoreFragment);
  await restoreFragment();
}

function filterList(count = PAGE, reveal = null) {
  const query = $("#search").value.trim().toUpperCase();
  const flagged = $("#flagged").checked;
  const human = $("#human").checked;
  const corrected = $("#corrected-only").checked;
  const improve = $("#improve-only").checked;
  const reviewed = $("#reviewed").checked;
  const sort = $("#sort").value;
  let rows = state.characters.filter((row) =>
    (!query || query.includes(row.character) || row.unicode.includes(query)) &&
    (!flagged || row.flags) && (!human || row.flagged) &&
    ((!corrected && !improve) || (row.corrected && (row.needs_improvement ? improve : corrected))) &&
    (!reviewed || row.reviewed));
  const numeric = { continuity: 1, reference: -1, mincho: -1 }[sort];
  if (sort === "strokes-desc") rows.sort((a, b) => Number(b.strokes) - Number(a.strokes) || a.unicode.localeCompare(b.unicode));
  else if (numeric) rows.sort((a, b) => {
    const x = parseFloat(a[sort === "continuity" ? "continuity" : sort === "reference" ? "reference_iou" : "mincho_iou"]);
    const y = parseFloat(b[sort === "continuity" ? "continuity" : sort === "reference" ? "reference_iou" : "mincho_iou"]);
    return (isNaN(x) - isNaN(y)) || (isNaN(x) ? 0 : numeric * (x - y)) || a.unicode.localeCompare(b.unicode);
  });
  state.filtered = rows;
  const position = reveal ? rows.findIndex(row => row.unicode === reveal) : -1;
  state.shown = Math.min(rows.length, position >= count ? Math.ceil((position+1)/PAGE)*PAGE : count);
  renderList();
  syncFragment();
}

function renderList() {
  const list = $("#list");
  list.replaceChildren();
  $("#total").textContent = `${state.filtered.length.toLocaleString()} matching · showing ${Math.min(state.shown, state.filtered.length).toLocaleString()}`;
  for (const row of state.filtered.slice(0, state.shown)) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.className = state.current?.unicode === row.unicode ? "active" : "";
    for (const [name, text] of [["char", row.character], ["num", row.unicode],
                               ["num", row.strokes + " strokes"], ["num", row.continuity]]) {
      const span = document.createElement("span");
      span.className = name;
      span.textContent = text;
      button.append(span);
    }
    const dot = document.createElement("span");
    // Red: a person rejected it. Green: a person accepted it. Yellow: no
    // human decision yet, whether or not ml.py flagged it.
    dot.className = `dot${row.flagged ? " flag" : row.needs_improvement ? " improve" : row.corrected ? " corrected"
      : row.reviewed ? " pass" : " pending"}`;
    dot.textContent = "●";
    dot.title = row.flagged ? "Reviewed and flagged by a person"
      : row.needs_improvement ? "Machine incorrect, corrected · still needs improvement"
      : row.corrected ? "Machine incorrect, corrected · good"
      : row.reviewed ? "Reviewed and accepted by a person" : "Not reviewed yet";
    button.append(dot);
    button.addEventListener("click", () => select(row.unicode));
    item.append(button);
    list.append(item);
  }
  if (state.shown < state.filtered.length) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.textContent = `Show ${Math.min(PAGE, state.filtered.length - state.shown)} more…`;
    button.addEventListener("click", () => { state.shown += PAGE; renderList(); syncFragment(); });
    item.append(button);
    list.append(item);
  }
}

/* -------------------------------------------------------------- select */

async function select(unicode, mode, request) {
  const clicked = request === undefined;
  if (clicked) {
    request = ++selection;
    restoring = false;
  }
  try {
    status("Loading…");
    const data = await api(`/api/character/${unicode}`);
    if (request !== selection) return;
    state.current = data;
    const review = data.review || {};
    state.mode = mode || "animate";
    state.draw = { traces: [], history: [] };
    state.preview = false;
    const original = clone(data.strokes).map(normalizeStroke);
    state.cut = {
      original,
      strokes: (review.cut && review.cut.strokes && review.cut.strokes.length
        ? clone(review.cut.strokes) : clone(original)).map(normalizeStroke),
      traces: review.cut && review.cut.traces ? clone(review.cut.traces) : [],
      wrong: review.cut && review.cut.wrong ? clone(review.cut.wrong) : [],
      selected: [],
      move: false,
      split: false,
      history: [],
    };
    state.order = { traces: review.order && review.order.traces ? clone(review.order.traces) : [],
                    guides: review.order?.guides || null, history: [] };
    resolveSplitTraces();
    state.flag = { flagged: Boolean(review.flagged), corrected: Boolean(review.corrected),
                   needs_improvement: Boolean(review.corrected && review.needs_improvement),
                   note: review.flag_note || "" };
    updateFlag();
    $("#view").hidden = false;
    $("#empty").hidden = true;
    $("#delete").hidden = !data.review;
    state.applied = data.applied;
    $("#glyph").textContent = data.character;
    $("#code").textContent = data.unicode;
    const scores = data.scores;
    $("#scores").textContent = [
      `${scores.strokes} strokes`,
      scores.continuity && `continuity ${(+scores.continuity).toFixed(2)}`,
      scores.reference_iou && `reference ${(+scores.reference_iou).toFixed(2)}`,
      scores.mincho_iou && `Mincho ${(+scores.mincho_iou).toFixed(2)}`,
      scores.method && `method ${scores.method}`,
      data.order_source && `order ${data.order_source}`,
    ].filter(Boolean).join(" · ");
    document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.mode === state.mode)));
    status(data.review ? "Loaded saved review." : "Loaded generated output.");
    if (clicked) syncFragment(true);
    render();
    renderList();
  } catch (error) {
    if (request !== selection) return;
    status(error.message, true);
  }
}

/* --------------------------------------------------------------- modes */

function resolveSplitTraces() {
  // Legacy hits ignored clips and could assign both sides to the parent.
  // A separated branch can come before or after its parent in writing order.
  const reserved = new Set(state.order.traces.map(t => t.stroke));
  for (const name of [...reserved]) {
    const traces = state.order.traces.filter(t => t.stroke === name);
    if (!name || traces.length < 2) continue;
    const choices = state.cut.strokes.filter(s =>
      s.id === name || (s.id.startsWith(name+"-") && !reserved.has(s.id)));
    if (choices.length < 2) continue;
    for (const trace of traces) {
      if (!choices.length) break;
      const scores = choices.map(s => {
        const hit = strokeHit(s);
        return trace.points.filter(([x, y]) => hit(x, y)).length;
      });
      const [stroke] = choices.splice(scores.indexOf(Math.max(...scores)), 1);
      trace.stroke = stroke.id;
      reserved.add(stroke.id);
      if (trace.points.length > 1) trace.reversed = traceReversed(trace.points, stroke);
    }
  }
}

function tracePlan() {
  const strokes = state.cut.strokes;
  const index = new Map(strokes.map((stroke, i) => [stroke.id, i]));
  const resolved = state.order.traces;
  const counts = new Map();
  const traced = [];
  const reverse = new Set();
  const directions = new Map();
  for (const trace of resolved) {
    if (!trace.stroke || !index.has(trace.stroke)) continue;
    counts.set(trace.stroke, (counts.get(trace.stroke) || 0)+1);
    if (!traced.includes(trace.stroke)) traced.push(trace.stroke);
    if (trace.reversed) reverse.add(trace.stroke);
    directions.set(trace.stroke, directions.has(trace.stroke)
      ? directions.get(trace.stroke) !== Boolean(trace.reversed) ? null : Boolean(trace.reversed)
      : Boolean(trace.reversed));
  }
  // Traced strokes lead in trace order. Untraced strokes are stitched back
  // beside their original neighbours instead of being pushed to the end.
  const sequence = traced.slice();
  for (const stroke of strokes) {
    if (traced.includes(stroke.id)) continue;
    const at = index.get(stroke.id);
    let position = 0;
    for (let k = 0; k < sequence.length; k++) {
      if (index.get(sequence[k]) < at) position = k+1;
    }
    sequence.splice(position, 0, stroke.id);
  }
  return {
    sequence,
    reverse,
    conflicts: [...directions].filter(([, value]) => value === null).map(([id]) => id),
    duplicates: [...counts].filter(([, n]) => n > 1),
    unmatched: resolved.filter((t) => !t.stroke || !index.has(t.stroke)).length,
    traced: traced.length,
  };
}

function orderedStrokes() {
  const plan = tracePlan();
  const byId = new Map(state.cut.strokes.map((stroke) => [stroke.id, stroke]));
  return plan.sequence.map((id) => {
    const stroke = byId.get(id);
    if (!stroke) return null;
    return plan.reverse.has(id)
      ? { ...stroke, pen: [...(stroke.pen || [])].reverse() } : stroke;
  }).filter(Boolean);
}

function render() {
  if (!state.current) return;
  syncFragment();
  const stage = $("#stage");
  stage.replaceChildren();
  const drawing = state.mode === "draw";
  const preview = state.mode === "animate" && state.preview;
  $("#draw-controls").hidden = !drawing;
  $("#preview-controls").hidden = !preview;
  $("#save").hidden = drawing || preview;
  $("#draw-count").textContent = `${state.draw.traces.length} drawn`;
  $("#infer").disabled = !state.draw.traces.length || Boolean(state.draw.pending);
  $("#infer").textContent = state.draw.pending ? "Inferring…" : "Infer strokes";
  $("#clear").textContent = drawing ? "Clear drawing" : "Clear changes";
  $("#speed-controls").hidden = state.mode !== "animate";
  document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.mode === state.mode)));
  $("#undo").disabled = !(preview ? state.cut.history : state[state.mode]?.history)?.length;
  $("#clear").disabled = state.mode === "animate";
  if (state.mode === "animate") renderAnimation();
  if (state.mode === "cut") renderCut();
  if (state.mode === "order" || drawing) renderOrder(drawing);
}

/* ------------------------------------------------------------ animation */

const ANIMATION_STYLE = `
@keyframes draw{from{visibility:visible;stroke-dashoffset:var(--offset)}90%,100%{visibility:visible;stroke-dashoffset:0}}
@keyframes pending{from,to{opacity:0}}
.completed{animation-name:pending}
.brush{fill:none;stroke:var(--brush);stroke-linecap:round;stroke-linejoin:round;visibility:hidden;animation-name:draw;animation-timing-function:linear}
`;

function renderAnimation() {
  if (state.applied) {
    // Render the actual export on its own. A second inline SVG would share
    // the same s1, s2, ... fragment IDs and CSS animation names.
    const doc = new DOMParser().parseFromString(state.applied.svg, "image/svg+xml");
    if (doc.documentElement.localName !== "svg") throw new Error("Invalid applied SVG.");
    const svg = document.importNode(doc.documentElement, true);
    for (const node of svg.querySelectorAll(".completed, .brush")) {
      for (const key of ["animationDuration", "animationDelay"]) {
        if (node.style[key]) node.style[key] = `${parseFloat(node.style[key]) / state.speed}ms`;
      }
    }
    $("#stage").append(svg);
    const label = state.applied.path ? "Applied result" : "Flagged preview";
    $("#hint").textContent = `${label} · ${svg.querySelectorAll(".outline").length} strokes`;
    return;
  }
  const svg = element("svg", { viewBox: state.current.viewBox });
  const style = document.createElementNS(SVGNS, "style");
  style.textContent = ANIMATION_STYLE;
  svg.append(style);
  const [width, height] = state.current.viewBox.split(" ").slice(2).map(Number);
  const unit = Math.max(width, height) / 1024;
  const strokes = orderedStrokes();
  const defs = element("defs");
  svg.append(defs);
  const glyph = glyphClip(svg, "draft");
  const grey = element("g", { fill: "#d4dcd8" });
  const ink = element("g", { fill: "black" });
  const brushes = element("g");
  let start = 180 / state.speed;
  strokes.forEach((stroke, index) => {
    const pen = penFor(stroke, state.current.viewBox);
    const length = polylineLength(pen);
    const duration = Math.round((225 + length * 0.82 / unit) / state.speed);
    const radius = 72 * unit;
    const offset = Math.ceil(length + radius + 8 * unit);
    const id = `s${index + 1}`;
    const outline = element("g", { id, class: "outline",
      ...maskAttributes(svg, stroke, index, "draft", state.current.viewBox) });
    strokeParts(stroke).forEach((part, k) =>
      outline.append(partShape(svg, part, `draft-${index}-${k}`, glyph)));
    const white = outline.cloneNode(true);
    white.removeAttribute("id");
    white.removeAttribute("class");
    white.setAttribute("fill", "white");
    grey.append(outline);
    ink.append(element("use", { href: `#${id}`, class: "completed", style: `animation-duration:${start + duration}ms` }));
    // A mask unions separate paths. A clipPath containing <use href="#group">
    // is not reliably supported and hid the brush entirely.
    const mask = element("mask", { id: `m${index + 1}`, maskUnits: "userSpaceOnUse",
                                   x: 0, y: 0, width, height }, white);
    defs.append(mask);
    brushes.append(element("polyline", {
      points: pen.map((p) => p.join(",")).join(" "),
      class: "brush",
      "mask": `url(#m${index + 1})`,
      "stroke-width": 2 * radius,
      "stroke-dasharray": offset,
      style: `--offset:${offset};--brush:${color(index)};animation-duration:${duration}ms;animation-delay:${start}ms`,
    }));
    start += duration + 150 / state.speed;
  });
  svg.append(grey, ink, brushes);
  $("#stage").append(svg);
  $("#hint").textContent = `${strokes.length} strokes. ${state.cut.strokes.some(s =>
    s.clips?.length || s.parts.some(p => p.cuts?.length || p.kind === "region"))
    ? "Draft preview. Save review to fit the cut edges and brush paths."
    : "The colour follows the current stroke order."}`;
}

/* ------------------------------------------------------------------ cut */

let regionCounter = 0;

function strokeParts(stroke) {
  return stroke.parts && stroke.parts.length ? stroke.parts : [{ kind: "path", d: stroke.d }];
}

function axisPen(points) {
  const xs = points.map((p) => p[0]), ys = points.map((p) => p[1]);
  const box = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
  return box[2]-box[0] >= box[3]-box[1]
    ? [[box[0], (box[1]+box[3])/2], [box[2], (box[1]+box[3])/2]]
    : [[(box[0]+box[2])/2, box[1]], [(box[0]+box[2])/2, box[3]]];
}

function partPen(part) {
  if (part.pen && part.pen.length >= 2) return part.pen;
  if (part.kind === "region") return axisPen(part.points);
  // H, V and relative commands cannot be read as consecutive x,y pairs.
  const path = element("path", { d: part.d });
  const length = path.getTotalLength();
  return axisPen(Array.from({length: 65}, (_, i) => {
    const p = path.getPointAtLength(length*i/64);
    return [p.x, p.y];
  }));
}

function rebuildPen(stroke) {
  stroke.pen = stroke.parts.reduce((pen, part) => mergePen(pen, partPen(part)), null);
}

function polygonD(points) {
  return points.map((p, i) => `${i ? "L" : "M"}${p[0]} ${p[1]}`).join(" ")+" Z";
}

function partShape(svg, part, prefix, glyph, attributes = {}) {
  const region = part.kind === "region";
  let shape = element("path", {
    d: region ? polygonD(part.points) : part.d,
    "clip-path": region ? glyph : null, ...attributes,
  });
  for (const [index, cut] of (part.cuts || []).entries()) {
    const id = `${prefix}-${index}`;
    if (cut.inside) {
      svg.querySelector("defs").append(element("clipPath", { id },
        element("path", { d: polygonD(cut.points) })));
      shape = element("g", { "clip-path": `url(#${id})` }, shape);
    } else {
      shape = element("g", maskAttributes(svg, { clips: [cut.points] }, index,
        prefix, state.current.viewBox), shape);
    }
  }
  return shape;
}

// SVG isPointInFill ignores ancestor masks. Test the same part/clip
// intersection the editor draws, including previous moves and splits.
function strokeHit(stroke) {
  const ctx = document.createElement("canvas").getContext("2d");
  const hit = (d) => {
    const path = new Path2D(d);
    return (x, y) => ctx.isPointInPath(path, x, y);
  };
  const clips = (stroke.clips || []).map(points => hit(polygonD(points)));
  const original = strokeParts(stroke).some(p => p.kind === "region")
    ? state.cut.original.map(s => hit(s.d)) : [];
  const tests = strokeParts(stroke).map(part => {
    const region = part.kind === "region";
    const filled = hit(region ? polygonD(part.points) : part.d);
    const cuts = (part.cuts || []).map(c => ({ inside: c.inside, test: hit(polygonD(c.points)) }));
    return (x, y) => filled(x, y) && (!region || original.some(f => f(x, y))) &&
      cuts.every(c => c.test(x, y) === c.inside);
  });
  return (x, y) => !clips.some(f => f(x, y)) && tests.some(f => f(x, y));
}

function rasterOverlaps(points, strokes, viewBox) {
  // Approximate areas on a 192² grid. Exact Boolean work happens in apply.py.
  const [, , width, height] = viewBox.split(" ").map(Number);
  const n = 192;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = n;
  const ctx = canvas.getContext("2d");
  const region = new Path2D(polygonD(points));
  const paths = strokes.map(strokeHit);
  const regionMask = new Uint8Array(n*n);
  const masks = strokes.map(() => new Uint8Array(n*n));
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) {
      const px = (x+.5)*width/n, py = (y+.5)*height/n, i = y*n+x;
      if (ctx.isPointInPath(region, px, py)) regionMask[i] = 1;
      paths.forEach((hit, k) => { if (hit(px, py)) masks[k][i] = 1; });
    }
  }
  const regionArea = regionMask.reduce((a, b) => a+b, 0);
  return strokes.map((stroke, k) => {
    let intersection = 0, area = 0;
    masks[k].forEach((inside, i) => {
      if (inside) { area++; if (regionMask[i]) intersection++; }
    });
    return { stroke, intersection, area, regionArea };
  });
}

function glyphClip(svg, prefix) {
  // A clip path of every original outline: drawing outside the character is
  // hidden here and intersected exactly with the glyph in apply.py.
  let defs = svg.querySelector("defs");
  if (!defs) { defs = element("defs"); svg.prepend(defs); }
  const id = `${prefix}-glyph-clip`;
  if (!svg.querySelector(`#${id}`)) {
    const clip = element("clipPath", { id });
    for (const stroke of state.cut.original) clip.append(element("path", { d: stroke.d }));
    defs.append(clip);
  }
  return `url(#${id})`;
}

function snapPoints(points, svg, viewBox) {
  // Magnetic lasso: pull vertices onto nearby existing outlines. Sampling
  // the rendered paths keeps this exact in the font's own coordinates.
  const samples = [];
  for (const path of svg.querySelectorAll(".cut-path path, .guide-path")) {
    const length = path.getTotalLength();
    const step = Math.max(2, length / 400);
    for (let along = 0; along <= length; along += step) {
      const p = path.getPointAtLength(along);
      samples.push([p.x, p.y]);
    }
  }
  if (!samples.length) return { points, snapped: 0 };
  const [, , width, height] = viewBox.split(" ").map(Number);
  const threshold = Math.max(width, height) / 1024 * 12;
  let snapped = 0;
  const moved = points.map(([x, y]) => {
    let best = null;
    let bestDistance = threshold * threshold;
    for (const [sx, sy] of samples) {
      const d = (sx-x)**2 + (sy-y)**2;
      if (d < bestDistance) { bestDistance = d; best = [sx, sy]; }
    }
    if (!best) return [x, y];
    snapped += 1;
    return [Math.round(best[0] * 10) / 10, Math.round(best[1] * 10) / 10];
  });
  const cleaned = [];
  for (const point of moved) {
    if (!cleaned.length || distance(point, cleaned[cleaned.length - 1]) > .5) cleaned.push(point);
  }
  return { points: cleaned, snapped };
}

function maskAttributes(svg, stroke, index, prefix, viewBox) {
  if (!stroke.clips || !stroke.clips.length) return {};
  let defs = svg.querySelector("defs");
  if (!defs) { defs = element("defs"); svg.prepend(defs); }
  const [, , width, height] = viewBox.split(" ").map(Number);
  const id = `${prefix}-mask-${index}`;
  const mask = element("mask", { id, maskUnits: "userSpaceOnUse", x: 0, y: 0, width, height });
  mask.append(element("rect", { x: 0, y: 0, width, height, fill: "white" }));
  for (const clip of stroke.clips) mask.append(element("path", { d: polygonD(clip), fill: "black" }));
  defs.append(mask);
  return { mask: `url(#${id})` };
}

function toggleStrokeSelection(id) {
  const at = state.cut.selected.findIndex((s) => s.stroke === id);
  if (at >= 0) state.cut.selected.splice(at, 1);
  else state.cut.selected.push({ stroke: id, index: 0 });
  render();
}

function renderCut() {
  const tools = document.createElement("div");
  tools.className = "cut-tools";
  const ids = [...new Set(state.cut.selected.map((s) => s.stroke))];
  const merge = document.createElement("button");
  merge.textContent = `Merge selected${ids.length ? ` (${ids.length})` : ""}`;
  merge.disabled = ids.length < 2;
  merge.addEventListener("click", groupSelected);
  const split = document.createElement("button");
  split.textContent = "Split selected";
  split.disabled = ids.length !== 1;
  split.addEventListener("click", () => splitStroke(ids[0]));
  const move = document.createElement("button");
  move.textContent = state.cut.move ? "Cancel move"
    : `Move portion${ids.length === 2 ? ` ${ids[0]} → ${ids[1]}` : ""}`;
  move.disabled = !state.cut.move && ids.length !== 2;
  move.addEventListener("click", () => {
    if (state.cut.move) state.cut.move = false;
    else { state.cut.active = ids[1]; state.cut.move = true; }
    render();
  });
  const splitDraw = document.createElement("button");
  splitDraw.textContent = state.cut.split ? "Cancel split" : "Split by drawing";
  splitDraw.disabled = !state.cut.split && ids.length !== 1;
  splitDraw.addEventListener("click", () => {
    state.cut.split = !state.cut.split;
    render();
  });
  tools.append(merge, split, move, splitDraw);
  const svg = element("svg", { viewBox: state.current.viewBox, class: "cut" });
  const glyph = glyphClip(svg, "cut");
  state.cut.strokes.forEach((stroke, index) => {
    const parts = strokeParts(stroke);
    const region = parts.some((part) => part.kind === "region");
    const group = element("g", {
      class: `cut-path${region ? " region-path" : ""}`,
      "data-id": stroke.id,
      fill: color(index), "fill-opacity": region ? ".18" : ".32",
      stroke: color(index), "stroke-width": region ? "2" : "1.1",
      ...(region ? { "clip-path": glyph } : {}),
      ...maskAttributes(svg, stroke, index, "cut", state.current.viewBox),
    });
    parts.forEach((part, k) => group.append(partShape(svg, part, `cut-${index}-${k}`, glyph,
      { "stroke-dasharray": part.kind === "region" ? "5 3" : null })));
    if (!state.cut.move && !state.cut.split) group.addEventListener("pointerdown", (event) => {
      event.stopPropagation();
      toggleStrokeSelection(stroke.id);
    });
    svg.append(group);
  });
  const list = document.createElement("div");
  list.className = "stroke-list";
  state.cut.strokes.forEach((stroke, index) => {
    const label = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = ids.includes(stroke.id);
    box.addEventListener("change", () => toggleStrokeSelection(stroke.id));
    const swatch = document.createElement("span");
    swatch.className = "swatch";
    swatch.style.background = color(index);
    const text = document.createElement("span");
    text.textContent = `${index + 1} · ${stroke.id} · ${strokeParts(stroke).length} part(s)`;
    label.append(box, swatch, text);
    list.append(label);
  });
  const partList = document.createElement("div");
  partList.className = "part-list";
  if (!state.cut.move && ids.length === 1) {
    const stroke = state.cut.strokes.find((s) => s.id === ids[0]);
    const parts = stroke ? strokeParts(stroke) : [];
    if (parts.length > 1) {
      const heading = document.createElement("p");
      heading.textContent = `Animation order for ${stroke.id}`;
      partList.append(heading);
      parts.forEach((part, index) => {
        const row = document.createElement("div");
        row.className = "part-row";
        const label = document.createElement("span");
        label.textContent = `${index + 1}. ${part.kind}`;
        const up = document.createElement("button");
        up.textContent = "↑";
        up.disabled = index === 0;
        up.addEventListener("click", () => movePart(stroke, index, index - 1));
        const down = document.createElement("button");
        down.textContent = "↓";
        down.disabled = index === parts.length - 1;
        down.addEventListener("click", () => movePart(stroke, index, index + 1));
        row.append(label, up, down);
        partList.append(row);
      });
    }
  }
  if (state.cut.move) {
    drawRegions(svg, "reassign");
    $("#stage").append(tools, svg);
    $("#hint").textContent = `Draw around the portion to move from ${ids[0]} to ${ids[1]}.`;
  } else if (state.cut.split) {
    drawRegions(svg, "split");
    $("#stage").append(tools, svg);
    $("#hint").textContent = `Draw around the portion of ${ids[0]} that should become a new stroke.`;
  } else {
    $("#stage").append(tools, svg, list, partList);
    $("#hint").textContent = "Check strokes to merge them, or check one and split it into its parts. Check two to move a portion from the first to the second.";
  }
}

function insertTraceAfter(sourceId, stroke) {
  const at = state.order.traces.findIndex((t) => t.stroke === sourceId);
  if (at < 0 || !stroke.pen) return;
  state.order.traces.splice(at+1, 0, { points: clone(stroke.pen),
                                       stroke: stroke.id, reversed: false });
}

// A lasso selects ink, not the direction or endpoints of a stroke. Sample
// the masked part itself, including any previous splits, to guide a new pen.
function inkPen(part, prior) {
  const hit = strokeHit({parts: [part]});
  // Keep bends and hooks if the existing pen actually follows this piece.
  const retained = [];
  for (let i = 1; i < (prior?.length || 0); i++) {
    const a = prior[i-1], b = prior[i];
    const steps = Math.max(1, Math.ceil(distance(a, b)/5));
    for (let j = 0; j <= steps; j++) {
      const p = a.map((v, k) => v+(b[k]-v)*j/steps);
      if (hit(...p)) retained.push(p);
    }
  }
  const [x, y, width, height] = state.current.viewBox.split(" ").map(Number);
  const ink = [];
  const step = Math.max(width, height)/256;
  for (let a = x+step/2; a < x+width; a += step) {
    for (let b = y+step/2; b < y+height; b += step) {
      if (hit(a, b)) ink.push([a, b]);
    }
  }
  if (!ink.length) return null;
  const bounds = axisPen(ink);
  const axis = bounds[0][0] === bounds[1][0] ? 1 : 0;
  if (retained.length > 1 && polylineLength(retained) >= .6*polylineLength(bounds)) return retained;
  const sorted = ink.sort((a, b) => a[axis]-b[axis]);
  const start = sorted[0][axis], span = sorted.at(-1)[axis]-start;
  const bins = Array.from({length: 12}, () => []);
  for (const point of sorted) {
    bins[Math.floor(12*(point[axis]-start)/(span+step))].push(point);
  }
  const pen = bins.filter(bin => bin.length).map(bin =>
    bin.sort((a, b) => a[1-axis]-b[1-axis])[Math.floor(bin.length/2)]);
  if (pen.length < 2) return axisPen(ink);
  if (prior && traceReversed(prior, {pen})) pen.reverse();
  return pen;
}

// Keep the original drawing slots even while two strokes temporarily share
// one outline. A later split can recover both drawings in their old positions.
function reconcileCuts(removed, pieces) {
  const before = state.cut.history.at(-1);
  const affected = new Set(removed);
  const traces = clone(before.traces);
  if (!traces.some(t => affected.has(t.stroke))) return;
  const inferred = before.strokes.every(s => /^t\d+/.test(s.id));
  if (!inferred) return;
  if (!state.order.guides) {
    traces.forEach((t, slot) => { t.slot = slot; });
    state.order.guides = traces.map(t => t.points);
  }
  const guides = state.order.guides;
  const kept = traces.filter(t => !affected.has(t.stroke));
  const used = new Set(kept.map(t => t.slot));
  const candidates = [];
  for (const piece of pieces) {
    const hit = strokeHit(piece);
    guides.forEach((points, slot) => {
      if (used.has(slot)) return;
      const old = traces.find(t => t.slot === slot);
      const same = old?.stroke === piece.id;
      const coverage = points.filter(([x,y]) => hit(x,y)).length / points.length;
      if (!same && coverage < .25) return;
      // A move changes only the ink, never the identity of either stroke.
      const move = removed.length === 2 && pieces.length === 2;
      candidates.push({piece, slot, coverage, score: coverage + (same ? (move ? 2 : .25) : 0)});
    });
  }
  const assigned = new Map();
  for (const {piece, slot, coverage} of candidates.sort((a,b) => b.score-a.score)) {
    if (used.has(slot) || assigned.has(piece)) continue;
    used.add(slot);
    const old = traces.find(t => t.slot === slot);
    const points = piece.parts.some(p => p.cuts?.length) && coverage < .7
      ? clone(piece.pen) : guides[slot];
    assigned.set(piece, {stroke: piece.id, points, slot,
      reversed: old?.stroke === piece.id ? old.reversed : traceReversed(points, piece)});
  }
  // Extra pieces get a local guide beside their parent. They never displace
  // an unrelated drawing or duplicate a surviving trace after a merge.
  const replacement = pieces.map(piece => assigned.get(piece) || {
    stroke: piece.id, points: clone(piece.pen), reversed: false, slot: null,
  });
  const at = traces.findIndex(t => affected.has(t.stroke));
  kept.splice(at, 0, ...replacement);
  const ordered = kept.filter(t => t.slot != null).sort((a,b) => a.slot-b.slot);
  state.order.traces = kept.map(t => t.slot == null ? t : ordered.shift());
}

function mergeTraces(group, target) {
  const ids = group.map(s => s.id);
  const surviving = state.order.traces.some(t => t.stroke === target.id);
  let added = false;
  state.order.traces = state.order.traces.filter(t => {
    if (!ids.includes(t.stroke)) return true;
    if (added || (surviving && t.stroke !== target.id)) return false;
    t.stroke = target.id;
    added = true;
    return true;
  });
  reconcileCuts(ids, [target]);
}

function movePart(stroke, from, to) {
  snapshotCut();
  [stroke.parts[from], stroke.parts[to]] = [stroke.parts[to], stroke.parts[from]];
  rebuildPen(stroke);
  state.cut.selected = [{ stroke: stroke.id, index: 0 }];
  status(`Moved ${stroke.id} part ${from + 1} to position ${to + 1}.`);
  render();
}

function smoothPoints(points, rounds = 2) {
  // Chaikin corner cutting removes pointer jitter while keeping the loop.
  for (let round = 0; round < rounds && points.length >= 4; round++) {
    const out = [points[0]];
    for (let i = 0; i < points.length-1; i++) {
      const a = points[i], b = points[i+1];
      out.push([.75*a[0]+.25*b[0], .75*a[1]+.25*b[1]],
               [.25*a[0]+.75*b[0], .25*a[1]+.75*b[1]]);
    }
    out.push(points[points.length-1]);
    points = out;
  }
  const clean = [];
  for (const point of points) {
    if (!clean.length || distance(point, clean[clean.length-1]) >= 2) clean.push(point);
  }
  return clean.length >= 3 ? clean : points;
}

function tracePolygon(points, width) {
  const half = width/2, left = [], right = [];
  points.forEach((point, i) => {
    const a = points[Math.max(0, i-1)], b = points[Math.min(points.length-1, i+1)];
    let dx = b[0]-a[0], dy = b[1]-a[1];
    const length = Math.hypot(dx, dy) || 1;
    dx /= length; dy /= length;
    left.push([point[0]-dy*half, point[1]+dx*half]);
    right.push([point[0]+dy*half, point[1]-dx*half]);
  });
  return [...left, ...right.reverse()];
}

function drawJoinPoints(svg) {
  const layer = element("g");
  state.cut.strokes.forEach((stroke) => {
    const pen = penFor(stroke, state.current.viewBox);
    layer.append(element("polyline", {
      points: pen.map((p) => p.join(",")).join(" "), class: "pen-line",
    }));
    pen.forEach((point, index) => {
      const marked = (state.cut.wrong || []).some((w) => w.stroke === stroke.id && w.index === index);
      const selected = (state.cut.selected || []).some(
        (s) => s.stroke === stroke.id && s.index === index);
      const dot = element("circle", {
        cx: point[0], cy: point[1], r: 7, "data-stroke": stroke.id, "data-index": index,
        class: `join-point${marked ? " marked" : ""}${selected ? " selected" : ""}`,
      });
      dot.addEventListener("pointerdown", (event) => {
        event.stopPropagation();
        const at = state.cut.selected.findIndex(
          (s) => s.stroke === stroke.id && s.index === index);
        if (at >= 0) state.cut.selected.splice(at, 1);
        else state.cut.selected.push({ stroke: stroke.id, index });
        render();
      });
      layer.append(dot);
      if (selected) {
        // Number dots in click order: it sets the merged pen order and which
        // end of a separated span becomes the start.
        const rank = state.cut.selected.findIndex(
          (s) => s.stroke === stroke.id && s.index === index);
        layer.append(element("text", {
          x: point[0]+9, y: point[1]-7, class: "join-label",
        }, String(rank+1)));
      }
    });
  });
  svg.append(layer);
}

function reorderSelected() {
  const target = state.cut.strokes.find((s) => s.id === state.cut.selected[0]?.stroke);
  if (!target) return;
  const clicked = state.cut.selected.filter((s) => s.stroke === target.id).map((s) => s.index);
  if (clicked.length < 2) {
    status("Select at least two joins on this stroke.", true);
    return;
  }
  snapshotCut();
  const original = penFor(target, state.current.viewBox).map((p) => p.slice());
  const pen = original.map((p) => p.slice());
  const slots = [...clicked].sort((a, b) => a-b);
  // Click order fills the vertices in their original sorted positions.
  slots.forEach((slot, k) => { pen[slot] = original[clicked[k]].slice(); });
  target.pen = pen;
  state.cut.selected = [];
  status(`Reordered ${slots.length} joins on ${target.id} by click order.`);
  render();
}

function strokeHalfWidth(id, pen) {
  const group = [...document.querySelectorAll(".cut-path")].find((g) => g.dataset.id === id);
  if (!group) return null;
  const samples = [];
  for (const path of group.querySelectorAll("path")) {
    const length = path.getTotalLength();
    const step = Math.max(1, length/200);
    for (let along = 0; along <= length; along += step) {
      const p = path.getPointAtLength(along);
      samples.push([p.x, p.y]);
    }
  }
  if (!samples.length) return null;
  return Math.max(...pen.map((point) =>
    Math.min(...samples.map((q) => Math.hypot(point[0]-q[0], point[1]-q[1])))));
}

function separateSelected() {
  const target = state.cut.strokes.find((s) => s.id === state.cut.selected[0]?.stroke);
  if (!target) return;
  const pen = penFor(target, state.current.viewBox);
  // Click order defines direction: the first dot is the new stroke's start.
  const clicked = state.cut.selected.filter((s) => s.stroke === target.id);
  const first = clicked[0]?.index, last = clicked[clicked.length-1]?.index;
  if (first === undefined || first === last) {
    status("Select at least two different joins on this stroke.", true);
    return;
  }
  snapshotCut();
  const [, , width, height] = state.current.viewBox.split(" ").map(Number);
  const lo = Math.min(first, last), hi = Math.max(first, last);
  let part = pen.slice(lo, hi+1);
  if (first > last) part = part.slice().reverse();
  // Cover the whole stroke, not just a narrow band around its pen.
  const half = strokeHalfWidth(target.id, part);
  const band = half === null ? Math.max(width, height)/1024*24 : 2*(half+4);
  const region = tracePolygon(part, band);
  // The whole selected span becomes one new stroke. Every existing stroke
  // yields that region, so the ink is partitioned rather than duplicated.
  for (const stroke of state.cut.strokes) {
    stroke.clips = [...(stroke.clips || []), region];
  }
  let id, counter = 0;
  do { id = `${target.id}-p${++counter}`; } while (state.cut.strokes.some((s) => s.id === id));
  state.cut.strokes.push({ id, d: polygonD(region), pen: part, sources: [],
                          parts: [{ kind: "region", points: region }] });
  insertTraceAfter(target.id, state.cut.strokes.at(-1));
  state.cut.selected = [];
  status(`Separated joins ${lo}–${hi} from ${target.id} into ${id}`
         + `${first > last ? " (reversed)" : ""}.`);
  render();
}

function groupSelected() {
  const ids = [...new Set(state.cut.selected.map((s) => s.stroke))];
  if (ids.length < 2) {
    status("Select dots on at least two strokes.", true);
    return;
  }
  snapshotCut();
  // The first clicked stroke becomes the surviving stroke and pen order.
  const group = ids.map((id) => state.cut.strokes.find((s) => s.id === id)).filter(Boolean);
  const target = group[0];
  target.parts = group.flatMap((s) => s.parts.map((part) =>
    s.parts.length === 1 && !part.pen ? { ...part, pen: s.pen } : part));
  target.d = group.map((s) => s.d).join(" ");
  target.pen = group.reduce((pen, s) => mergePen(pen, s.pen), null);
  target.sources = group.map((s) => s.id);
  state.cut.strokes = state.cut.strokes.filter((s) => !group.slice(1).includes(s));
  mergeTraces(group, target);
  state.cut.selected = [];
  status(`Merged ${group.length} strokes into ${target.id}.`);
  render();
}

function drawCutTraces(svg) {
  const group = element("g");
  state.cut.traces.forEach((trace, index) => {
    group.append(element("polyline", {
      points: trace.points.map((p) => p.join(",")).join(" "),
      class: "trace-line", stroke: color(index),
    }));
    group.append(element("text", { x: trace.points[0][0], y: trace.points[0][1]-4,
                                  class: "trace-label", fill: color(index) }, String(index+1)));
  });
  svg.append(group);
  const live = element("polyline", { class: "trace-line", stroke: "#172f31" });
  svg.append(live);
  let points = null;
  const point = (event) => {
    const p = svg.createSVGPoint(); p.x = event.clientX; p.y = event.clientY;
    const q = p.matrixTransform(svg.getScreenCTM().inverse());
    return [Math.round(q.x*10)/10, Math.round(q.y*10)/10];
  };
  svg.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    event.preventDefault();
    svg.setPointerCapture(event.pointerId);
    points = [point(event)];
  });
  svg.addEventListener("pointermove", (event) => {
    if (!points) return;
    const next = point(event);
    if (distance(points[points.length-1], next) >= 2) {
      points.push(next);
      live.setAttribute("points", points.map((p) => p.join(",")).join(" "));
    }
  });
  const finish = () => {
    if (!points) return;
    if (points.length >= 2) {
      snapshotCut();
      state.cut.traces.push({ points });
      status(`Drawing ${state.cut.traces.length} recorded.`);
      render();
    }
    points = null;
  };
  svg.addEventListener("pointerup", finish);
  svg.addEventListener("pointercancel", finish);
}

function segmentDistance(point, a, b) {
  const dx = b[0]-a[0], dy = b[1]-a[1];
  const t = Math.max(0, Math.min(1, ((point[0]-a[0])*dx+(point[1]-a[1])*dy)/(dx*dx+dy*dy || 1)));
  return Math.hypot(point[0]-a[0]-t*dx, point[1]-a[1]-t*dy);
}

function polylineDistance(first, second) {
  const one = (a, b) => {
    let total = 0;
    for (const point of a) {
      let best = Infinity;
      for (let i = 1; i < b.length; i++) best = Math.min(best, segmentDistance(point, b[i-1], b[i]));
      if (b.length === 1) best = distance(point, b[0]);
      total += best;
    }
    return total/Math.max(1, a.length);
  };
  return (one(first, second)+one(second, first))/2;
}

function inferCut() {
  const traces = state.cut.traces;
  if (!traces.length) return;
  snapshotCut();
  const [, , width, height] = state.current.viewBox.split(" ").map(Number);
  const regions = traces.map((trace) => tracePolygon(trace.points, Math.max(width, height)/1024*30));
  const overlaps = regions.map((region) =>
    rasterOverlaps(region, state.cut.strokes, state.current.viewBox));
  // Match to the stroke centreline, not to its filled area: a thin drawn
  // line should still claim a thick stroke.
  const pens = state.cut.strokes.map((stroke) => penFor(stroke, state.current.viewBox));
  const owner = new Map();
  state.cut.strokes.forEach((stroke, index) => {
    const pen = pens[index];
    const xs = pen.map((p) => p[0]), ys = pen.map((p) => p[1]);
    const scale = Math.sqrt(Math.max(1, (Math.max(...xs)-Math.min(...xs)) *
                                       (Math.max(...ys)-Math.min(...ys))));
    const threshold = Math.min(60, Math.max(12, .45*scale+8));
    let best = null;
    traces.forEach((trace, t) => {
      const away = polylineDistance(trace.points, pen);
      if (!best || away < best.away) best = { trace: t, away };
    });
    if (best && best.away <= threshold) owner.set(stroke.id, best);
  });
  const groups = traces.map(() => []);
  const kept = [];
  for (const stroke of state.cut.strokes) {
    const found = owner.get(stroke.id);
    if (found) groups[found.trace].push(stroke);
    else kept.push(stroke);
  }
  const created = groups.map((group, trace) => {
    const xs = regions[trace].map((p) => p[0]), ys = regions[trace].map((p) => p[1]);
    const box = [[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]];
    if (!group.length) {
      return { id: `r${trace+1}`, d: polygonD(regions[trace]), pen: box, sources: [],
               parts: [{ kind: "region", points: regions[trace] }] };
    }
    return {
      id: group[0].id,
      d: group.map((s) => s.d).join(" ")+" "+polygonD(regions[trace]),
      pen: group.reduce((pen, s) => mergePen(pen, s.pen), null) || box,
      parts: [...group.flatMap((s) => s.parts), { kind: "region", points: regions[trace] }],
      sources: group.map((s) => s.id),
    };
  });
  for (const stroke of kept) {
    overlaps.forEach((rows, trace) => {
      // Trimming at a mere crossing would cut an unrelated stroke. Only a
      // drawing that substantially covers it should take its ink.
      if (rows.some((o) => o.stroke === stroke &&
                          o.intersection/Math.max(1, o.area) >= .3)) {
        stroke.clips = [...(stroke.clips || []), regions[trace]];
      }
    });
  }
  state.cut.strokes = [...kept, ...created];
  // Keep the traces: apply.py replays them through the trained LightGBM
  // engine, while the strokes above remain the instant preview.
  status(`Inferred ${created.length} strokes from ${traces.length} drawings; `
         + `${owner.size} existing stroke(s) matched, ${kept.length} kept.`);
  render();
}

function drawRegions(svg, mode = null) {
  const live = element("polyline", { class: "trace-line", stroke: "#172f31", "stroke-dasharray": "4 3" });
  svg.append(live);
  let points = null;
  const point = (event) => {
    const p = svg.createSVGPoint();
    p.x = event.clientX;
    p.y = event.clientY;
    const q = p.matrixTransform(svg.getScreenCTM().inverse());
    return [Math.round(q.x * 10) / 10, Math.round(q.y * 10) / 10];
  };
  svg.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    event.preventDefault();
    svg.setPointerCapture(event.pointerId);
    points = [point(event)];
    live.setAttribute("points", points.join(" "));
  });
  svg.addEventListener("pointermove", (event) => {
    if (!points) return;
    const next = point(event);
    if (distance(points[points.length - 1], next) >= 2) {
      points.push(next);
      live.setAttribute("points", points.map((p) => p.join(",")).join(" "));
    }
  });
  const finish = () => {
    if (!points) return;
    const magnetic = points.length >= 3 ? snapPoints(points, svg, state.current.viewBox) : null;
    if (magnetic) points = magnetic.points;
    points = smoothPoints(points, 2);
    if (points.length >= 3) {
      const polygon = polygonD(points);
      const xs = points.map((p) => p[0]);
      const ys = points.map((p) => p[1]);
      const pen = [[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]];
      if (mode === "reassign" || mode === "split") {
        const source = state.cut.strokes.find(s => s.id === state.cut.selected[0]?.stroke);
        const [hit] = rasterOverlaps(points, [source], state.current.viewBox);
        if (!hit.intersection || hit.intersection === hit.area) {
          status("Draw around part of the selected stroke, leaving some ink outside.", true);
          live.removeAttribute("points");
          points = null;
          return;
        }
        // Both halves reference the same source and seam. The lasso is a
        // selection, never a new outline or a mask over unrelated strokes.
        const half = inside => source.parts.flatMap(part => {
          const masked = {...part, cuts: [...(part.cuts || []), { points, inside }]};
          const guide = inkPen(masked, part.pen || source.pen);
          return guide ? [{...masked, pen: guide}] : [];
        });
        const selected = half(true);
        const rest = half(false);
        if (!selected.length || !rest.length) {
          status("Select a larger piece of ink.", true);
          live.removeAttribute("points");
          points = null;
          return;
        }
        snapshotCut();
        source.parts = rest;
        rebuildPen(source);
        const selectedPen = selected.reduce((p, part) => mergePen(p, part.pen), null);
        if (mode === "reassign") {
          const target = state.cut.strokes.find(s => s.id === state.cut.active);
          if (target.parts.length === 1) target.parts[0].pen ||= target.pen;
          target.parts.push(...selected);
          target.d = `${target.d} ${polygon}`;
          target.pen = mergePen(target.pen, selectedPen);
          reconcileCuts([source.id, target.id], [source, target]);
          status(`Moved a portion of ${source.id} to ${target.id}.`);
        } else {
          let id, counter = 0;
          do { id = `${source.id}-p${++counter}`; }
          while (state.cut.strokes.some(s => s.id === id));
          const piece = { id, d: polygon, pen: selectedPen, sources: [], parts: selected };
          state.cut.strokes.splice(state.cut.strokes.indexOf(source)+1, 0, piece);
          insertTraceAfter(source.id, piece);
          reconcileCuts([source.id], [source, piece]);
          status(`Split the drawn area into ${id}.`);
        }
        state.cut.move = false;
        state.cut.split = false;
        state.cut.selected = [];
        render();
        points = null;
        return;
      }
      snapshotCut();
      const overlaps = rasterOverlaps(points, state.cut.strokes, state.current.viewBox);
      const ranked = overlaps.filter((o) => o.intersection > 0).sort((a, b) =>
        Math.max(b.intersection/Math.max(1, b.area), b.intersection/Math.max(1, b.regionArea)) -
        Math.max(a.intersection/Math.max(1, a.area), a.intersection/Math.max(1, a.regionArea)));
      const strong = ranked.filter((o) => o.intersection/o.area >= .5 ||
                                            o.intersection/o.regionArea >= .6);
      let target = null;
      if (strong.length) {
        // Snap to exact existing outlines. Any other substantially covered
        // stroke is absorbed, and the rough polygon only supplies the ink
        // that falls outside them.
        const absorbed = strong.map((o) => o.stroke);
        target = absorbed[0];
        target.parts = [...absorbed.flatMap((s) => s.parts), { kind: "region", points }];
        target.d = absorbed.map((s) => s.d).join(" ")+" "+polygon;
        target.pen = absorbed.reduce((pen, s) => mergePen(pen, s.pen), null) || pen;
        target.sources = absorbed.map((s) => s.id);
        const merged = new Set(absorbed.slice(1));
        state.cut.strokes = state.cut.strokes.filter((s) => !merged.has(s));
        mergeTraces(absorbed, target);
      } else {
        regionCounter += 1;
        target = { id: `r${regionCounter}`, d: polygon, pen,
                   parts: [{ kind: "region", points }], sources: [] };
        state.cut.strokes.push(target);
      }
      let trimmed = 0;
      for (const o of ranked) {
        if (o.stroke === target) continue;
        o.stroke.clips = [...(o.stroke.clips || []), points];
        trimmed += 1;
      }
      status(`${strong.length
        ? `Snapped to ${strong.length > 1 ? `${strong.length} outlines` : target.id}`
          + `${trimmed ? `; trimmed ${trimmed} overlapping stroke(s)` : ""}.`
        : `No existing stroke was covered; added drawn stroke ${target.id}${trimmed ? ` and trimmed ${trimmed}` : ""}.`}`
        + (magnetic?.snapped ? ` ${magnetic.snapped} vertices magnetized.` : ""));
      render();
    }
    points = null;
  };
  svg.addEventListener("pointerup", finish);
  svg.addEventListener("pointercancel", finish);
}

let drag = null;

function startDrag(event, stroke, path) {
  if (event.button !== 0) return;
  event.preventDefault();
  state.cut.active = stroke.id;
  document.querySelectorAll(".cut-path").forEach((node) =>
    node.classList.toggle("active", node.dataset.id === stroke.id));
  const ghost = document.createElement("div");
  ghost.className = "drag-ghost";
  ghost.textContent = stroke.id;
  document.body.append(ghost);
  path.classList.add("dragging");
  drag = { stroke, path, ghost, target: null };
  const move = (e) => {
    ghost.style.left = `${e.clientX + 12}px`;
    ghost.style.top = `${e.clientY + 12}px`;
    drag.target?.classList.remove("target");
    $("#split-zone").classList.remove("over");
    const under = document.elementFromPoint(e.clientX, e.clientY);
    const target = under?.closest(".cut-path");
    if (target && target.dataset.id !== stroke.id) {
      target.classList.add("target");
      drag.target = target;
    } else {
      drag.target = null;
      if (under?.closest("#split-zone")) $("#split-zone").classList.add("over");
    }
  };
  const up = (e) => {
    window.removeEventListener("pointermove", move);
    ghost.remove();
    path.classList.remove("dragging");
    drag?.target?.classList.remove("target");
    $("#split-zone").classList.remove("over");
    const under = document.elementFromPoint(e.clientX, e.clientY);
    const target = under?.closest(".cut-path");
    if (target && target.dataset.id !== stroke.id) mergeStroke(stroke.id, target.dataset.id);
    else if (under?.closest("#split-zone")) splitStroke(stroke.id);
    drag = null;
  };
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", up, { once: true });
}

function snapshotCut() {
  state.applied = null;
  state.preview = false;
  // Keep traces with the strokes so undo also reverses id remapping.
  state.cut.history.push({ strokes: clone(state.cut.strokes), traces: clone(state.order.traces),
                           guides: state.order.guides, orderHistory: state.order.history,
                           drawings: clone(state.cut.traces), wrong: clone(state.cut.wrong) });
  state.order.history = [];
  if (state.cut.history.length > 60) state.cut.history.shift();
}

function mergeStroke(sourceId, targetId) {
  const strokes = state.cut.strokes;
  const source = strokes.find((s) => s.id === sourceId);
  const target = strokes.find((s) => s.id === targetId);
  if (!source || !target) return;
  snapshotCut();
  target.d = `${target.d} ${source.d}`;
  target.pen = mergePen(target.pen, source.pen);
  target.parts = [...target.parts, ...source.parts];
  target.sources = [...(target.sources || [target.id]), ...(source.sources || [source.id])];
  state.cut.strokes = strokes.filter((s) => s !== source);
  if (state.cut.active === source.id) state.cut.active = target.id;
  mergeTraces([target, source], target);
  status(`Merged ${source.id} into ${target.id}.`);
  render();
}

function splitStroke(id) {
  const index = state.cut.strokes.findIndex((s) => s.id === id);
  if (index < 0) return;
  const stroke = state.cut.strokes[index];
  const parts = stroke.parts.length > 1 ? stroke.parts
    : stroke.parts[0].kind === "path" && !stroke.parts[0].cuts?.length
      ? splitSubpaths(stroke.d)?.map(d => ({ kind: "path", d })) : null;
  if (!parts) {
    status("Use Split by drawing to separate part of a continuous stroke.", true);
    return;
  }
  snapshotCut();
  const pieces = parts.map((part, k) => ({
    id: `${id}-${k + 1}`,
    d: part.kind === "region" ? polygonD(part.points) : part.d,
    parts: [part],
    pen: partPen(part),
    clips: stroke.clips,
    sources: stroke.sources,
  }));
  state.cut.strokes.splice(index, 1, ...pieces);
  state.cut.selected = [];
  if (state.cut.active === id) state.cut.active = pieces[0].id;
  // Keep every new piece at the source's position instead of appending it.
  state.order.traces = state.order.traces.flatMap((trace) =>
    trace.stroke === id
      ? pieces.map((piece, k) => ({ ...trace, stroke: piece.id,
                                    points: clone(piece.pen || trace.points),
                                    reversed: k ? false : trace.reversed }))
      : [trace]);
  reconcileCuts([id], pieces);
  status(`Split ${id} into ${pieces.length} strokes.`);
  render();
}

/* ---------------------------------------------------------------- order */

async function inferDrawings(button) {
  const current = state.current;
  const drawing = state.mode === "draw";
  const draft = state.draw;
  const traces = drawing ? draft.traces : state.order.traces;
  const edits = () => JSON.stringify([state.cut.strokes, state.order.traces]);
  const before = edits();
  const pens = traces.map(t => t.points);
  const request = new AbortController();
  if (drawing) draft.pending = request;
  button.disabled = true;
  if (drawing) button.textContent = "Inferring…";
  status(`Fitting ${pens.length} strokes…`);
  try {
    const result = await api(`/api/infer/${current.unicode}`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pens }), signal: request.signal,
    });
    if (request.signal.aborted || state.current !== current || !button.isConnected || before !== edits()) return;
    snapshotCut();
    state.order.guides = null;
    state.cut.strokes = result.strokes.map(normalizeStroke);
    state.cut.selected = [];
    state.cut.move = state.cut.split = false;
    state.cut.traces = [];
    state.order.history = [];
    state.order.traces = pens.map((points, i) => ({
      points, stroke: result.strokes[i].id, reversed: false,
    }));
    state.preview = drawing;
    state.mode = drawing ? "animate" : "cut";
    render();
    status(`Fitted ${pens.length} strokes. Check the result before saving.`
      + (result.warning ? ` Check strokes ${result.warning} closely.` : ""));
  } catch (error) {
    if (!request.signal.aborted && state.current === current && button.isConnected) status(error.message, true);
  } finally {
    if (drawing && draft.pending === request) {
      draft.pending = null;
      if (state.current === current) {
        button.textContent = "Infer strokes";
        button.disabled = !draft.traces.length;
      }
    } else if (!drawing) button.disabled = false;
  }
}

function renderOrder(drawing) {
  const svg = element("svg", { viewBox: state.current.viewBox, class: drawing ? "draw" : "order" });
  const glyph = glyphClip(svg, "order");
  const strokes = drawing ? state.cut.original : state.cut.strokes;
  strokes.forEach((stroke, index) => {
    const parts = strokeParts(stroke);
    const region = parts.some((part) => part.kind === "region");
    const group = element("g", {
      ...(region ? { "clip-path": glyph } : {}),
      ...maskAttributes(svg, stroke, index, "order", state.current.viewBox),
    });
    parts.forEach((part, k) => group.append(partShape(svg, part, `order-${index}-${k}`, glyph,
      { class: "guide-path", "data-id": stroke.id })));
    svg.append(group);
  });
  const traceGroup = element("g");
  const draft = drawing ? state.draw : state.order;
  draft.traces.forEach((trace, index) => {
    traceGroup.append(element("polyline", {
      points: trace.points.map((p) => p.join(",")).join(" "),
      class: "trace-line",
      stroke: color(index),
    }));
    if (trace.points.length) {
      traceGroup.append(element("text", {
        x: trace.points[0][0], y: trace.points[0][1] - 4,
        class: "trace-label", fill: color(index),
      }, String(index + 1)));
    }
  });
  svg.append(traceGroup);
  const live = element("polyline", { class: "trace-line", stroke: "#172f31" });
  svg.append(live);
  let points = null;
  const point = (event) => {
    const p = svg.createSVGPoint();
    p.x = event.clientX;
    p.y = event.clientY;
    const q = p.matrixTransform(svg.getScreenCTM().inverse());
    return [Math.round(q.x * 10) / 10, Math.round(q.y * 10) / 10];
  };
  svg.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || !event.isPrimary || draft.pending) return;
    event.preventDefault();
    svg.setPointerCapture(event.pointerId);
    points = [point(event)];
    live.setAttribute("points", points.join(" "));
  });
  svg.addEventListener("pointermove", (event) => {
    if (!points || !event.isPrimary) return;
    const last = points[points.length - 1];
    const next = point(event);
    if (distance(last, next) >= 2) {
      points.push(next);
      live.setAttribute("points", points.map((p) => p.join(",")).join(" "));
    }
  });
  const finish = (event) => {
    if (!points || !event.isPrimary) return;
    const end = point(event);
    if (distance(points.at(-1), end) >= 2) points.push(end);
    if (points.length >= 2) {
      if (drawing) {
        draft.history.push(draft.traces);
        draft.traces = [...draft.traces, { points }];
        points = null;
        status("Draw the next stroke or infer when finished.");
        render();
        return;
      }
      state.applied = null;
      snapshotOrder();
      state.order.guides = null;
      const strokeId = matchStroke(points, svg);
      const stroke = state.cut.strokes.find((s) => s.id === strokeId);
      state.order.traces.push({ points, stroke: strokeId,
                                reversed: traceReversed(points, stroke) });
      const plan = tracePlan();
      const last = state.order.traces.at(-1);
      let note = `Trace ${state.order.traces.length} recorded${last.stroke ? " on " + last.stroke : ""}.`;
      if (last.reversed) note += " Direction reversed.";
      if (plan.conflicts.length) note += ` Conflicting directions: ${plan.conflicts.join(", ")}.`;
      if (plan.duplicates.length) note += ` Repeated stroke: ${plan.duplicates.map(([id]) => id).join(", ")}; split it in cutting mode if needed.`;
      if (plan.unmatched) note += ` ${plan.unmatched} trace(s) matched no stroke.`;
      if (plan.traced < state.cut.strokes.length) note += ` ${state.cut.strokes.length-plan.traced} untraced stroke(s) kept in place.`;
      status(note);
      render();
    }
    points = null;
  };
  svg.addEventListener("pointerup", finish);
  svg.addEventListener("pointercancel", () => {
    points = null;
    live.removeAttribute("points");
  });
  if (drawing) {
    $("#stage").append(svg);
    $("#hint").textContent = "Draw one line per stroke in writing order. Follow the centre of the grey strokes, then select Infer strokes to preview the animation.";
    return;
  }
  const summary = document.createElement("div");
  summary.className = "trace-summary";
  state.order.traces.forEach((trace, index) => {
    const chip = document.createElement("span");
    chip.className = "trace-chip";
    chip.style.setProperty("--c", color(index));
    chip.textContent = `${index + 1} → ${trace.stroke || "?"}${trace.reversed ? " ↺" : ""}`;
    chip.title = "Click to reverse this stroke";
    chip.addEventListener("click", () => {
      state.applied = null;
      snapshotOrder();
      trace.reversed = !trace.reversed;
      render();
    });
    summary.append(chip);
  });
  const plan = tracePlan();
  const notes = [];
  if (plan.duplicates.length) notes.push(`Repeated: ${plan.duplicates.map(([id, n]) => `${id} ×${n}`).join(", ")}.`);
  if (plan.unmatched) notes.push(`${plan.unmatched} trace(s) matched no stroke.`);
  if (plan.traced < state.cut.strokes.length) notes.push(`${state.cut.strokes.length-plan.traced} untraced stroke(s) keep their place.`);
  if (notes.length) {
    const note = document.createElement("p");
    note.className = "muted";
    note.textContent = notes.join(" ");
    summary.append(note);
  }
  const infer = document.createElement("button");
  infer.textContent = `Infer cuts from ${state.order.traces.length} traces`;
  infer.disabled = !state.order.traces.length;
  infer.addEventListener("click", () => inferDrawings(infer));
  $("#stage").append(svg, infer, summary);
  $("#hint").textContent = "Trace every stroke in writing order before inferring cuts. Inference replaces all cuts using one stroke per drawing, in the direction drawn.";
}

function traceReversed(points, stroke) {
  if (!stroke?.pen || stroke.pen.length < 2) return false;
  const first = points[0];
  const last = points[points.length - 1];
  const start = stroke.pen[0];
  const end = stroke.pen[stroke.pen.length - 1];
  return distance(first, end)+distance(last, start) <
         distance(first, start)+distance(last, end);
}

function matchStroke(points, svg) {
  const paths = [...svg.querySelectorAll(".guide-path")];
  let best = null;
  let bestCount = 0;
  for (const stroke of state.cut.strokes) {
    const hit = strokeHit(stroke);
    const count = points.filter(([x, y]) => hit(x, y)).length;
    if (count > bestCount) { best = stroke.id; bestCount = count; }
  }
  if (best && bestCount >= Math.max(1, points.length * .3)) return best;
  // Thin or clipped strokes can defeat the fill test. Fall back to the
  // nearest rendered outline when the trace is clearly on one stroke.
  let nearest = null;
  let nearestDistance = Infinity;
  for (const path of paths) {
    const length = path.getTotalLength();
    const step = Math.max(1, length / 80);
    for (let along = 0; along <= length; along += step) {
      const p = path.getPointAtLength(along);
      for (const [x, y] of points) {
        const d = Math.hypot(p.x-x, p.y-y);
        if (d < nearestDistance) { nearestDistance = d; nearest = path; }
      }
    }
  }
  const [, , width, height] = state.current.viewBox.split(" ").map(Number);
  return nearest && nearestDistance <= Math.max(width, height)/1024*20 ? nearest.dataset.id : null;
}

/* ------------------------------------------------------------ undo/save */

function snapshotOrder() {
  state.order.history.push({ traces: clone(state.order.traces), guides: state.order.guides });
}

function undo() {
  if (state.mode === "draw") {
    state.draw.pending?.abort();
    state.draw.traces = state.draw.history.pop() || [];
    status("Undid the last drawing change.");
    render();
    return;
  }
  state.applied = null;
  const preview = state.mode === "animate" && state.preview;
  if ((state.mode === "cut" || preview) && state.cut.history.length) {
    state.preview = false;
    if (preview) state.mode = "draw";
    const snapshot = state.cut.history.pop();
    state.cut.strokes = snapshot.strokes;
    state.order.traces = snapshot.traces;
    state.order.guides = snapshot.guides;
    state.cut.traces = snapshot.drawings;
    if (snapshot.orderHistory) state.order.history = snapshot.orderHistory;
    state.cut.selected = [];
    state.cut.move = state.cut.split = false;
    state.cut.wrong = snapshot.wrong || [];
    status("Undid the last cutting change.");
  } else if (state.mode === "order" && state.order.history.length) {
    Object.assign(state.order, state.order.history.pop());
    status("Undid the last trace.");
  }
  render();
}

function clearChanges() {
  if (state.mode === "draw") {
    state.draw.pending?.abort();
    if (state.draw.traces.length) state.draw.history.push(state.draw.traces);
    state.draw.traces = [];
    status("Cleared the drawing.");
    render();
    return;
  }
  state.applied = null;
  if (state.mode === "cut") {
    snapshotCut();
    if (state.cut.strokes.some(s => /^t\d+/.test(s.id))) {
      state.order.guides = null;
      state.order.history = [];
      state.order.traces = [];
    }
    state.cut.strokes = clone(state.cut.original);
    state.cut.traces = [];
    state.cut.wrong = [];
    state.cut.selected = [];
    state.cut.move = false;
    state.cut.split = false;
    status("Cleared all cutting changes and drawings (undo restores them).");
  } else if (state.mode === "order") {
    snapshotOrder();
    state.order.guides = null;
    state.order.traces = [];
    status("Cleared all traces (undo restores them).");
  }
  render();
}

function updateFlag() {
  const button = $("#flag");
  button.setAttribute("aria-pressed", String(state.flag.flagged));
  button.textContent = state.flag.flagged ? "Flagged as wrong" : "Flag as wrong";
  $("#corrected").setAttribute("aria-pressed", String(state.flag.corrected && !state.flag.needs_improvement));
  $("#improve").setAttribute("aria-pressed", String(state.flag.needs_improvement));
  const note = $("#flag-note");
  note.hidden = !(state.flag.flagged || state.flag.corrected);
  note.value = state.flag.note;
}

async function saveReview() {
  if (!state.current) return;
  const current = state.current;
  const changed = JSON.stringify(state.cut.strokes) !== JSON.stringify(state.cut.original);
  const payload = {
    character: state.current.character,
    unicode: state.current.unicode,
    cut: changed || state.cut.traces.length || (state.cut.wrong || []).length ? {
      strokes: state.cut.strokes.map(({ id, d, pen, sources, parts, clips }) =>
        ({ id, d, pen, sources, parts, clips })),
      original: current.review?.cut?.original || state.cut.original.map(({ id, d }) => ({ id, d })),
      traces: state.cut.traces,
      wrong: state.cut.wrong,
    } : null,
    order: state.order.traces.length ? {
      traces: state.order.traces,
      guides: state.order.guides,
      sequence: tracePlan().sequence,
      reverse: [...tracePlan().reverse],
    } : null,
    flagged: state.flag.flagged,
    corrected: state.flag.corrected,
    needs_improvement: state.flag.needs_improvement,
    flag_note: state.flag.note,
    scores: state.current.scores,
  };
  try {
    const result = await api(`/api/review/${state.current.unicode}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (state.current !== current) return false;
    state.current.review = result.review;
    state.preview = false;
    if (state.mode === "animate") {
      $("#preview-controls").hidden = true;
      $("#save").hidden = false;
      $("#undo").disabled = true;
    }
    $("#delete").hidden = false;
    const row = state.characters.find((r) => r.unicode === state.current.unicode);
    if (row) Object.assign(row, { reviewed: true, flagged: payload.flagged, corrected: payload.corrected,
                                 needs_improvement: payload.needs_improvement });
    filterList(Math.max(PAGE, state.shown));
    status(`Saved to ${result.saved}.`);
    return true;
  } catch (error) {
    status(error.message, true);
    return false;
  }
}

async function deleteReview() {
  if (!state.current?.review) return;
  try {
    await api(`/api/review/${state.current.unicode}`, { method: "DELETE" });
    state.current.review = null;
    $("#delete").hidden = true;
    const row = state.characters.find((r) => r.unicode === state.current.unicode);
    if (row) Object.assign(row, { reviewed: false, flagged: false, corrected: false, needs_improvement: false });
    filterList(Math.max(PAGE, state.shown));
    status("Deleted the saved review. The editor still shows its current state.");
  } catch (error) {
    status(error.message, true);
  }
}

/* -------------------------------------------------------------- wiring */

document.querySelectorAll(".tabs button").forEach((button) => {
  button.addEventListener("click", () => {
    state.draw.pending?.abort();
    state.mode = button.dataset.mode;
    syncFragment(true);
    render();
  });
});
$("#infer").addEventListener("click", () => inferDrawings($("#infer")));
function setReviewState(kind) {
  state.flag.corrected = kind === "corrected" || kind === "improve";
  state.flag.needs_improvement = kind === "improve";
  state.flag.flagged = kind === "flag";
  updateFlag();
  return saveReview();
}
$("#accept").addEventListener("click", () => setReviewState("corrected"));
$("#adjust").addEventListener("click", () => { state.mode = "cut"; render(); });
$("#redraw").addEventListener("click", () => { state.mode = "draw"; render(); });
document.querySelectorAll(".speed").forEach((button) => {
  button.addEventListener("click", () => {
    state.speed = Number(button.dataset.speed);
    document.querySelectorAll(".speed").forEach((b) => b.classList.toggle("selected", b === button));
    if (state.mode === "animate") render();
  });
});
$("#replay").addEventListener("click", () => render());
$("#undo").addEventListener("click", undo);
$("#clear").addEventListener("click", clearChanges);
$("#delete").addEventListener("click", deleteReview);
$("#save").addEventListener("click", async () => {
  if (!state.current) return;
  const current = state.current;
  const edits = () => JSON.stringify([state.cut.strokes, state.order.traces, state.flag]);
  const submitted = edits();
  $("#save").disabled = true;
  try {
    // Apply reads saved reviews, so persist the editor state first.
    if (!(await saveReview())) return;
    if (!current.review.cut && !current.review.order && !state.cut.history.length && !state.order.history.length) return;
    status("Applying correction…");
    const result = await api(`/api/apply/${current.unicode}`, { method: "POST" });
    if (current !== state.current) return;
    if (submitted !== edits()) return status("Edits changed while fitting. Please save again.");
    state.applied = result;
    state.mode = "animate";
    render();
    status(result.path ? `Applied ${result.path}.` : "Flagged review: preview only. No SVG replaced.");
  } catch (error) {
    if (current === state.current) status(error.message, true);
  } finally {
    $("#save").disabled = false;
  }
});
for (const kind of ["flag", "corrected", "improve"]) {
  const button = $(`#${kind}`);
  button.addEventListener("click", () => setReviewState(button.getAttribute("aria-pressed") === "true" ? null : kind));
}

let advancing = false;
const arrowSteps = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 };
document.addEventListener("keydown", async event => {
  const save = event.code === "Space" && state.mode === "animate";
  const step = save ? 1 : arrowSteps[event.key];
  if (!step || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
      event.isComposing || event.target.isContentEditable || event.target.closest("input, textarea, select") ||
      !state.current) return;
  event.preventDefault();
  if (advancing || (save && event.repeat) || restoring || $("#save").disabled) return;
  advancing = true;
  try {
    const request = selection;
    const index = state.filtered.findIndex(row => row.unicode === state.current.unicode);
    const next = index < 0 ? null : state.filtered[index+step];
    if (save) {
      const saved = await (state.preview ? setReviewState("corrected") : saveReview());
      if (!saved || selection !== request || state.mode !== "animate") return;
      if (!next) return status("Saved. No next character in this list.");
    }
    if (!next) return;
    if (index+step >= state.shown) state.shown += PAGE;
    await select(next.unicode);
    $("#list button.active")?.scrollIntoView({ block: "nearest" });
  } finally {
    advancing = false;
  }
});
$("#flag-note")?.addEventListener("input", (event) => { state.flag.note = event.target.value; });
$("#search").addEventListener("input", () => filterList());
for (const id of ["sort", ...filters]) {
  $(`#${id}`).addEventListener("change", () => filterList());
}

loadCharacters().catch((error) => { $("#font").textContent = error.message; });
