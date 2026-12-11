// Page wiring: page tabs (Image viewer / Noise ceiling / Distributions / Paradigm), participant / ranking / region set / view
// controls, the region selector and how regions are drawn (outline / none / fill), the value map (the response to one image
// in the Image viewer, the noise ceiling in its own tab; both share the brain panel), the image lane,
// the per-region distributions, the readout, and the Paradigm trials. The Distributions tab shares
// the brain panel too: the regions filled, no value map, the strips in place of the image lane.
import { Viewer } from "./viewer.js";
import { trialsSvg, trialsLegend } from "./schematic.js";
import { rampCss } from "./colormap.js";
import { FLAGS, curvePath, densityLevel, flagDensity, flagShare, formatBeta, levelColors, pretty } from "./ranking.js";

const $ = (sel) => document.querySelector(sel);
const VIEW_LABELS = { volume: "Volume", surface: "Surface", flat: "Flat map" };
const REGION_MODES = { outline: "Outline", none: "None", fill: "Fill" };
const NC_THRESHOLD = 10; // % : the noise ceiling shown by default
const SVG = "http://www.w3.org/2000/svg";
const CELLS = 30; // Distributions: slices of the ranking in the density rows

const state = {
  entry: null, base: "", view: "flat", layer: "rois", rank: "best", roi: "FFA", image: null,
  thresholds: { nc: NC_THRESHOLD, response: null }, negative: false, zoom: true,
  // regions open as outlines over both maps: a filled region would hide the values under it
  // (in the Distributions tab there is no value map: the regions open filled)
  regions: { brain: "outline", nc: "outline", dist: "fill" },
  page: "brain",
};
const entries = new Map(); // id -> Promise<entry.json>
let index = null;
let pictures = {}; // ranked image -> concept picture in data/concepts/, "open:<id>", or null (text card)
let openPics = {}; // open picture id -> {file in data/open/, concept, author, licence, licence_url, source}
// The reviewed picture of a ranked image: its own concept, a stand-in concept, or null.
const pictureOf = (t) => (t.image in pictures ? pictures[t.image] : null);

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else node.setAttribute(k, v);
  }
  node.append(...children);
  return node;
}

function svgEl(tag, attrs = {}) {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
}

function loadEntry(id) {
  if (!entries.has(id)) {
    const p = fetch(`data/${id}/entry.json`).then((r) => {
      if (!r.ok) throw new Error(`data/${id}/entry.json: ${r.status}`);
      return r.json();
    });
    p.catch(() => entries.delete(id));
    entries.set(id, p);
  }
  return entries.get(id);
}

const viewer = new Viewer($("#brain-box"), {
  onPick: ({ roi }) => {
    if (roi) selectRoi(roi.key, { moveTo: false });
  },
  onUnzoom: () => {
    state.zoom = false;
    render();
  },
});
viewer.onReport = ({ roi, t, mm }) => {
  const parts = [];
  parts.push(roi ? `<strong style="color:${roi.color}">${roi.name}</strong> ${roi.full_name}` : "no region under the crosshair");
  const value = currentValue();
  if (!value) {
    $("#readout").innerHTML = parts.join(" · ");
    return;
  }
  const response = value.kind === "response";
  if (Number.isFinite(t)) parts.push(response ? `z = ${t.toFixed(2)}` : `noise ceiling ${t.toFixed(0)}%`);
  else parts.push(response ? "z: n/a (outside the brain mask)" : "noise ceiling: n/a");
  if (mm) parts.push(`(${Math.round(mm.X)}, ${Math.round(mm.Y)}, ${Math.round(mm.Z)}) mm`);
  $("#readout").innerHTML = parts.join(" · ");
};

function currentLayer() {
  return state.entry.layers.find((l) => l.key === state.layer) || null;
}

function currentRanking() {
  const r = state.entry.rankings[state.roi];
  return r ? r[state.rank] : null;
}

const BRAIN_PAGES = ["brain", "nc", "dist"]; // the pages that show the brain panel
const regionsKey = () => (state.page === "nc" || state.page === "dist" ? state.page : "brain");
const regionsMode = () => state.regions[regionsKey()];

// The value map on screen: the noise ceiling in its tab; in the Image viewer the response to the
// chosen image (the noise ceiling only when the region has no ranking, hence no image); none in
// the Distributions tab.
function currentValue() {
  const e = state.entry;
  if (state.page === "dist") return null;
  const map = state.page !== "nc" && state.image && e.responses.maps[state.image];
  if (map) {
    const thr = state.thresholds.response ?? e.responses.floor;
    return { kind: "response", file: map.file, clip: e.responses.clip, floor: e.responses.floor, threshold: thr };
  }
  const nc = e.noise_ceiling;
  return { kind: "nc", file: nc.file, clip: nc.clip, floor: 0, threshold: state.thresholds.nc };
}

function roiInfo(key) {
  return state.entry.layers[0].rois.find((r) => r.key === key);
}

function renderControls() {
  const e = state.entry;
  $("#entry").value = e.id;
  $("#rank").value = state.rank;
  for (const b of $("#view-tabs").children) b.setAttribute("aria-pressed", String(b.dataset.view === state.view));
  for (const b of $("#regions-mode").children) b.setAttribute("aria-pressed", String(b.dataset.mode === regionsMode()));
  $("#layer").replaceChildren(...e.layers.map((l) => [l.key, l.label]).map(([k, label]) => {
    const o = new Option(label, k);
    o.selected = k === state.layer;
    return o;
  }));
  // on the flat map the regions are the hand-drawn ones: the layer set does not apply
  const hand = state.view === "flat" && !!e.views.flat.hand;
  $("#layer").disabled = hand;
  $("#layer").title = hand ? "On the flat map, the regions are the hand-drawn outlines" : "";
  $("#zoom-row").hidden = !(state.view === "flat" && e.views.flat && e.views.flat.zoom);
  $("#zoom").checked = state.zoom;
  renderValue();
  renderRois();
  renderLane();
}

function renderValue() {
  const v = currentValue();
  if (!v) return;
  const response = v.kind === "response";
  $("#value-title").textContent = response ? `Response to ${state.image}` : "Noise ceiling";
  $("#value-about").textContent = response
    ? `GLMsingle response to this image (mean of its ${state.entry.responses.maps[state.image].num_reps} repetitions), smoothed (${state.entry.responses.fwhm_mm} mm FWHM) and z-scored per voxel across images. Values below |z| = ${v.floor}, and clusters of fewer than ${state.entry.responses.min_cluster} voxels above it, are not shown.`
    : "How much of each voxel's response to the images is reproducible across their repetitions (GLMsingle noise ceiling, % of variance).";
  const thr = $("#threshold");
  thr.min = v.floor;
  thr.max = response ? v.clip - 0.1 : Math.max(v.clip - 1, 1);
  thr.step = response ? 0.05 : 1;
  thr.value = v.threshold;
  const fmt = (x) => (response ? Number(x).toFixed(2) : `${Number(x).toFixed(0)}%`);
  $("#threshold-label").textContent = response ? "|z| ≥" : "noise ceiling ≥";
  $("#threshold-value").textContent = fmt(v.threshold);
  $("#negative-row").hidden = !response;
  $("#negative").checked = state.negative;
  const neg = response && state.negative;
  $("#colorbar").style.background = rampCss(neg);
  $("#colorbar-lo").textContent = neg ? `−${v.clip}` : fmt(v.threshold);
  $("#colorbar-hi").textContent = response ? `${v.clip}` : `${v.clip}%`;
}

// The region selector over the images, with one line of facts on the chosen region.
function renderRois() {
  const hand = state.view === "flat" && state.entry.views.flat.hand;
  const layer = hand || currentLayer() || state.entry.layers[0];
  $("#layer-about").textContent = regionsMode() === "none" ? "Regions hidden." : layer.about;
  for (const sel of [$("#roi"), $("#dist-roi")]) {
    sel.replaceChildren(...state.entry.layers[0].rois.map((roi) => {
      const o = new Option(`${roi.name} · ${roi.full_name}`, roi.key);
      o.selected = roi.key === state.roi;
      return o;
    }));
  }
  $("#brain-hint").textContent = state.page === "dist"
    ? "Drag to move · click a region to select its distribution"
    : "Drag to move · click a region to rank its images";
  const roi = roiInfo(state.roi);
  const r = state.entry.rankings[state.roi];
  let n = `${roi.nvox} voxels (2 mm)`;
  if (roi.overlap_lost) n += ` · ${roi.overlap_lost} shared`;
  n += r ? ` · best noise ceiling ${r.best_noise_ceiling.toFixed(0)}%` : " · no ranking released";
  const sw = el("span", { class: "swatch" });
  sw.style.background = roi.color;
  $("#roi-about").replaceChildren(sw, ` ${n}`);
}

// The Image viewer always shows a response: the chosen image if the current ranking lists it,
// else the first (strongest) image of the ranking; none only when the region has no ranking.
function ensureImage() {
  const r = currentRanking();
  const top = r ? r.top.filter((t) => state.entry.responses.maps[t.image]) : [];
  if (!top.some((t) => t.image === state.image)) state.image = top.length ? top[0].image : null;
}

function chips(flags) {
  return el("span", { class: "chips" }, ...flags.map((f) => {
    const def = FLAGS.find((x) => x.key === f);
    const c = el("span", { class: "chip", text: def.label });
    c.style.background = def.color;
    return c;
  }));
}

function renderLane() {
  const roi = roiInfo(state.roi);
  const ranking = currentRanking();
  $("#images-title").textContent = roi ? `Top images · ${roi.name} · ${state.entry.label}` : "Top images";
  $("#no-ranking").hidden = !!ranking;
  $("#images-hint").hidden = !ranking;
  if (!ranking) {
    $("#cards").replaceChildren();
    $("#no-ranking").textContent = `No image ranking was released for ${roi ? roi.name : "this region"} in ${state.entry.label}.`;
    return;
  }
  $("#cards").replaceChildren(...ranking.top.map((t, i) => {
    const pic = pictureOf(t);
    const open = pic && pic.startsWith("open:") ? openPics[pic.slice(5)] : null;
    const standIn = pic && !open && pic !== t.category;
    const shown = open ? open.concept : pic;
    const credit = open ? `${open.author ? `${open.author}, ` : ""}${open.licence}` : "";
    let img;
    if (open) {
      img = el("img", { src: `data/open/${open.file}`, loading: "lazy", class: "open",
        alt: `Openly licensed picture of ${pretty(open.concept)}`,
        title: `Openly licensed picture of ${pretty(open.concept)}${open.concept !== t.category ? `, close to this stimulus` : ""} (${credit}): a copy of, or close to, the stimulus. Credits under the images.` });
    } else if (pic) {
      img = el("img", { src: `data/concepts/${pic}.webp`, loading: "lazy",
        alt: `Public-domain picture of the concept ${pretty(pic)}`,
        title: standIn ? `Stand-in picture (${pretty(pic)}): closer to this stimulus than the ${pretty(t.category)} picture` : `Public-domain picture of the concept ${pretty(pic)}` });
    } else {
      img = textCard(t);
    }
    const note = shown && shown !== t.category ? ` (picture: ${pretty(shown)})` : "";
    const card = el("button", { type: "button", class: "card", "aria-pressed": String(t.image === state.image), title: `Show the brain's response to ${t.image}` },
      img, el("span", { class: "rank", text: `#${i + 1} · concept: ${pretty(t.category)}${note}` }),
      el("span", { class: "name", text: t.image }),
      el("span", { class: "beta", text: `z ${formatBeta(t.beta)}` }), chips(t.flags));
    card.addEventListener("click", () => {
      state.image = t.image;
      render();
    });
    return card;
  }));
  renderCredits(ranking.top);
}

// A text card, for a stimulus with no picture close enough: its concept, and what it shows
// according to the manual annotations (face, body, scene: present or not).
function textCard(t) {
  const rows = FLAGS.map((f) => {
    const on = t.flags.includes(f.key);
    const row = el("span", { class: `tc-row${on ? " on" : ""}` },
      el("span", { class: "tc-dot" }), el("span", { text: on ? f.label : `no ${f.label}` }));
    row.querySelector(".tc-dot").style.background = on ? f.color : "transparent";
    return row;
  });
  const shows = t.flags.length ? `shows ${t.flags.join(", ")}` : "shows no face, body or scene";
  return el("span", { class: "no-picture text-card", role: "img",
      "aria-label": `No picture: ${pretty(t.category)}, the stimulus ${shows}`,
      title: `No openly licensed picture is close enough to this stimulus. The stimulus ${shows} (manual annotations).` },
    el("span", { class: "tc-concept", text: pretty(t.category) }),
    el("span", { class: "tc-sub", text: "the stimulus shows" }), ...rows);
}

// Credits of the openly licensed pictures among the cards: author, licence, source.
function renderCredits(top) {
  const used = [...new Set(top.map(pictureOf).filter((p) => p && p.startsWith("open:")).map((p) => p.slice(5)))]
    .filter((id) => openPics[id]);
  const box = $("#credits");
  if (!used.length) {
    box.replaceChildren();
    box.hidden = true;
    return;
  }
  box.hidden = false;
  const items = used.map((id) => {
    const m = openPics[id];
    return el("li", {}, el("b", { text: pretty(m.concept) }), ` · ${m.author || "author not given"} · `,
      el("a", { href: m.licence_url, target: "_blank", rel: "noopener", text: m.licence }), " · ",
      el("a", { href: m.source, target: "_blank", rel: "noopener", text: "source" }));
  });
  box.replaceChildren(el("span", { class: "credits-title", text: "Picture credits" }), el("ul", {}, ...items));
}

// Fig. 5 of the paper: the response of every image, sorted; under it, for each flag (face, body,
// scene), the ranking cut in CELLS slices coloured by the share of flagged images in each, like a
// GitHub contribution graph. `max`: the densest slice of each flag over the participant's regions.
function stripSvg(ranking, roi, max) {
  const W = 1000;
  const H = 70;
  const ROW = 20;
  const GAP = 4;
  const svg = svgEl("svg", { viewBox: `0 0 ${W + 60} ${6 + H + 8 + FLAGS.length * (ROW + GAP)}`, role: "img",
    "aria-label": `Responses of all ${ranking.n_images} images in ${roi.name}, sorted` });
  const g = svgEl("g", { transform: "translate(52, 6)" });
  const c = curvePath(ranking.curve, W, H);
  g.append(svgEl("path", { d: c.d, fill: "#5b6474" }));
  g.append(svgEl("line", { x1: 0, x2: W, y1: c.zero, y2: c.zero, stroke: "#8a8e97", "stroke-width": 0.5 }));
  const nTop = ranking.top.length;
  g.append(svgEl("rect", { x: 0, y: 0, width: Math.max((nTop / ranking.n_images) * W, 2), height: H, fill: "none", stroke: "#fa4", "stroke-width": 1 }));
  const lab = (y, text) => {
    const t = svgEl("text", { x: -6, y, class: "strip-label", "text-anchor": "end", "dominant-baseline": "middle" });
    t.textContent = text;
    return t;
  };
  g.append(lab(2, formatBeta(c.hi)), lab(H - 2, formatBeta(c.lo)));
  const cw = (W - (CELLS - 1) * GAP) / CELLS;
  FLAGS.forEach((f, k) => {
    const y = H + 8 + k * (ROW + GAP);
    g.append(lab(y + ROW / 2, f.label));
    const colors = levelColors(f.color);
    flagDensity(ranking.flagcodes, f.key, CELLS).forEach((c, i) => {
      const cell = svgEl("rect", { x: (i * (cw + GAP)).toFixed(1), y, width: cw.toFixed(1), height: ROW, rx: 3,
        fill: colors[densityLevel(c.share, max[f.key])] });
      const tip = svgEl("title");
      tip.textContent = `ranks ${c.from + 1}–${c.to}: ${Math.round(c.share * 100)}% ${f.label}`;
      cell.append(tip);
      g.append(cell);
    });
  });
  svg.append(g);
  return svg;
}

// The Distributions tab: the strip of the selected region (chosen with the region selector or by
// clicking a region in the brain). The colour scale of the flag rows is shared by all the regions
// of the participant, so strips can be compared from one region to the next.
function renderDistributions() {
  const how = state.rank === "best" ? "in the region's best voxel" : "averaged over the region's ranking voxels";
  const roi = roiInfo(state.roi);
  $("#dist-title").textContent = `Distribution · ${roi.name} · ${state.entry.label}`;
  $("#dist-about").textContent = `All images ranked by their response ${how}, strongest on the left `
    + `(orange box: the top images shown in the Image viewer). Under it, the ranking is cut in ${CELLS} slices, each coloured by its share `
    + `of images flagged as showing a face, a body or a scene (darkest: none; brightest: the densest slice of that flag over the regions of ${state.entry.label}). `
    + `Hover a slice for its share. Pick a region above, or click one in the brain.`;
  const rankings = state.entry.layers[0].rois.map((r) => state.entry.rankings[r.key]?.[state.rank]).filter(Boolean);
  const max = Object.fromEntries(FLAGS.map((f) => [f.key,
    Math.max(0, ...rankings.flatMap((r) => flagDensity(r.flagcodes, f.key, CELLS).map((c) => c.share)))]));
  $("#dist-legend").replaceChildren(el("span", { text: "less" }), ...FLAGS.map((f) =>
    el("span", { class: "legend-flag" }, ...levelColors(f.color).map((c) => {
      const sq = el("span", { class: "legend-cell" });
      sq.style.background = c;
      return sq;
    }), ` ${f.label}`)), el("span", { text: "more" }));
  const ranking = currentRanking();
  if (!ranking) {
    $("#dists").replaceChildren(el("div", { class: "dist missing" },
      el("p", { class: "hint", text: `No image ranking was released for ${roi.name} in ${state.entry.label}.` })));
    return;
  }
  const shares = FLAGS.map((f) => {
    const s = flagShare(ranking.flagcodes, f.key, 100);
    return `${f.label} ${Math.round(s.top * 100)}% of the top 100 (${Math.round(s.all * 100)}% of all)`;
  });
  $("#dists").replaceChildren(el("div", { class: "dist" }, stripSvg(ranking, roi, max),
    el("p", { class: "hint", text: `${ranking.n_images} images · ${shares.join(" · ")}` })));
}



function updateHash() {
  const p = new URLSearchParams({ entry: state.entry.id, view: state.view, roi: state.roi, rank: state.rank });
  if (state.layer !== "rois") p.set("layer", state.layer);
  if (state.page !== "brain") p.set("page", state.page);
  if (state.image) p.set("image", state.image);
  if (!state.zoom) p.set("zoom", "0");
  history.replaceState(null, "", `#${p}`);
}

async function render({ moveTo = false } = {}) {
  renderControls();
  updateHash();
  $("#viewer-status").textContent = "";
  if (state.page === "dist") renderDistributions();
  if (!BRAIN_PAGES.includes(state.page)) return; // drawn when its panel is visible (brainsprite needs a width)
  const v = currentValue();
  try {
    await viewer.show({ ...state, regions: regionsMode(), value: v, threshold: v ? v.threshold : 0,
      negative: !!v && v.kind === "response" && state.negative, selected: state.roi, moveTo });
  } catch (err) {
    console.error(err);
    $("#viewer-status").textContent = `Could not draw this view: ${err.message}`;
  }
}

function selectRoi(key, { moveTo }) {
  state.roi = key;
  ensureImage();
  render({ moveTo });
}

async function selectEntry(id) {
  const entry = await loadEntry(id);
  state.entry = entry;
  state.base = `data/${id}/`;
  if (!entry.layers.some((l) => l.key === state.layer)) state.layer = "rois";
  if (!entry.layers[0].rois.some((r) => r.key === state.roi)) state.roi = entry.layers[0].rois[0].key;
  ensureImage();
  $("#fact-floor").textContent = entry.responses.floor;
  $("#fact-fwhm").textContent = entry.responses.fwhm_mm;
  $("#fact-cluster").textContent = entry.responses.min_cluster;
  await render({ moveTo: true });
}

// The page tabs; the Image viewer, Noise ceiling and Distributions tabs share the brain panel (the
// noise ceiling without the image lane, the distributions in its place and without value panel). The viewer is redrawn when its panel comes back, since brainsprite
// sizes its canvas to a visible parent.
function showPage(page, focus = false) {
  state.page = page;
  const tabs = [...document.querySelectorAll("[role=tab]")];
  const panel = document.getElementById($(`#tab-${page}`).getAttribute("aria-controls"));
  for (const tab of tabs) {
    const on = tab.id === `tab-${page}`;
    tab.setAttribute("aria-selected", String(on));
    tab.tabIndex = on ? 0 : -1;
    if (on && focus) tab.focus();
  }
  for (const id of new Set(tabs.map((t) => t.getAttribute("aria-controls")))) {
    document.getElementById(id).hidden = document.getElementById(id) !== panel;
  }
  $("#col-images").hidden = page !== "brain";
  $("#col-dist").hidden = page !== "dist";
  $("#col-controls").hidden = page === "dist";
  $("#layout").classList.toggle("no-images", page === "nc");
  $("#selectors").hidden = page === "paradigm";
  $("#rank-selector").hidden = page === "nc";
  $("#layer-selector").hidden = !BRAIN_PAGES.includes(page);
}

function wire() {
  const pages = ["brain", "nc", "dist", "paradigm"];
  pages.forEach((page, i) => {
    const tab = $(`#tab-${page}`);
    tab.addEventListener("click", () => {
      showPage(page);
      if (state.entry) render();
    });
    tab.addEventListener("keydown", (ev) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[ev.key];
      if (!step) return;
      showPage(pages[(i + step + pages.length) % pages.length], true);
      if (state.entry) render();
    });
  });
  $("#entry").addEventListener("change", (ev) => selectEntry(ev.target.value));
  $("#rank").addEventListener("change", (ev) => {
    state.rank = ev.target.value;
    selectRoi(state.roi, { moveTo: false });
  });
  for (const view of ["volume", "surface", "flat"]) {
    const b = el("button", { type: "button", "data-view": view, class: "btn", text: VIEW_LABELS[view] });
    b.addEventListener("click", () => {
      state.view = view;
      render({ moveTo: true });
    });
    $("#view-tabs").append(b);
  }
  for (const [mode, label] of Object.entries(REGION_MODES)) {
    const b = el("button", { type: "button", "data-mode": mode, class: "btn", text: label });
    b.addEventListener("click", () => {
      state.regions[regionsKey()] = mode;
      render();
    });
    $("#regions-mode").append(b);
  }
  $("#roi").addEventListener("change", (ev) => selectRoi(ev.target.value, { moveTo: true }));
  $("#dist-roi").addEventListener("change", (ev) => selectRoi(ev.target.value, { moveTo: true }));
  $("#layer").addEventListener("change", (ev) => {
    state.layer = ev.target.value;
    render({ moveTo: true });
  });
  $("#threshold").addEventListener("input", (ev) => {
    if (currentValue().kind === "response") state.thresholds.response = Number(ev.target.value);
    else state.thresholds.nc = Number(ev.target.value);
    render();
  });
  $("#negative").addEventListener("change", (ev) => {
    state.negative = ev.target.checked;
    render();
  });
  $("#zoom").addEventListener("change", (ev) => {
    state.zoom = ev.target.checked;
    render();
  });
}

async function main() {
  wire();
  try {
    const task = await fetch("data/task.json").then((r) => r.json());
    $("#trials").append(trialsSvg(task));
    trialsLegend($("#trials-legend"));
    $("#trials-caption").textContent = `The ${task.n_trials} trials of ${task.source}: the kind of each image and the answer given.`;
    $("#fact-trial").textContent = `image ${task.image_s} s, one every ${task.trial_s} s`;
    $("#fact-run").textContent = `${task.n_trials} trials`;
    $("#fact-acq").textContent = `${task.scanner}, ${task.field_t} T, TR ${task.tr_s} s, multiband ${task.multiband}`;
  } catch (err) {
    console.error(err);
  }
  index = await fetch("data/index.json").then((r) => r.json());
  pictures = index.pictures || {};
  openPics = index.open || {};
  $("#entry").replaceChildren(...index.entries.map((item) => new Option(item.label, item.id)));
  const p = new URLSearchParams(location.hash.slice(1));
  showPage(["nc", "dist", "paradigm"].includes(p.get("page")) ? p.get("page") : "brain");
  if (["volume", "surface", "flat"].includes(p.get("view"))) state.view = p.get("view");
  if (["best", "mean"].includes(p.get("rank"))) state.rank = p.get("rank");
  if (p.has("layer")) state.layer = p.get("layer");
  if (p.has("roi")) state.roi = p.get("roi");
  if (p.has("image")) state.image = p.get("image");
  state.zoom = p.get("zoom") !== "0";
  const first = index.entries.find((e) => e.id === p.get("entry")) || index.entries[0];
  await selectEntry(first.id);
}

main().catch((err) => {
  console.error(err);
  $("#viewer-status").textContent = `Could not load the data: ${err.message}. Serve the site over http (invoke serve).`;
});
