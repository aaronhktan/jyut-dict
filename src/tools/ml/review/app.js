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
  flag: { flagged: false, note: "" },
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

async function loadCharacters() {
  const data = await api("/api/characters");
  state.meta = { typeface: data.typeface, variant: data.variant };
  state.characters = data.characters;
  $("#font").textContent = `${data.typeface} · ${data.variant} · ${data.characters.length.toLocaleString()} characters`;
  filterList();
}

function filterList() {
  const query = $("#search").value.trim().toUpperCase();
  const flagged = $("#flagged").checked;
  const reviewed = $("#reviewed").checked;
  const sort = $("#sort").value;
  let rows = state.characters.filter((row) =>
    (!query || query.includes(row.character) || row.unicode.includes(query)) &&
    (!flagged || row.flags) && (!reviewed || row.reviewed));
  const numeric = { continuity: 1, reference: -1, mincho: -1 }[sort];
  if (sort === "strokes-desc") rows.sort((a, b) => Number(b.strokes) - Number(a.strokes) || a.unicode.localeCompare(b.unicode));
  else if (numeric) rows.sort((a, b) => {
    const x = parseFloat(a[sort === "continuity" ? "continuity" : sort === "reference" ? "reference_iou" : "mincho_iou"]);
    const y = parseFloat(b[sort === "continuity" ? "continuity" : sort === "reference" ? "reference_iou" : "mincho_iou"]);
    return (isNaN(x) - isNaN(y)) || (isNaN(x) ? 0 : numeric * (x - y)) || a.unicode.localeCompare(b.unicode);
  });
  state.filtered = rows;
  state.shown = PAGE;
  renderList();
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
    dot.className = `dot${row.flagged ? " flag" : ""}`;
    dot.textContent = row.flagged ? "⚑" : row.reviewed ? "●" : "";
    button.append(dot);
    button.addEventListener("click", () => select(row.unicode));
    item.append(button);
    list.append(item);
  }
  if (state.shown < state.filtered.length) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.textContent = `Show ${Math.min(PAGE, state.filtered.length - state.shown)} more…`;
    button.addEventListener("click", () => { state.shown += PAGE; renderList(); });
    item.append(button);
    list.append(item);
  }
}

/* -------------------------------------------------------------- select */

async function select(unicode) {
  try {
    status("Loading…");
    const data = await api(`/api/character/${unicode}`);
    state.current = data;
    const review = data.review || {};
    const original = clone(data.strokes).map(normalizeStroke);
    state.cut = {
      original,
      strokes: (review.cut && review.cut.strokes && review.cut.strokes.length
        ? clone(review.cut.strokes) : clone(original)).map(normalizeStroke),
      history: [],
      tool: "select",
    };
    state.order = { traces: review.order && review.order.traces ? clone(review.order.traces) : [], history: [] };
    state.flag = { flagged: Boolean(review.flagged), note: review.flag_note || "" };
    updateFlag();
    $("#view").hidden = false;
    $("#empty").hidden = true;
    $("#delete").hidden = !data.review;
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
    render();
    renderList();
  } catch (error) {
    status(error.message, true);
  }
}

/* --------------------------------------------------------------- modes */

function tracePlan() {
  const strokes = state.cut.strokes;
  const index = new Map(strokes.map((stroke, i) => [stroke.id, i]));
  const counts = new Map();
  const traced = [];
  const reverse = new Set();
  const directions = new Map();
  for (const trace of state.order.traces) {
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
    unmatched: state.order.traces.filter((t) => !t.stroke || !index.has(t.stroke)).length,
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
  const stage = $("#stage");
  stage.replaceChildren();
  $("#speed-controls").hidden = state.mode !== "animate";
  document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.mode === state.mode)));
  $("#undo").disabled = !(state.mode === "cut" ? state.cut.history : state.mode === "order" ? state.order.history : []).length;
  $("#clear").disabled = state.mode === "animate";
  if (state.mode === "animate") renderAnimation();
  if (state.mode === "cut") renderCut();
  if (state.mode === "order") renderOrder();
}

/* ------------------------------------------------------------ animation */

const ANIMATION_STYLE = `
@keyframes draw{from{visibility:visible;stroke-dashoffset:var(--offset)}90%,100%{visibility:visible;stroke-dashoffset:0}}
@keyframes pending{from,to{opacity:0}}
.completed{animation-name:pending}
.brush{fill:none;stroke:var(--brush);stroke-linecap:round;stroke-linejoin:round;visibility:hidden;animation-name:draw;animation-timing-function:linear}
`;

function renderAnimation() {
  const svg = element("svg", { viewBox: state.current.viewBox });
  const style = document.createElementNS(SVGNS, "style");
  style.textContent = ANIMATION_STYLE;
  svg.append(style);
  const [width, height] = state.current.viewBox.split(" ").slice(2).map(Number);
  const unit = Math.max(width, height) / 1024;
  const strokes = orderedStrokes();
  const defs = element("defs");
  const grey = element("g", { fill: "#d4dcd8" });
  const ink = element("g", { fill: "black" });
  const brushes = element("g");
  let start = 180;
  strokes.forEach((stroke, index) => {
    const pen = penFor(stroke, state.current.viewBox);
    const length = polylineLength(pen);
    const duration = Math.round((225 + length * 0.82 / unit) / state.speed);
    const radius = 72 * unit;
    const offset = Math.ceil(length + radius + 8 * unit);
    const id = `s${index + 1}`;
    const outline = element("g", { id, class: "outline" });
    for (const part of strokeParts(stroke)) {
      outline.append(element("path", { d: part.kind === "region" ? polygonD(part.points) : part.d }));
    }
    grey.append(outline);
    ink.append(element("use", { href: `#${id}`, class: "completed", style: `animation-duration:${start + duration}ms` }));
    const clip = element("clipPath", { id: `c${index + 1}` }, element("use", { href: `#${id}` }));
    defs.append(clip);
    brushes.append(element("polyline", {
      points: pen.map((p) => p.join(",")).join(" "),
      class: "brush",
      "clip-path": `url(#c${index + 1})`,
      "stroke-width": 2 * radius,
      "stroke-dasharray": offset,
      style: `--offset:${offset};--brush:${color(index)};animation-duration:${duration}ms;animation-delay:${start}ms`,
    }));
    start += duration + 150 / state.speed;
  });
  svg.append(defs, grey, ink, brushes);
  $("#stage").append(svg);
  $("#hint").textContent = `${strokes.length} strokes. The colour follows the current stroke order.`;
}

/* ------------------------------------------------------------------ cut */

let regionCounter = 0;

function strokeParts(stroke) {
  return stroke.parts && stroke.parts.length ? stroke.parts : [{ kind: "path", d: stroke.d }];
}

function polygonD(points) {
  return points.map((p, i) => `${i ? "L" : "M"}${p[0]} ${p[1]}`).join(" ")+" Z";
}

function rasterOverlaps(points, strokes, viewBox) {
  // Approximate areas on a 192² grid. Exact Boolean work happens in apply.py.
  const [, , width, height] = viewBox.split(" ").map(Number);
  const n = 192;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = n;
  const ctx = canvas.getContext("2d");
  const region = new Path2D(polygonD(points));
  const paths = strokes.map((stroke) => new Path2D(stroke.d));
  const regionMask = new Uint8Array(n*n);
  const masks = strokes.map(() => new Uint8Array(n*n));
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) {
      const px = (x+.5)*width/n, py = (y+.5)*height/n, i = y*n+x;
      if (ctx.isPointInPath(region, px, py)) regionMask[i] = 1;
      paths.forEach((path, k) => { if (ctx.isPointInPath(path, px, py)) masks[k][i] = 1; });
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

function renderCut() {
  const tools = document.createElement("div");
  tools.className = "cut-tools";
  for (const [tool, label] of [["select", "Select / merge"], ["draw", "Draw outline"]]) {
    const button = document.createElement("button");
    button.textContent = label;
    button.className = state.cut.tool === tool ? "selected" : "";
    button.addEventListener("click", () => { state.cut.tool = tool; render(); });
    tools.append(button);
  }
  const svg = element("svg", { viewBox: state.current.viewBox,
                               class: `cut ${state.cut.tool === "draw" ? "drawing" : ""}` });
  const glyph = glyphClip(svg, "cut");
  state.cut.strokes.forEach((stroke, index) => {
    const parts = strokeParts(stroke);
    const region = parts.some((part) => part.kind === "region");
    const group = element("g", {
      class: `cut-path${region ? " region-path" : ""}`,
      "data-id": stroke.id,
      fill: color(index),
      "fill-opacity": region ? ".22" : ".38",
      stroke: color(index),
      "stroke-width": region ? "2" : "1.3",
      ...(region ? { "clip-path": glyph } : {}),
      ...maskAttributes(svg, stroke, index, "cut", state.current.viewBox),
    });
    // Separate children keep opposite windings from cancelling each other.
    for (const part of parts) {
      group.append(element("path", {
        d: part.kind === "region" ? polygonD(part.points) : part.d,
        "stroke-dasharray": part.kind === "region" ? "5 3" : null,
      }));
    }
    group.addEventListener("pointerdown", (event) => {
      if (state.cut.tool === "select") startDrag(event, stroke, group);
    });
    svg.append(group);
  });
  if (state.cut.tool === "draw") drawRegions(svg);
  const zone = document.createElement("div");
  zone.className = "split-zone";
  zone.id = "split-zone";
  zone.textContent = "Drop a stroke here to split its separate outlines";
  $("#stage").append(tools, svg, zone);
  $("#hint").textContent = state.cut.tool === "draw"
    ? "Draw a closed outline around the stroke you want. Overlapping ink is reassigned to the new stroke when applied."
    : "Drag one stroke onto another to merge them, or onto the dashed box to split it. Every edit is undoable.";
}

function drawRegions(svg) {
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
    if (points.length >= 3) {
      snapshotCut();
      const polygon = polygonD(points);
      const xs = points.map((p) => p[0]);
      const ys = points.map((p) => p[1]);
      const pen = [[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]];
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
        for (const trace of state.order.traces) {
          if (merged.has(trace.stroke)) trace.stroke = target.id;
        }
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
  // Keep traces with the strokes so undo also reverses id remapping.
  state.cut.history.push({ strokes: clone(state.cut.strokes), traces: clone(state.order.traces) });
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
  for (const trace of state.order.traces) if (trace.stroke === source.id) trace.stroke = target.id;
  status(`Merged ${source.id} into ${target.id}.`);
  render();
}

function splitStroke(id) {
  const index = state.cut.strokes.findIndex((s) => s.id === id);
  if (index < 0) return;
  const stroke = state.cut.strokes[index];
  if (stroke.parts.some((part) => part.kind === "region")) {
    status("A drawn outline is already one stroke; split its source outline instead.", true);
    return;
  }
  const parts = splitSubpaths(stroke.d);
  if (!parts) {
    status("This stroke is a single outline, so it cannot be split here.", true);
    return;
  }
  snapshotCut();
  const probe = element("path", { d: stroke.d });
  $("#stage").querySelector("svg")?.append(probe);
  const box = probe.getBBox();
  probe.remove();
  const pieces = parts.map((d, k) => ({
    id: `${id}-${k + 1}`,
    d,
    parts: [{ kind: "path", d }],
    pen: k === 0 && stroke.pen ? stroke.pen : [[box.x + box.width * .2, box.y + box.height * .2],
                                              [box.x + box.width * .8, box.y + box.height * .8]],
    sources: stroke.sources,
  }));
  state.cut.strokes.splice(index, 1, ...pieces);
  for (const trace of state.order.traces) if (trace.stroke === id) trace.stroke = pieces[0].id;
  status(`Split ${id} into ${pieces.length} strokes.`);
  render();
}

/* ---------------------------------------------------------------- order */

function renderOrder() {
  const svg = element("svg", { viewBox: state.current.viewBox, class: "order" });
  const glyph = glyphClip(svg, "order");
  state.cut.strokes.forEach((stroke, index) => {
    const parts = strokeParts(stroke);
    const region = parts.some((part) => part.kind === "region");
    const group = element("g", {
      ...(region ? { "clip-path": glyph } : {}),
      ...maskAttributes(svg, stroke, index, "order", state.current.viewBox),
    });
    for (const part of parts) {
      group.append(element("path", {
        d: part.kind === "region" ? polygonD(part.points) : part.d,
        class: "guide-path", "data-id": stroke.id,
      }));
    }
    svg.append(group);
  });
  const traceGroup = element("g");
  state.order.traces.forEach((trace, index) => {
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
    if (event.button !== 0) return;
    event.preventDefault();
    svg.setPointerCapture(event.pointerId);
    points = [point(event)];
    live.setAttribute("points", points.join(" "));
  });
  svg.addEventListener("pointermove", (event) => {
    if (!points) return;
    const last = points[points.length - 1];
    const next = point(event);
    if (distance(last, next) >= 2) {
      points.push(next);
      live.setAttribute("points", points.map((p) => p.join(",")).join(" "));
    }
  });
  const finish = () => {
    if (!points) return;
    if (points.length >= 2) {
      state.order.history.push(clone(state.order.traces));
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
  svg.addEventListener("pointercancel", finish);
  const summary = document.createElement("div");
  summary.className = "trace-summary";
  state.order.traces.forEach((trace, index) => {
    const chip = document.createElement("span");
    chip.className = "trace-chip";
    chip.style.setProperty("--c", color(index));
    chip.textContent = `${index + 1} → ${trace.stroke || "?"}${trace.reversed ? " ↺" : ""}`;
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
  $("#stage").append(svg, summary);
  $("#hint").textContent = "Trace each stroke in writing order. Each trace is numbered and matched to the stroke it covers.";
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
  for (const path of paths) {
    let count = 0;
    for (const [x, y] of points) {
      try { if (path.isPointInFill(new DOMPoint(x, y))) count++; } catch { /* ignore */ }
    }
    if (count > bestCount) { best = path; bestCount = count; }
  }
  if (best && bestCount >= Math.max(1, points.length * .3)) return best.dataset.id;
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

function undo() {
  if (state.mode === "cut" && state.cut.history.length) {
    const snapshot = state.cut.history.pop();
    state.cut.strokes = snapshot.strokes;
    state.order.traces = snapshot.traces;
    status("Undid the last cutting change.");
  } else if (state.mode === "order" && state.order.history.length) {
    state.order.traces = state.order.history.pop();
    status("Undid the last trace.");
  }
  render();
}

function clearChanges() {
  if (state.mode === "cut") {
    snapshotCut();
    state.cut.strokes = clone(state.cut.original);
    for (const trace of state.order.traces) trace.stroke = null;
    status("Cleared all cutting changes (undo restores them).");
  } else if (state.mode === "order") {
    state.order.history.push(clone(state.order.traces));
    state.order.traces = [];
    status("Cleared all traces (undo restores them).");
  }
  render();
}

function updateFlag() {
  const button = $("#flag");
  button.setAttribute("aria-pressed", String(state.flag.flagged));
  button.textContent = state.flag.flagged ? "Flagged as wrong" : "Flag as wrong";
  const note = $("#flag-note");
  note.hidden = !state.flag.flagged;
  note.value = state.flag.note;
}

async function saveReview() {
  if (!state.current) return;
  const changed = JSON.stringify(state.cut.strokes.map((s) => s.d)) !==
                  JSON.stringify(state.cut.original.map((s) => s.d));
  const payload = {
    character: state.current.character,
    unicode: state.current.unicode,
    cut: changed ? {
      strokes: state.cut.strokes.map(({ id, d, pen, sources, parts, clips }) =>
        ({ id, d, pen, sources, parts, clips })),
      original: state.cut.original.map(({ id, d }) => ({ id, d })),
    } : null,
    order: state.order.traces.length ? {
      traces: state.order.traces,
      sequence: tracePlan().sequence,
      reverse: [...tracePlan().reverse],
    } : null,
    flagged: state.flag.flagged,
    flag_note: state.flag.note,
    scores: state.current.scores,
  };
  try {
    const result = await api(`/api/review/${state.current.unicode}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    state.current.review = result.review;
    $("#delete").hidden = false;
    const row = state.characters.find((r) => r.unicode === state.current.unicode);
    if (row) { row.reviewed = true; row.flagged = state.flag.flagged; }
    renderList();
    status(`Saved to ${result.saved}.`);
  } catch (error) {
    status(error.message, true);
  }
}

async function deleteReview() {
  if (!state.current?.review) return;
  try {
    await api(`/api/review/${state.current.unicode}`, { method: "DELETE" });
    state.current.review = null;
    $("#delete").hidden = true;
    const row = state.characters.find((r) => r.unicode === state.current.unicode);
    if (row) { row.reviewed = false; row.flagged = false; }
    renderList();
    status("Deleted the saved review. The editor still shows its current state.");
  } catch (error) {
    status(error.message, true);
  }
}

/* -------------------------------------------------------------- wiring */

document.querySelectorAll(".tabs button").forEach((button) => {
  button.addEventListener("click", () => { state.mode = button.dataset.mode; render(); });
});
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
$("#save").addEventListener("click", saveReview);
$("#delete").addEventListener("click", deleteReview);
$("#flag").addEventListener("click", () => {
  state.flag.flagged = !state.flag.flagged;
  updateFlag();
  status(state.flag.flagged
    ? "Marked incomplete or wrong. Apply skips flagged reviews unless --include-flagged is used."
    : "Flag removed.");
});
$("#flag-note").addEventListener("input", (event) => { state.flag.note = event.target.value; });
$("#search").addEventListener("input", filterList);
$("#sort").addEventListener("change", filterList);
$("#flagged").addEventListener("change", filterList);
$("#reviewed").addEventListener("change", filterList);

loadCharacters().catch((error) => { $("#font").textContent = error.message; });
