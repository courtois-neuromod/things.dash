import test from "node:test";
import assert from "node:assert/strict";
import { hexToRgb, pack, unpack, codeToT, tColor, tLut, roiLut } from "../../site/js/colormap.js";
import { compose, decodeLabels, decodeCodes, decodeIndex, gather } from "../../site/js/compose.js";
import { panelSize } from "../../site/js/outline.js";
import { fromWindow, intoWindow, pixelToSlice, sliceToPixel } from "../../site/js/zoom.js";
import { flagsOf, flagRanks, flagShare, flagDensity, densityLevel, levelColors, curvePath, formatBeta, pretty } from "../../site/js/ranking.js";
import { kindOf, answerOf } from "../../site/js/schematic.js";

test("colours pack and unpack", () => {
  assert.deepEqual(hexToRgb("#ef4444"), [239, 68, 68]);
  assert.deepEqual(unpack(pack(1, 2, 3, 4)), [1, 2, 3, 4]);
});

test("value codes and threshold", () => {
  assert.ok(Number.isNaN(codeToT(0, 2)));
  assert.equal(codeToT(128, 2), 0);
  assert.equal(codeToT(255, 2), 2);
  const o = { threshold: 1, clip: 2, negative: false };
  assert.equal(tColor(0.5, o), null);
  assert.equal(tColor(-1.5, o), null);
  assert.ok(tColor(-1.5, { ...o, negative: true }));
  const lut = tLut(o);
  assert.equal(lut[0], 0);
  assert.equal(lut[128], 0);
  assert.notEqual(lut[255], 0);
});

test("compose: region over value map, hidden regions show the map", () => {
  const labels = new Uint16Array([0, 1, 2, 0]);
  const codes = new Uint8Array([0, 255, 255, 255]);
  const rois = [{ key: "A", color: "#ff0000" }, { key: "B", color: "#00ff00" }];
  const tl = tLut({ threshold: 1, clip: 2, negative: false });
  const out = compose(new Uint32Array(4), { labels, roiLut: roiLut(rois, (r) => r.key !== "B"), codes, tLut: tl });
  assert.deepEqual([...out], [0, pack(255, 0, 0), tl[255], tl[255]]);
});

test("decoders and gather through a lookup", () => {
  const rgba = new Uint8ClampedArray([3, 1, 0, 255, 0, 0, 0, 0, 1, 0, 2, 255]);
  assert.deepEqual([...decodeLabels(rgba)], [259, 0, 131073 & 0xffff]);
  assert.deepEqual([...decodeIndex(rgba)], [259, 0, 131073]);
  assert.deepEqual([...decodeCodes(rgba)], [3, 0, 1]);
  const vector = new Uint8Array([10, 20, 30]);
  assert.deepEqual([...gather(vector, new Uint32Array([0, 3, 1, 2]))], [0, 30, 10, 20]);
});

test("panel size", () => {
  assert.deepEqual(panelSize("X", { X: 1, Y: 7, Z: 5 }), { w: 7, h: 5 });
});

test("ranking strip helpers", () => {
  assert.deepEqual(flagsOf("5"), ["face", "scene"]);
  assert.deepEqual(flagsOf("0"), []);
  assert.deepEqual(flagRanks("1032", "body"), [2, 3]);
  assert.deepEqual(flagShare("1100", "face", 2), { top: 1, all: 0.5 });
  const c = curvePath([2, 1, 0, -1], 30, 30);
  assert.equal(c.hi, 2);
  assert.equal(c.lo, -1);
  assert.equal(c.zero, 20);
  assert.ok(c.d.startsWith("M0,20.0 L0.0,0.0"));
  assert.equal(formatBeta(-0.5), "−0.50");
  assert.equal(pretty("chess_piece"), "chess piece");
});

test("paradigm trial kinds and answers", () => {
  assert.equal(kindOf("unseen-between").key, "unseen");
  assert.equal(kindOf("seen-between-within").key, "third");
  assert.deepEqual(answerOf({ response: -2, error: false }), { dir: -1, length: 1, wrong: false });
  assert.deepEqual(answerOf({ response: 1, error: true }), { dir: 1, length: 0.5, wrong: true });
  assert.equal(answerOf({ response: null }).dir, 0);
});

test("zoom window: picture pixels <-> window <-> brainsprite slices", () => {
  const win = { x: 40, y: 30, w: 100, h: 50 };
  assert.deepEqual(intoWindow([40, 30], win), [0, 0]);
  assert.deepEqual(intoWindow([139, 79], win), [99, 49]);
  assert.equal(intoWindow([140, 79], win), null);
  assert.equal(intoWindow([39, 50], win), null);
  assert.deepEqual(fromWindow(intoWindow([77, 66], win), win), [77, 66]);
  assert.deepEqual(pixelToSlice([5, 0], 50), [5, 49]);
  assert.deepEqual(sliceToPixel(pixelToSlice([5, 12], 50), 50), [5, 12]);
});

test("flag density in slices, levels and colours", () => {
  const d = flagDensity("110000", "face", 3);
  assert.deepEqual(d.map((c) => c.share), [1, 0, 0]);
  assert.deepEqual(d.map((c) => [c.from, c.to]), [[0, 2], [2, 4], [4, 6]]);
  assert.equal(flagDensity("1", "face", 3).filter((c) => c.to > c.from).length, 1);
  assert.equal(densityLevel(0, 1), 0);
  assert.equal(densityLevel(0.01, 1), 1);
  assert.equal(densityLevel(1, 1), 4);
  assert.equal(densityLevel(0.5, 0), 0);
  const c = levelColors("#ff0000", "#000000");
  assert.equal(c.length, 5);
  assert.equal(c[0], "#000000");
  assert.equal(c[4], "#ff9999"); // past the flag colour, toward white
  assert.equal(levelColors("#ff0000", "#000000", 5, 0.25, 1)[4], "#ff0000");
});
