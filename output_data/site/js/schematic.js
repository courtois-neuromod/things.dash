// The Paradigm tab: the trials of one real run (data/task.json). Top row: one box per image,
// coloured by whether it is new or a repeat and when it was first shown. Bottom row: the answer,
// up for "seen", down for "new", long when sure; red when wrong. Pure layout helpers are tested
// with node.

export const KINDS = [
  { key: "unseen", label: "new", color: "#5b6474", match: (s) => s.startsWith("unseen") },
  { key: "within", label: "repeat, same session", color: "#f59e0b", match: (s) => s === "seen-within" },
  { key: "between", label: "repeat, earlier session", color: "#60a5fa", match: (s) => s === "seen-between" },
  { key: "third", label: "third showing", color: "#a78bfa", match: (s) => s === "seen-within-between" || s === "seen-between-within" },
];

export function kindOf(subcondition) {
  return KINDS.find((k) => k.match(String(subcondition))) || KINDS[0];
}

// Answer bar of a trial: {dir: +1 seen / -1 new / 0 none, length: 1 sure / 0.5 unsure, wrong}.
export function answerOf(trial) {
  if (trial.response === null || trial.response === undefined) return { dir: 0, length: 0, wrong: false };
  return { dir: Math.sign(trial.response), length: Math.abs(trial.response) === 2 ? 1 : 0.5, wrong: trial.error === true };
}

const NS = "http://www.w3.org/2000/svg";
function el(name, attrs = {}, text) {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
}

export function trialsSvg(task) {
  const W = 1000;
  const left = 70;
  const trials = task.trials;
  const end = trials.length ? trials[trials.length - 1].onset + task.trial_s : 1;
  const x = (t) => left + (t / end) * (W - left - 8);
  const rowH = 26;
  const ansY = 16 + rowH + 34;
  const H = ansY + 30 + 24;
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `The ${trials.length} trials of ${task.source}` });
  svg.append(el("text", { x: 0, y: 16 + rowH / 2 + 5, class: "sch-label" }, "image"));
  svg.append(el("text", { x: 0, y: ansY + 5, class: "sch-label" }, "answer"));
  svg.append(el("line", { x1: left, x2: W - 8, y1: ansY, y2: ansY, class: "sch-axis" }));
  for (const t of trials) {
    const k = kindOf(t.subcondition);
    svg.append(el("rect", { x: x(t.onset), y: 16, width: Math.max(x(t.onset + t.duration) - x(t.onset), 1), height: rowH, fill: k.color, rx: 2 }));
    const a = answerOf(t);
    if (a.dir) {
      const cx = x(t.onset + t.duration / 2);
      svg.append(el("line", { x1: cx, x2: cx, y1: ansY, y2: ansY - a.dir * a.length * 26, stroke: a.wrong ? "#ef4444" : "#d8dce3", "stroke-width": 4 }));
    }
  }
  for (let s = 0; s <= end; s += 60) {
    svg.append(el("line", { x1: x(s), x2: x(s), y1: H - 22, y2: H - 17, class: "sch-axis" }));
    svg.append(el("text", { x: x(s), y: H - 4, class: "sch-tick", "text-anchor": "middle" }, `${s} s`));
  }
  return svg;
}

export function trialsLegend(box) {
  const item = (color, label) => {
    const span = document.createElement("span");
    span.className = "legend-item";
    const dot = document.createElement("span");
    dot.className = "swatch";
    dot.style.background = color;
    span.append(dot, label);
    return span;
  };
  box.replaceChildren(...KINDS.map((k) => item(k.color, k.label)),
    item("#d8dce3", "answer: up = seen, down = new; long = sure"), item("#ef4444", "wrong answer"));
}
