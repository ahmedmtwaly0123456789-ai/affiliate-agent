/* Shared MathJax rendering for Arabic RTL learning content. */
(() => {
  "use strict";
  const style = document.createElement("style");
  style.textContent = [
    "mjx-container { direction:ltr; unicode-bidi:isolate; }",
    "mjx-container[display=\"true\"] { display:block; max-width:100%; overflow-x:auto; overflow-y:hidden; padding:.25rem 0; }",
    ".explanation mjx-container[display=\"true\"], .msg mjx-container[display=\"true\"], .doc mjx-container[display=\"true\"], #testResult mjx-container[display=\"true\"], #runResult mjx-container[display=\"true\"] { margin:.5rem 0; }",
    ".math-raw { direction:ltr; unicode-bidi:isolate; display:inline-block; max-width:100%; overflow-x:auto; vertical-align:middle; }"
  ].join("\n");
  document.head.appendChild(style);

  const TEX_COMMAND = /\\(?:text|frac|dfrac|tfrac|sqrt|sum|int|lim|begin|left|right|mathrm|mathbf|overline|cdot|times)\b/;
  const HAS_RELATION = /(?:=|<|>|\\leq|\\geq|\\approx|\\neq)/;

  function wrapBareTex(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      const value = node.nodeValue || "";
      if (!TEX_COMMAND.test(value) || !HAS_RELATION.test(value)) continue;
      if (/(?:\\\(|\\\[|\$\$?|<mjx-container)/.test(value)) continue;
      const expression = value.trim();
      if (!expression) continue;
      const span = document.createElement("span");
      span.className = "math-raw";
      span.textContent = "\\(" + expression + "\\)";
      node.parentNode?.replaceChild(span, node);
    }
  }

  window.renderMath = async function renderMath(root) {
    if (!root) return;
    try {
      wrapBareTex(root);
      if (!window.MathJax?.typesetPromise) return;
      window.MathJax.typesetClear?.([root]);
      await window.MathJax.typesetPromise([root]);
    } catch (error) {
      console.warn("Math typesetting failed:", error);
    }
  };
})();
