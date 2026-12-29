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

  const TEX_COMMAND = /\\(?:text|frac|dfrac|tfrac|sqrt|sum|int|lim|begin|left|right|mathrm|mathbf|overline|cdot|times|binom|pi|alpha|beta|theta|Delta|sin|cos|tan|log|ln|pm)\b/;
  const HAS_MATH = /(?:=|<|>|\\(?:leq|geq|approx|neq|frac|dfrac|tfrac|sqrt|sum|int|lim|cdot|times|begin|left|right|overline|binom|pi|alpha|beta|theta|Delta|sin|cos|tan|log|ln|pm)\b)/;
  const EXISTING_MATH = /(?:\\\(|\\\[|\$\$?|<mjx-container)/;
  const EXCLUDED_ANCESTORS = "code,pre,script,style,textarea,.math-raw,mjx-container";

  function splitBareTexLine(line) {
    if (!TEX_COMMAND.test(line) || !HAS_MATH.test(line) || EXISTING_MATH.test(line) || line.includes(String.fromCharCode(96))) return null;
    const commandIndex = line.search(TEX_COMMAND);
    const before = line.slice(0, commandIndex);
    const prefixMatch = before.match(/([A-Za-z0-9\s=+\-*\/^_{}().,:]+)$/);
    const matchedPrefix = prefixMatch?.[1] || "";
    const leadingWhitespace = matchedPrefix.match(/^\s*/)?.[0] || "";
    const mathPrefix = matchedPrefix.slice(leadingWhitespace.length);
    const prosePrefix = before.slice(0, before.length - mathPrefix.length);
    const formula = (mathPrefix + line.slice(commandIndex)).trim();
    if (formula.length < 3) return null;
    return { prosePrefix, formula };
  }

  function wrapBareTex(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);

    for (const node of nodes) {
      if (node.parentElement?.closest(EXCLUDED_ANCESTORS)) continue;
      const value = node.nodeValue || "";
      if (!TEX_COMMAND.test(value)) continue;
      const parts = value.split(/(\r?\n)/);
      const fragment = document.createDocumentFragment();
      let changed = false;

      for (const part of parts) {
        if (/^\r?\n$/.test(part)) {
          fragment.appendChild(document.createTextNode(part));
          continue;
        }
        const parsed = splitBareTexLine(part);
        if (!parsed) {
          fragment.appendChild(document.createTextNode(part));
          continue;
        }
        if (parsed.prosePrefix) fragment.appendChild(document.createTextNode(parsed.prosePrefix));
        const span = document.createElement("span");
        span.className = "math-raw";
        span.textContent = "\\(" + parsed.formula + "\\)";
        fragment.appendChild(span);
        changed = true;
      }
      if (changed) node.parentNode?.replaceChild(fragment, node);
    }
  }

  let mathJaxPromise = null;
  async function ensureMathJax() {
    if (window.MathJax?.startup?.promise) {
      try { await window.MathJax.startup.promise; } catch { /* try fallback CDNs below */ }
    }
    if (window.MathJax?.typesetPromise) return true;
    if (!mathJaxPromise) {
      mathJaxPromise = (async () => {
        const urls = [
          "https://cdnjs.cloudflare.com/ajax/libs/mathjax/3.2.2/es5/tex-chtml.js",
          "https://unpkg.com/mathjax@3/es5/tex-chtml.js"
        ];
        for (const url of urls) {
          const loaded = await new Promise((resolve) => {
            const script = document.createElement("script");
            script.src = url;
            script.async = true;
            script.onload = () => resolve(true);
            script.onerror = () => { script.remove(); resolve(false); };
            document.head.appendChild(script);
          });
          if (!loaded) continue;
          try { await window.MathJax?.startup?.promise; } catch { /* check typeset API below */ }
          if (window.MathJax?.typesetPromise) return true;
        }
        return false;
      })();
    }
    return mathJaxPromise;
  }

  window.renderMath = async function renderMath(root) {
    if (!root) return;
    try {
      wrapBareTex(root);
      const ready = await ensureMathJax();
      if (!ready) {
        console.warn("MathJax could not be loaded from the primary or fallback CDN.");
        return;
      }
      window.MathJax.typesetClear?.([root]);
      await window.MathJax.typesetPromise([root]);
    } catch (error) {
      console.warn("Math typesetting failed:", error);
    }
  };
})();