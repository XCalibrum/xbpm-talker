// SPDX-License-Identifier: Apache-2.0
import assert from "node:assert/strict";
import { test } from "node:test";
import { BLOCKS, orderOf, visibleBlocks } from "../web-src/public/look.js";

test("kolejność uzupełnia braki, a rozmowy i tytułu nie da się ukryć", () => {
  assert.deepEqual(orderOf({ order: ["fields", "obcy"] }), ["fields", "title", "intro", "talk", "captions"]);
  assert.deepEqual(orderOf({}), BLOCKS);
  assert.deepEqual(visibleBlocks({ hidden: ["talk", "title", "captions"] }), ["title", "intro", "talk", "fields"]);
});
