/* Shared MathJax rendering for Arabic RTL learning content. */
(() => {
  "use strict";
  const style = document.createElement("style");
  style.textContent = [
    "mjx-container { direction:ltr; unicode-bidi:isolate; }",
    "mjx-container[display=\"true\"] { display:block; max-width:100%; overflow-x:auto; overflow-y:hidden; padding:.25rem 0; }",
    ".explanation mjx-container[display=\"true\"], .msg mjx-container[display=\"true\"], .doc mjx-container[display=\"true\"], #testResult mjx-container[display=\"true\"], #runResult mjx-container[display=\"true\"] { margin:.5rem 0; }"
  ].join("\n");
  document.head.appendChild(style);

  window.renderMath = async function renderMath(root) {
    if (!root || !window.MathJax?.typesetPromise) return;
    try {
      window.MathJax.typesetClear?.([root]);
      await window.MathJax.typesetPromise([root]);
    } catch (error) {
      console.warn("Math typesetting failed:", error);
    }
  };
})();
