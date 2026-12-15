'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {chromium} = require('playwright-core');
const {runOracle} = require('../../runner/scripts/lib/l3_oracle');
const {playwrightHooks} = require('../../runner/scripts/lib/l3_drivers');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const spec = payload.spec;

async function main() {
  const browser = await chromium.launch({executablePath: payload.chrome, headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage']});
  const artifacts = fs.mkdtempSync(path.join(os.tmpdir(), 'miniwob-regression-'));
  const errors = [];
  const config = {protocol: 'l3_oracle/1', step_timeout_ms: 3000,
    diagnostics: spec.diagnostics, perf: spec.perf};
  async function attempt(session, fallback, delivery) {
    const context = await browser.newContext();
    try {
      if (fallback !== null) await context.addInitScript(fallback => {
        const random = Math.random;
        window.libraryDraws = 0;
        Math.random = function () { window.libraryDraws++; return random(); };
        if (fallback) for (const proto of [Document.prototype, Element.prototype]) {
          for (const method of ['querySelectorAll', 'matches', 'getElementsByClassName']) {
            const original = proto[method];
            if (original) proto[method] = function (...args) { return original.apply(this, args); };
          }
        }
      }, fallback);
      const page = await context.newPage();
      page.on('pageerror', error => errors.push(error.message));
      let release, received;
      const hold = new Promise(resolve => { release = resolve; });
      const request = new Promise(resolve => { received = resolve; });
      if (delivery) await page.route('**/__l3__/miniwob/outcome?*', async route => {
        received();
        await hold;
        if (delivery === 'failed') await route.abort();
        else await route.continue();
      });
      const url = new URL(spec.env.url, payload.base);
      url.searchParams.set('session', session);
      url.searchParams.set('seed', spec.env.seed);
      const hooks = playwrightHooks(browser, async () => page, url.href);
      const act = hooks.act;
      let goal;
      hooks.act = async (...args) => {
        if (payload.mode.startsWith('terminal') && args[0].target?.name === 'Terminal command') {
          const state = await page.getByRole('textbox', {name: 'Terminal command'}).evaluate(el => {
            const box = el.getBoundingClientRect();
            return {width: box.width, height: box.height, opacity: getComputedStyle(el).opacity,
              hit: document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2) === el,
              prompt: el.parentElement.classList.contains('l3-terminal-prompt')};
          });
          assert.ok(state.width > 1 && state.height > 1 && state.hit && state.prompt);
          assert.equal(state.opacity, '1');
          if (payload.mode === 'terminal_typing' && args[0].op === 'fill') {
            // MCP fills this input by typing individual native characters.
            await page.locator(`aria-ref=${args[1].ref}`).pressSequentially(args[0].value,
              {timeout: args[2].remaining()});
            return;
          }
        }
        if (payload.mode === 'autocomplete' && args[0].target?.role === 'option') {
          const cdp = await context.newCDPSession(page);
          try {
            const tree = await cdp.send('Accessibility.getFullAXTree');
            assert.ok(tree.nodes.some(n => n.role?.value === 'option' && n.name?.value === args[0].target.name),
              'Autocomplete choice must be an option in the real AX tree');
          } finally { await cdp.detach(); }
        }
        await act(...args);
        if (args[0].target?.name === 'Start episode') goal = await page.evaluate(() => ({
          query: document.getElementById('query').textContent,
          qsa: window.jQuery ? $.find.support.qsa : null, draws: window.libraryDraws,
        }));
      };
      let finished = false;
      const oracle = runOracle(config, spec.steps, hooks, artifacts, performance.now() + 20000)
        .then(result => { finished = true; return result; });
      if (delivery) {
        await request;
        // The real outcome is held before reaching the core HTTP dispatcher.
        await new Promise(resolve => setTimeout(resolve, 200));
        assert.equal(finished, false);
        assert.equal(await page.getByRole('status', {name: 'Outcome recorded'}).count(), 0);
        const state = await fetch(payload.base + '/__l3__/state?session=' + session).then(r => r.json());
        assert.deepEqual(state.submissions, []);
        release();
      }
      const result = await oracle;
      const state = await fetch(payload.base + '/__l3__/state?session=' + session).then(r => r.json());
      if (delivery === 'failed') {
        assert.equal(result.oracle_break.index, spec.steps.length - 1);
        assert.deepEqual(state.submissions, []);
      } else {
        assert.equal(result.oracle_break, null, JSON.stringify(result.oracle_break));
        assert.equal(result.in_page_reward, 1);
        assert.equal(state.submissions.length, 1);
        assert.equal(state.submissions[0].server_success, true);
      }
      return {goal, receipt: state.submissions[0]};
    } finally { await context.close(); }
  }
  try {
    if (payload.mode === 'randomness') {
      const native = await attempt('regression-native', false, null);
      const fallback = await attempt('regression-sizzle', true, null);
      assert.equal(native.goal.qsa, true);
      assert.equal(fallback.goal.qsa, false);
      assert.ok(fallback.goal.draws > native.goal.draws);
      assert.equal(native.goal.query, fallback.goal.query);
      assert.deepEqual(native.receipt.submission, fallback.receipt.submission);
      assert.ok(native.goal.query.includes('elementum.'));
    } else await attempt('regression-delivery', null,
      payload.mode === 'autocomplete' || payload.mode.startsWith('terminal') ? null : payload.mode);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
    fs.rmSync(artifacts, {recursive: true, force: true});
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
