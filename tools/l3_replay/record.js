"use strict";
// Chrome capture only. CSS is allowed for discovery while authoring recipes;
// published episodes and every replay action use native role + observed name.
const fs = require("fs");
const crypto = require("crypto");
const { chromium } = require("playwright-core");
const { snapshotNodes } = require("../../runner/scripts/lib/l3_oracle");
const sha = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
const [recipeFile, binary, output] = process.argv.slice(2);
const recipe = JSON.parse(fs.readFileSync(recipeFile, "utf8"));
if (require("playwright-core/package.json").version !== require("../../harness_pins.json").drivers["playwright-core"].version) throw new Error("Playwright pin mismatch");

async function responseBytes(response) {
  let timer;
  try {
    return await Promise.race([response.body(), new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error("body unavailable")), 10000);
    })]);
  } finally { clearTimeout(timer); }
}

async function main() {
  const browser = await chromium.launch({ executablePath: binary, headless: true,
    args: ["--no-sandbox", "--no-proxy-server", "--disable-http-cache"] });
  try {
    if (browser.version() !== recipe.chrome_version) throw new Error("Chrome version pin mismatch");
    const context = await browser.newContext({ locale: "en-US", viewport: { width: 1280, height: 900 }, serviceWorkers: "block" });
    let page = await context.newPage();
    const records = new Map(), pending = [], conflicts = [], gold = {}, steps = [], robots = {};
    // Fetch robots with the browser context. urllib's parser is reused via a
    // local subprocess so UA groups, wildcards and allow precedence stay stdlib.
    const { spawnSync } = require("child_process");
    async function allowed(url) {
      const origin = new URL(url).origin;
      if (!robots[origin]) {
        const response = await context.request.get(origin + "/robots.txt", { timeout: 20000 });
        const status = response.status();
        if (status >= 400 && status < 500 && ![401, 403, 429].includes(status)) robots[origin] = "";
        else if (status !== 200) throw new Error(`robots unavailable: ${origin} ${status}`);
        else robots[origin] = await response.text();
      }
      const check = spawnSync("python3", ["-m", "tools.l3_replay.robots"],
        { input: JSON.stringify({ text: robots[origin], url }), encoding: "utf8" });
      if (check.status !== 0) throw new Error(`robots disallows ${url}`);
    }
    // This routing is live-capture policy only, never the replay transport.
    await context.route("**/*", async route => {
      const req = route.request();
      if (req.isNavigationRequest()) {
        try { await allowed(req.url()); } catch (error) { console.error(String(error)); await route.abort(); return; }
      }
      try { await route.continue(); } catch { /* Browser closure cancels pending policy checks. */ }
    });
    context.on("response", response => pending.push((async () => {
      const request = response.request(), url = response.url(), status = response.status();
      const headers = await response.allHeaders();
      if (["fonts.googleapis.com", "fonts.gstatic.com"].includes(new URL(url).hostname)) return;
      if (/^(image|font|video|audio)\//.test(headers["content-type"] || "") || /octet-stream/.test(headers["content-type"] || "")) return;
      try {
        const body = status >= 300 && status < 400 ? Buffer.alloc(0) : await responseBytes(response);
        const requestBody = request.postDataBuffer() || Buffer.alloc(0);
        const rec = { method: request.method(), url, request_body_sha256: sha(requestBody), resource_type: request.resourceType(), status, headers, body: body.toString("base64") };
        const key = JSON.stringify([rec.method, url, rec.request_body_sha256]);
        if (records.has(key) && (records.get(key).status !== status || records.get(key).body !== rec.body)) {
          // Exact matching cannot model two different answers to one request.
          // A single-path archive freezes the first representation. Preserve
          // hashes of later live variants as diagnostics; the Chrome gate must
          // still reproduce every observed goal using this exact frozen map.
          conflicts.push({ method: rec.method, url, first_sha256: sha(Buffer.from(records.get(key).body, "base64")), later_sha256: sha(body) });
          return;
        }
        if (!records.has(key)) records.set(key, rec);
      } catch { /* Opaque/unreadable responses are absent, never invented. */ }
    })()));
    await allowed(recipe.entry_url);
    await page.goto(recipe.entry_url, { waitUntil: "domcontentloaded", timeout: 45000 });
    const entryDocumentUrl = page.url().split("#")[0];
    if (/just a moment|client challenge|captcha|access denied|verify you are human/i.test(await page.title())) throw new Error("blocked by site; no challenge bypass");
    for (let index = 0; index <= recipe.steps.length; index++) {
      if (index === recipe.steps.length) await page.waitForTimeout(1200);
      if (/just a moment|client challenge|captcha|access denied|verify you are human|安全验证|访问验证|人机验证/i.test(await page.title())) throw new Error("blocked by site; no challenge bypass");
      const action = index === recipe.steps.length ? recipe.final : recipe.steps[index];
      const locator = action.target
        ? page.getByRole(action.target.role, { name: action.target.name, exact: true }).nth(action.nth || 0)
        : page.locator(action.selector).nth(action.nth || 0);
      await locator.waitFor({ state: "visible", timeout: 20000 });
      let raw, observed;
      const readyDeadline = Date.now() + 20000;
      do {
        raw = await locator.ariaSnapshot({ timeout: 10000 });
        observed = snapshotNodes(raw, "playwright")[0];
        if (observed && observed.role) break;
        await page.waitForTimeout(100);
      } while (Date.now() < readyDeadline);
      if (!observed || !observed.role) throw new Error(`discovered node has no native role/name at step ${index}: ${JSON.stringify(action)}`);
      const nameKey = `name_${index}`;
      gold[nameKey] = observed.name;
      const target = { role: observed.role, name: `{{gold:${nameKey}}}` };
      const native = page.getByRole(observed.role, { name: observed.name, exact: true });
      const handle = await locator.elementHandle();
      const ordinal = await native.evaluateAll((elements, element) => elements.indexOf(element), handle);
      await handle.dispose();
      if (ordinal < 0) throw new Error("discovered element is absent from its native role/name locator");
      const step = { op: action.op, target };
      if (await native.count() > 1) target.nth = ordinal;
      for (const key of ["value", "key"]) if (action[key] !== undefined) step[key] = action[key];
      steps.push(step);
      const beforePages = context.pages();
      if (action.op === "click") await locator.click({ timeout: 15000 });
      else if (action.op === "hover") await locator.hover({ timeout: 15000 });
      else if (action.op === "fill") await locator.fill(action.value, { timeout: 15000 });
      else if (action.op === "select") await locator.selectOption({ label: action.value }, { timeout: 15000 });
      else if (action.op === "press") await locator.press(action.key, { timeout: 15000 });
      await page.waitForTimeout(400);
      const popup = context.pages().find(p => !beforePages.includes(p));
      if (popup) {
        page = popup;
        await page.waitForLoadState("domcontentloaded", { timeout: 30000 });
        gold[`tab_${index}`] = await page.title();
        steps.push({ op: "switch_tab", title: `{{gold:tab_${index}}}` });
      }
    }
    gold.final_url = page.url().split("#")[0]; // Fragments never cross HTTP.
    // A second fresh observation must see the recorded answer.
    steps.push({ ...steps.at(-1), op: "assert_observed" });
    await page.waitForTimeout(1000);
    await Promise.all(pending);
    const documentRecords = [...records.values()].filter(r => r.resource_type === "document" && r.status === 200);
    const terminal = [...documentRecords].reverse().find(r => r.url === gold.final_url)
      || documentRecords.find(r => r.url === entryDocumentUrl);
    if (!terminal) throw new Error("route has no captured entry/terminal document response");
    gold.final_method = terminal.method;
    gold.final_body_sha256 = terminal.request_body_sha256;
    gold.receipt_url = terminal.url;
    gold.receipt_method = terminal.method;
    gold.receipt_body_sha256 = terminal.request_body_sha256;
    const data = { entry_url: recipe.entry_url, records: [...records.values()].sort((a,b) => JSON.stringify([a.method,a.url,a.request_body_sha256]).localeCompare(JSON.stringify([b.method,b.url,b.request_body_sha256]))), gold, steps, robots, live_variants: conflicts };
    fs.writeFileSync(output, JSON.stringify(data));
  } finally { await browser.close(); }
}
main().catch(error => { console.error(error.stack || String(error)); process.exitCode = 1; });
