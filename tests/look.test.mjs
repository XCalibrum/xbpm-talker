// SPDX-License-Identifier: Apache-2.0
import assert from "node:assert/strict";
import { test } from "node:test";
import { BLOCKS, orderOf, screenLook, visibleBlocks } from "../web-src/public/look.js";

test("kolejność uzupełnia braki, a rozmowy nie da się ukryć", () => {
  assert.deepEqual(orderOf({ order: ["fields", "obcy"] }), ["fields", "title", "intro", "talk", "captions"]);
  assert.deepEqual(orderOf({}), BLOCKS);
  assert.deepEqual(visibleBlocks({ hidden: ["talk", "title", "captions"] }), ["intro", "talk", "fields"]);
  const look = { hidden: ["intro"], screens: { end: { hidden: ["fields"] } } };
  assert.deepEqual([screenLook(look, "talk").hidden, screenLook(look, "end").hidden, screenLook(look, "start").hidden], [["intro"], ["fields"], ["intro"]]);
});
