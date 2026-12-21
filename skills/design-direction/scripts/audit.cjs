// Run on a disposable, locally rendered Playwright test page. The caller owns
// loading, authentication-free fixtures, viewport sizes and browser cleanup.
const path = require("node:path");
const os = require("node:os");

function requireLocal(page) {
  const url = new URL(page.url());
  const local = url.protocol === "file:" && !url.host ||
    url.href === "about:blank" ||
    (["http:", "https:"].includes(url.protocol) &&
     ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname));
  if (!local) throw new Error("Use a local test fixture.");
}

async function audit(page) {
  requireLocal(page);
  const script = path.join(os.homedir(), ".codex-skills", "design-tools",
                           "node_modules", "axe-core", "axe.min.js");
  await page.addScriptTag({ path: script });
  return page.evaluate(async () => {
    await document.fonts.ready;
    const { violations, incomplete } = await window.axe.run(document, {
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] }
    });
    const root = document.documentElement;
    const summarize = ({ id, impact, nodes }) => ({
      id, impact, nodes: nodes.map(({ target, failureSummary }) => ({ target, failureSummary }))
    });
    return {
      width: root.clientWidth,
      overflow: Math.max(0, root.scrollWidth - root.clientWidth),
      violations: violations.map(summarize),
      incomplete: incomplete.map(summarize)
    };
  });
}

module.exports = audit;

// Check only the composition expected at this viewport. Select elements inside
// the pasted fragment, not the original preview or the surrounding editor.
async function checkPaste(page, { cover, rows = [], bars = [] }) {
  requireLocal(page);
  if (!cover && !rows.length && !bars.length) throw new Error("No paste checks specified.");
  async function box(selector) {
    const item = page.locator(selector);
    if (!(await item.isVisible())) throw new Error("Missing or hidden: " + selector);
    const rect = await item.boundingBox();
    if (!rect || rect.width <= 0 || rect.height <= 0) throw new Error("Empty: " + selector);
    return rect;
  }

  if (cover) {
    const rect = await box(cover);
    const viewport = await page.evaluate(() => ({ width: innerWidth, height: innerHeight }));
    if (rect.y < 0 || rect.y >= viewport.height ||
        rect.x + rect.width <= 0 || rect.x >= viewport.width)
      throw new Error("Cover outside the first screen.");
  }
  for (const row of rows) {
    if (row.length < 2) throw new Error("Expected at least two elements per row.");
    const cells = await Promise.all(row.map(box));
    const top = Math.max(...cells.map(b => b.y));
    const bottom = Math.min(...cells.map(b => b.y + b.height));
    if (top >= bottom || cells.some((b, i) => i && b.x < cells[i-1].x + cells[i-1].width - 1))
      throw new Error("Expected one horizontal row: " + row.join(", "));
  }
  if (bars.length) {
    if (bars.length < 2 || bars.some(([, value]) => !Number.isFinite(value) || value <= 0))
      throw new Error("Expected at least two positive bar values.");
    const rects = await Promise.all(bars.map(([selector]) => box(selector)));
    const longest = Math.max(...rects.map(b => b.width));
    const max = Math.max(...bars.map(([, value]) => value));
    if (rects.some((b, i) => Math.abs(b.x - rects[0].x) > 1 ||
        Math.abs(b.width - longest * (bars[i][1] / max)) > 1))
      throw new Error("Horizontal bar origin or ratio changed.");
  }
}
module.exports.checkPaste = checkPaste;
