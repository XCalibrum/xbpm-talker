// SPDX-License-Identifier: Apache-2.0
// node --test tests/audio.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { createListener, createResampler, encodeWav, RATE } from "../web-src/public/audio.js";

const chunk = (level, ms = 40) => Float32Array.from({ length: (RATE * ms) / 1000 }, (_, i) => (i % 2 ? level : -level));

function run(listener, level, ms, talking = false) {
  const events = [];
  for (let at = 0; at < ms; at += 40) {
    const event = listener.push(chunk(level), talking);
    if (event) events.push(event);
  }
  return events;
}

test("wypowiedź zaczyna się i kończy po ciszy", () => {
  const listener = createListener();
  assert.deepEqual(run(listener, 0.001, 1000), []);
  assert.deepEqual(run(listener, 0.1, 800).map((e) => e.type), ["start"]);
  const [end] = run(listener, 0.001, 1500);
  assert.equal(end.type, "end");
  // chwila przed, mowa i cisza do końca
  const seconds = end.chunks.reduce((n, c) => n + c.length, 0) / RATE;
  assert.ok(seconds > 1.7 && seconds < 2.3, String(seconds));
});

test("krótki stuk nie jest wypowiedzią", () => {
  const listener = createListener();
  run(listener, 0.001, 500);
  assert.deepEqual(run(listener, 0.2, 40), []);
  assert.deepEqual(run(listener, 0.001, 1500), []);
  assert.deepEqual([...run(listener, 0.2, 120), ...run(listener, 0.001, 1500)].map((e) => e.type), ["start", "cancel"]);
});

test("cichym echem nie przerwie się agentowi", () => {
  const listener = createListener();
  assert.deepEqual(run(listener, 0.018, 2000, true), []);
  assert.deepEqual(run(listener, 0.2, 200, true), []);
  assert.deepEqual(run(listener, 0.2, 200, true).map((e) => e.type), ["start"]);
});

test("mowa z przerwami między sylabami też przerywa", () => {
  const listener = createListener();
  const events = [];
  for (let i = 0; i < 8; i++) events.push(...run(listener, 0.05, 120, true), ...run(listener, 0.001, 80, true));
  assert.equal(events[0]?.type, "start");
});

test("próg idzie za szumem otoczenia", () => {
  const listener = createListener();
  run(listener, 0.01, 4000);
  assert.deepEqual(run(listener, 0.015, 1000), []);
  assert.deepEqual(run(listener, 0.08, 400).map((e) => e.type), ["start"]);
});

test("przepróbkowanie i plik WAV", () => {
  const resample = createResampler(48_000);
  let samples = 0;
  for (let i = 0; i < 100; i++) samples += resample(new Float32Array(2048).fill(0.5)).length;
  assert.ok(Math.abs(samples - (100 * 2048) / 3) <= 2, String(samples));
  const view = new DataView(encodeWav([new Float32Array([0, 1, -1])]));
  assert.equal(view.getUint32(24, true), RATE);
  assert.equal(view.getUint32(40, true), 6);
  assert.equal(view.byteLength, 50);
});
