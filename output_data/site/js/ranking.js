// The image lane: top images of an ROI and the ranked-response strip of Fig. 5 (St-Laurent et
// al. 2026). Pure functions, tested with node.

export const FLAGS = [
  { key: "face", bit: 1, label: "face", color: "#ef4444" },
  { key: "body", bit: 2, label: "body", color: "#60a5fa" },
  { key: "scene", bit: 4, label: "scene", color: "#22c55e" },
];

// The flags of one character of `flagcodes` (a digit, bit field 1 face, 2 body, 4 scene).
export function flagsOf(code) {
  const v = Number(code);
  return FLAGS.filter((f) => v & f.bit).map((f) => f.key);
}

// Rank positions (0 = top) of the images with flag `key`.
export function flagRanks(flagcodes, key) {
  const bit = FLAGS.find((f) => f.key === key).bit;
  const out = [];
  for (let r = 0; r < flagcodes.length; r++) if (Number(flagcodes[r]) & bit) out.push(r);
  return out;
}

// Share of images with flag `key` in each of `cells` equal slices of the ranking (slice k:
// ranks floor(k n / cells) to floor((k + 1) n / cells) - 1), with each slice's rank range.
export function flagDensity(flagcodes, key, cells = 30) {
  const bit = FLAGS.find((f) => f.key === key).bit;
  const n = flagcodes.length;
  const out = [];
  for (let k = 0; k < cells; k++) {
    const from = Math.floor((k * n) / cells);
    const to = Math.floor(((k + 1) * n) / cells);
    let hits = 0;
    for (let r = from; r < to; r++) if (Number(flagcodes[r]) & bit) hits++;
    out.push({ from, to, share: to > from ? hits / (to - from) : 0 });
  }
  return out;
}

// Level 0..levels-1 of a share, as a GitHub contribution graph: 0 only for no flagged image,
// the others in equal steps up to `max` (the densest slice shown).
export function densityLevel(share, max, levels = 5) {
  if (!(share > 0) || !(max > 0)) return 0;
  return Math.min(levels - 1, Math.max(1, Math.ceil((share / max) * (levels - 1))));
}

// The colour of each level: `empty` for level 0, then a ramp along empty -> color -> white, from
// a dim shade of `color` (s = lo) up to a pale tint of it (s = hi), with s = 1 being `color`
// itself. Going past `color` toward white widens the gap between the dark and bright levels.
export function levelColors(color, empty = "#2a2f38", levels = 5, lo = 0.3, hi = 1.6) {
  const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const [a, b, w] = [rgb(empty), rgb(color), [255, 255, 255]];
  const mix = (x, y, t) => x.map((v, i) => v + (y[i] - v) * t);
  const hex = (c) => `#${c.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("")}`;
  return Array.from({ length: levels }, (_, k) => {
    if (k === 0) return hex(a);
    const s = lo + ((hi - lo) * (k - 1)) / (levels - 2);
    return hex(s <= 1 ? mix(a, b, s) : mix(b, w, s - 1));
  });
}

// Share of images with flag `key` among the first `n` ranks, and overall.
export function flagShare(flagcodes, key, n) {
  const ranks = flagRanks(flagcodes, key);
  const top = ranks.filter((r) => r < n).length;
  return { top: n ? top / Math.min(n, flagcodes.length) : 0, all: ranks.length / flagcodes.length };
}

// SVG path of the sorted response curve in a width x height box: x = rank, y = beta, with
// [lo, hi] mapped to [height, 0]. Returns the path and the y of beta 0.
export function curvePath(curve, width, height) {
  const lo = Math.min(0, ...curve);
  const hi = Math.max(0, ...curve);
  const y = (v) => (hi > lo ? ((hi - v) / (hi - lo)) * height : height / 2);
  const x = (i) => (curve.length > 1 ? (i / (curve.length - 1)) * width : 0);
  const pts = curve.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`);
  const zero = y(0);
  return { d: `M0,${zero.toFixed(1)} L${pts.join(" L")} L${width},${zero.toFixed(1)} Z`, zero, lo, hi };
}

// "dog_05s" -> "dog 05s"; concept "chess_piece" -> "chess piece".
export function pretty(name) {
  return String(name).replace(/_/g, " ");
}

export function formatBeta(b) {
  return `${b >= 0 ? "+" : "−"}${Math.abs(b).toFixed(2)}`;
}
