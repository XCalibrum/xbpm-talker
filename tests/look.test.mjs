// SPDX-License-Identifier: Apache-2.0
import assert from "node:assert/strict";
import { test } from "node:test";
import { accentOf, BLOCKS, contrast, onAccent, orderOf, visibleBlocks } from "../web-src/public/look.js";

const rgb = (text) => text.split(" ").map(Number);

test("własny kolor jest czytelny na jasnym i ciemnym tle, a ikona na nim", () => {
  for (const color of ["#ffff00", "#ffffff", "#000000", "#8b5cf6", "#d4a94e", "#0e7490"])
    for (const dark of [false, true]) {
      const accent = accentOf(color, dark);
      assert.ok(contrast(rgb(accent), dark ? [32, 33, 36] : [255, 255, 255]) >= 4.5, `${color} ${dark}`);
      assert.ok(contrast(rgb(accent), rgb(onAccent(accent))) >= 4.5, `${color} ${dark}`);
    }
});

test("kolejność uzupełnia braki, a rozmowy i tytułu nie da się ukryć", () => {
  assert.deepEqual(orderOf({ order: ["fields", "obcy"] }), ["fields", "title", "intro", "talk", "captions"]);
  assert.deepEqual(orderOf({}), BLOCKS);
  assert.deepEqual(visibleBlocks({ hidden: ["talk", "title", "captions"] }), ["title", "intro", "talk", "fields"]);
});
