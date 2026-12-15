// Optional integration check for test_summary_rendering_matrix.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { unified } from "unified";
import parse from "remark-parse";
import gfm from "remark-gfm";
import html from "remark-rehype";

const renderer = unified().use(parse).use(gfm).use(html);

function visible(node) {
  if (node.type === "text") return node.value;
  if (node.tagName === "a") assert.match(node.properties.href, /^https?:\/\//);
  return node.children.map(visible).join("");
}

for (const [markdown, review] of JSON.parse(readFileSync(0, "utf8"))) {
  const tree = renderer.runSync(renderer.parse(markdown));
  const blocks = tree.children.filter(node => node.type === "element");
  assert.deepEqual(blocks.map(node => node.tagName), ["h2", "p", "h2", "ul", "h2", "ul", "p"]);
  const literal = text => text.replaceAll("`", "");
  assert.equal(visible(blocks[1]), literal(review.summary.join(" ")));
  for (const [list, items] of [[blocks[3], review.risks], [blocks[5], review.suggestions]]) {
    const rows = list.children.filter(node => node.tagName === "li");
    assert.deepEqual(rows.map(visible), items.map(literal));
  }
}
