// Runs only on Gemini's own usage page. Picks out the two limits and nothing else on the page.
(() => {
  const PCT = /(\d+(?:\.\d+)?)\s*%\s*used/i;
  const RESET = /resets?\b[^%]{0,70}/i;

  function readBlock(el) {
    const text = (el?.innerText || "").replace(/\s+/g, " ");
    const pct = text.match(PCT);
    if (!pct) return null;
    return { used: Number(pct[1]), reset: (text.match(RESET)?.[0] || "").trim() };
  }

  // Fallback if Google renames its labels: split the page text just before "Weekly".
  function readText() {
    const text = (document.body?.innerText || "").replace(/\s+/g, " ");
    const at = text.search(/weekly/i);
    if (at < 0) return {};
    const part = (s) => readBlock({ innerText: s });
    return { current: part(text.slice(0, at)), weekly: part(text.slice(at)) };
  }

  function read() {
    const pick = (n) => readBlock(document.querySelector(`[data-test-id="gxu-${n}"], .gxu-${n}`));
    const found = { current: pick("currently"), weekly: pick("weekly") };
    return found.current || found.weekly ? found : readText();
  }

  let tries = 0;
  const timer = setInterval(() => {
    const data = read();
    if ((data.current && data.weekly) || ++tries >= 40) {      // up to 20 s for the page to fill in
      clearInterval(timer);
      chrome.runtime.sendMessage({ type: "usage", current: data.current || null, weekly: data.weekly || null });
    }
  }, 500);
})();
