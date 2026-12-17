// Run on a disposable, locally rendered Playwright test page. The caller owns
// loading, authentication-free fixtures, viewport sizes and browser cleanup.
const path = require("node:path");
const os = require("node:os");

async function audit(page) {
  const url = new URL(page.url());
  const local = url.protocol === "file:" && !url.host ||
    url.href === "about:blank" ||
    (["http:", "https:"].includes(url.protocol) &&
     ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname));
  if (!local) throw new Error("Use a local test fixture.");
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
