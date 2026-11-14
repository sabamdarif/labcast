// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Render descriptions through an allowlist of document elements and safe URLs.

window.labcastMarkdown = (text) => {
  const output = document.createElement("div");
  if (!window.marked?.parse) {
    output.textContent = text;
    return output.innerHTML;
  }

  const template = document.createElement("template");
  template.innerHTML = window.marked.parse(text, { gfm: true, breaks: true });
  const elements = new Set([
    "A", "B", "BLOCKQUOTE", "BR", "CODE", "DEL", "EM", "H1", "H2", "H3",
    "H4", "H5", "H6", "HR", "I", "LI", "OL", "P", "PRE", "S", "STRONG",
    "TABLE", "TBODY", "TD", "TH", "THEAD", "TR", "UL",
  ]);

  function append(target, source) {
    for (const child of source.childNodes) {
      if (child.nodeType === Node.TEXT_NODE) {
        target.append(document.createTextNode(child.textContent));
      } else if (elements.has(child.tagName)) {
        const element = document.createElement(child.tagName.toLowerCase());
        if (child.tagName === "A") {
          try {
            const href = new URL(child.getAttribute("href"), location.href);
            if (["http:", "https:", "mailto:"].includes(href.protocol)) {
              element.href = href.href;
              element.rel = "noreferrer";
            }
          } catch (_) {}
        }
        append(element, child);
        target.append(element);
      }
    }
  }

  append(output, template.content);
  return output.innerHTML;
};
