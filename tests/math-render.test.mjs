import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync(new URL("../public/math-render.js", import.meta.url), "utf8");

function loadRenderer(text, excluded = false) {
  const root = { children: [] };
  const textNode = {
    nodeValue: text,
    parentElement: { closest: () => excluded ? {} : null },
    parentNode: {
      replaceChild(fragment) { root.children = fragment.children; }
    }
  };
  const document = {
    head: { appendChild() {} },
    createElement(tagName) {
      return { tagName: String(tagName).toUpperCase(), children: [], appendChild(node) { this.children.push(node); } };
    },
    createTextNode(value) { return { nodeType: 3, nodeValue: value, textContent: value }; },
    createDocumentFragment() {
      return { children: [], appendChild(node) { this.children.push(node); } };
    },
    createTreeWalker() {
      let visited = false;
      return {
        currentNode: null,
        nextNode() {
          if (visited) return null;
          visited = true;
          this.currentNode = textNode;
          return textNode;
        }
      };
    }
  };
  const window = { MathJax: { typesetClear() {}, async typesetPromise() {} } };
  vm.runInNewContext(source, { window, document, NodeFilter: { SHOW_TEXT: 4 }, console });
  return { window, root };
}

test("bare TeX is wrapped on its own line without swallowing surrounding Arabic prose", async () => {
  const explanation = String.raw`نحسب الميل باستخدام الصيغة التالية:
\text{الميل } m = \frac{y_2 - y_1}{x_2 - x_1}
ثم نعوض بالقيم ونبسط الناتج.`;
  const { window, root } = loadRenderer(explanation);
  await window.renderMath(root);
  const spans = root.children.filter((child) => child.tagName === "SPAN");
  assert.equal(spans.length, 1);
  assert.equal(spans[0].textContent, String.raw`\\(\\text{الميل } m = \\frac{y_2 - y_1}{x_2 - x_1}\\)`);
  assert.equal(root.children[0].textContent, "نحسب الميل باستخدام الصيغة التالية:");
  assert.equal(root.children[1].textContent, "\n");
  assert.equal(root.children[3].textContent, "\n");
  assert.equal(root.children[4].textContent, "ثم نعوض بالقيم ونبسط الناتج.");
});

test("inline bare TeX preserves its Arabic label outside math mode", async () => {
  const { window, root } = loadRenderer(String.raw`الميل: m = \frac{y_2-y_1}{x_2-x_1}`);
  await window.renderMath(root);
  assert.equal(root.children[0].textContent, "الميل: ");
  assert.equal(root.children[1].textContent, String.raw`\\(m = \\frac{y_2-y_1}{x_2-x_1}\\)`);
});

test("code and preformatted nodes are not rewritten", async () => {
  const { window, root } = loadRenderer(String.raw`\text{الميل } m = \frac{y_2-y_1}{x_2-x_1}`, true);
  await window.renderMath(root);
  assert.equal(root.children.length, 0);
});
