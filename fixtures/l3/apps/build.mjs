// Pinned esbuild; no timestamps, absolute paths, sourcemaps, CDN, or build IDs.
import {build} from 'esbuild';
import {readFile, writeFile, mkdir} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root = path.dirname(fileURLToPath(import.meta.url));
const check = process.argv.includes('--check');
const apps = {shop: 'react', inventory: 'vue', forum: 'react', mail: 'vue', calendar: 'react', travel: 'vue', helpdesk: 'react'};
const titles = {shop: 'Trail Supply', inventory: 'Stockroom', forum: 'Civic Square', mail: 'Postbox', calendar: 'Teamweek', travel: 'Wayfinder', helpdesk: 'Service Desk'};
const products = new Map();
async function bundle(entry, outfile) {
  const result = await build({absWorkingDir: root, entryPoints: [entry], bundle: true,
    minify: true, format: 'esm', target: ['chrome120'], platform: 'browser',
    write: false, outfile, legalComments: 'eof', charset: 'utf8',
    alias: {vue: 'vue/dist/vue.runtime.esm-bundler.js'},
    define: {'process.env.NODE_ENV': '"production"', __VUE_OPTIONS_API__: 'false',
      __VUE_PROD_DEVTOOLS__: 'false', __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: 'false'}});
  products.set(outfile, result.outputFiles[0].contents);
}
const stylesheet = await readFile(path.join(root, 'shared/style.css'));
for (const name of ['react', 'react-dom', 'scheduler', 'vue', '@vue/runtime-core', '@vue/runtime-dom', '@vue/reactivity', '@vue/shared']) {
  products.set(`licenses/${name.replaceAll('/', '__')}.txt`, await readFile(path.join(root, 'node_modules', name, 'LICENSE')));
}
for (const [name, file] of [['esbuild', 'LICENSE.md'], ['playwright-core', 'LICENSE'], ['playwright-core-NOTICE', 'NOTICE']]) {
  const directory = name.startsWith('playwright') ? 'playwright-core' : name;
  products.set(`licenses/${name}.txt`, await readFile(path.join(root, 'node_modules', directory, file)));
}
for (const [app, framework] of Object.entries(apps)) {
  await bundle(`${app}/src/app.${framework === 'react' ? 'jsx' : 'js'}`, `${app}/production/app.js`);
  const html = `<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>${titles[app]}</title><link rel="icon" href="data:,"><link rel="stylesheet" href="/__l3__/apps/${app}/style.css"><script type="module" src="/__l3__/apps/${app}/app.js"></script></head><body><div id="app"></div></body></html>\n`;
  products.set(`${app}/production/index.html`, Buffer.from(html));
  products.set(`${app}/production/style.css`, stylesheet);
}
await bundle('shared/context.js', 'production/context.js');
products.set('production/style.css', stylesheet);
const hashes = {};
for (const [name, bytes] of [...products.entries()].sort(([a], [b]) => a.localeCompare(b, 'en'))) {
  hashes[name] = createHash('sha256').update(bytes).digest('hex');
}
products.set('build-lock.json', Buffer.from(JSON.stringify({schema_version: 1, framework_pins: JSON.parse(await readFile(path.join(root, 'package.json'), 'utf8')).dependencies, files: hashes}, null, 2) + '\n'));
let differences = 0;
for (const [name, bytes] of products) {
  const target = path.join(root, name);
  if (check) {
    let existing;
    try {existing = await readFile(target);} catch {existing = Buffer.alloc(0);}
    if (!Buffer.from(bytes).equals(existing)) {process.stderr.write(`Stale production file: ${name}\n`); differences++;}
  } else {
    await mkdir(path.dirname(target), {recursive: true});
    await writeFile(target, bytes);
  }
}
if (differences) process.exitCode = 1;
else process.stdout.write(`${check ? 'Verified' : 'Built'} ${Object.keys(apps).length} frozen apps (${products.size} files)\n`);
