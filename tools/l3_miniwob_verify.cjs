/* Development smoke tool; formal qualification uses runner.run and its adapters. */
'use strict';
const fs = require('node:fs');
const crypto = require('node:crypto');
const {chromium} = require('playwright-core');
const {runOracle} = require('../runner/scripts/lib/l3_oracle');
const {playwrightHooks} = require('../runner/scripts/lib/l3_drivers');

async function main() {
  const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
  const browser = await chromium.launch({executablePath: payload.chrome, headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage'], env: {...process.env, TZ: 'UTC'}});
  try {
    for (const attempt of payload.attempts) {
      const spec = attempt.spec;
      const context = await browser.newContext({locale: 'en-US', timezoneId: 'UTC', viewport: {width: 1280, height: 900}});
      try {
        const page = await context.newPage();
        const pageErrors = [], requests = [];
        page.on('pageerror', e => pageErrors.push(e.message));
        page.on('requestfailed', r => requests.push({url: r.url(), error: r.failure()?.errorText}));
        let row = {episode_id: spec.episode_id, attempt: attempt.attempt, session: attempt.session, ok: false};
        const start = performance.now();
        try {
          const url = new URL(spec.env.url, payload.base_url);
          url.searchParams.set('seed', spec.env.seed);
          url.searchParams.set('session', attempt.session);
          const config = {protocol: 'l3_oracle/1', diagnostics: spec.diagnostics,
            step_timeout_ms: spec.timeouts.step_ms, perf: spec.perf};
          const observed = await runOracle(config, spec.steps,
            playwrightHooks(browser, async () => page, url.href), payload.artifact_dir,
            performance.now() + spec.timeouts.episode_ms);
          if (observed.oracle_break) throw Object.assign(new Error(observed.oracle_break.detail), {step: observed.oracle_break.index});
          const diagnostic = await page.evaluate(() => ({reward: WOB_RAW_REWARD_GLOBAL, result: window.lexbenchServerResult}));
          row = {...row, ok: diagnostic.result.server_success === true && diagnostic.reward === 1,
            miniwob_reward: diagnostic.reward, server_receipt: diagnostic.result,
            observation_sha256: crypto.createHash('sha256').update(JSON.stringify(observed.step_results)).digest('hex')};
        } catch (e) {
          row.error = String(e.message || e);
          row.step_index = e.step;
          row.step = spec.steps[e.step] || null;
          row.snapshot = await page.locator('body').ariaSnapshot().catch(() => '');
          const image = `${payload.artifact_dir}/${spec.episode_id}-${attempt.attempt}.png`;
          await page.screenshot({path: image, fullPage: true, timeout: 3000}).catch(() => {});
        }
        row.duration_ms = Math.round(performance.now() - start);
        row.page_errors = pageErrors;
        row.request_failures = requests;
        if (pageErrors.length || requests.length) row.ok = false;
        process.stdout.write(JSON.stringify(row) + '\n');
      } finally { await context.close(); }
    }
  } finally { await browser.close(); }
}
main().catch(e => { console.error(e); process.exitCode = 1; });
