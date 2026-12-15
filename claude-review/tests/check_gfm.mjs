// Optional integration check for test_summary_rendering_matrix.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { unified } from "unified";
import parse from "remark-parse";
import gfm from "remark-gfm";
import html from "remark-rehype";

const renderer = unified().use(parse).use(gfm).use(html);

for (const [markdown, review] of JSON.parse(readFileSync(0, "utf8"))) {
  const hrefs = [];
  function visible(node) {
    if (node.type === "text") return node.value;
    if (node.tagName === "a") hrefs.push(node.properties.href);
    return node.children.map(visible).join("");
  }

  const tree = renderer.runSync(renderer.parse(markdown));
  const blocks = tree.children.filter(node => node.type === "element");
  assert.deepEqual(blocks.map(node => node.tagName), ["h2", "p", "h2", "ul", "h2", "ul", "p"]);
  const literal = text => text.replaceAll("`", "");
  assert.equal(visible(blocks[1]), literal(review.summary.join(" ")));
  for (const [list, items] of [[blocks[3], review.risks], [blocks[5], review.suggestions]]) {
    const rows = list.children.filter(node => node.tagName === "li");
    assert.deepEqual(rows.map(visible), items.map(literal));
  }
  // The fixtures have bare URLs followed by whitespace or a sentence stop.
  // Compare destinations independently of the visible text and Markdown.
  const source = [...review.summary, ...review.risks, ...review.suggestions].join(" ");
  const urls = source.match(/https?:\/\/\S+/gi) ?? [];
  assert.deepEqual(hrefs, urls.map(url => url.replace(/[.!?]$/, "")
    .replaceAll("[", "%5B").replaceAll("]", "%5D")));
}
