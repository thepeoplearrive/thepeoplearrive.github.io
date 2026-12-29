// Reader behavior on /start-reading/ and /book-club/.
//
// Usage: node _tests/reader_interactions.mjs <site-root>
//
// Offline: external requests are blocked, no form is submitted, no email is sent.
import { createRequire } from 'node:module';
import assert from 'node:assert/strict';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';

const require = createRequire(import.meta.url);
function loadPlaywright() {
  for (const c of ['playwright', '/opt/node22/lib/node_modules/playwright']) { try { return require(c); } catch {} }
  throw new Error('playwright not found; install it or set NODE_PATH');
}
const { chromium } = loadPlaywright();
const siteRoot = path.resolve(process.argv[2] || '.');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript', '.webp': 'image/webp', '.png': 'image/png' };
const IMAGE_DELAY = 1500;

const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://x');
  let file = path.join(siteRoot, decodeURIComponent(url.pathname));
  if (!file.startsWith(siteRoot)) { res.writeHead(403); return res.end(); }
  if (file.endsWith(path.sep)) file = path.join(file, 'index.html');
  if (!fs.existsSync(file)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'content-type': TYPES[path.extname(file)] || 'application/octet-stream' });
  res.end(fs.readFileSync(file));
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const base = `http://127.0.0.1:${server.address().port}`;
const browser = await chromium.launch({ executablePath: process.env.BROWSER_EXECUTABLE_PATH || undefined });

async function open(url, { slowImages = false, ...options } = {}) {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, ...options });
  const page = await ctx.newPage();
  await page.route('**/*', async route => {
    const u = route.request().url();
    if (!u.startsWith(base)) return route.abort();
    if (slowImages && /\/img\/(crate|sign)/.test(u)) await new Promise(r => setTimeout(r, IMAGE_DELAY));
    return route.continue().catch(() => {});
  });
  await page.goto(base + url, { waitUntil: slowImages ? 'domcontentloaded' : 'load' });
  if (options.javaScriptEnabled !== false) await page.waitForSelector('html.js', { state: 'attached' });
  return page;
}
const settle = page => page.waitForTimeout(250);
const loaded = async page => { await page.waitForLoadState('load'); await settle(page); };
const scrollY = page => page.evaluate(() => Math.round(window.scrollY));

const tests = [];
const test = (name, run) => tests.push([name, run]);

for (const [url, field] of [['/book-club/', '#note-crate'], ['/book-club/#guide-crate', '#note-crate'], ['/book-club/#guide-sign', '#note-sign']]) {
  test(`${url}: a typed answer survives slow images`, async () => {
    const page = await open(url, { slowImages: true });
    await page.locator(field).click();
    await page.keyboard.type('We would split it');
    const before = await scrollY(page);
    assert.equal(await page.evaluate(() => document.readyState), 'interactive', 'typed before load finished');
    await loaded(page);
    assert.equal(await page.locator(field).inputValue(), 'We would split it');
    assert.equal(await scrollY(page), before);
    assert.equal(await page.evaluate(() => document.activeElement.id), field.slice(1));
    if (field === '#note-sign') assert.equal(await page.locator('#line-on-door').textContent(), 'We would split it');
    return page;
  });
}
for (const scene of ['crate', 'sign']) {
  for (const [how, scroll] of [
    ['wheel', async page => { await page.mouse.move(200, 400); await page.mouse.wheel(0, 700); }],
    ['script or scroll bar', page => page.evaluate(() => window.scrollBy(0, 700))],
  ]) test(`/start-reading/#read-${scene}: slow images do not undo scrolling (${how})`, async () => {
    const page = await open(`/start-reading/#read-${scene}`, { slowImages: true });
    await scroll(page);
    await settle(page);
    const before = await scrollY(page);
    assert.equal(await page.evaluate(() => document.readyState), 'interactive', 'scrolled before load finished');
    await loaded(page);
    assert.equal(await scrollY(page), before);
    return page;
  });
  for (const slowImages of [false, true]) test(`/start-reading/#read-${scene}: arrival shows the scene choices${slowImages ? ', slow images' : ''}`, async () => {
    const page = await open(`/start-reading/#read-${scene}`, { slowImages });
    await loaded(page);
    const top = await page.locator('.choose').evaluate(n => n.getBoundingClientRect().top);
    assert.ok(top >= 0 && top < 100, `choices at ${top}`);
    assert.equal(await page.locator(`#read-${scene}`).isVisible(), true);
    return page;
  });
}

// Some browsers jump to the scene after the script's own correction has run. Holding back
// animation frames leaves the browser's jump as the last word, every time.
for (const [url, wanted] of [['/start-reading/#read-crate', 'choices'], ['/start-reading/#read-sign', 'choices'], ['/book-club/#guide-crate', 'top'], ['/book-club/#guide-sign', 'top']]) {
  for (const viewport of [{ width: 375, height: 812 }, { width: 1280, height: 800 }]) {
    test(`${url} at ${viewport.width}: the browser's own jump lands in the right place`, async () => {
      const page = await open('/', { viewport });
      await page.addInitScript(() => { window.requestAnimationFrame = () => 0; });
      await page.goto(base + url, { waitUntil: 'load' });
      await settle(page);
      if (wanted === 'top') assert.equal(await scrollY(page), 0);
      else {
        const top = await page.locator('.choose').evaluate(n => n.getBoundingClientRect().top);
        assert.ok(top >= 0 && top < 100, `choices at ${top}`);
      }
      return page;
    });
  }
}

// Enter on the bottom link and on the tabs, both routes, both directions.
for (const [url, prefix] of [['/start-reading/', 'read'], ['/book-club/', 'guide']]) {
  for (const [from, to] of [['crate', 'sign'], ['sign', 'crate']]) {
    for (const control of ['.turn', '.choices a[data-scene="TO"]']) {
      test(`${url} ${from} to ${to}: Enter on ${control === '.turn' ? 'the bottom link' : 'the tab'} keeps visible focus`, async () => {
        const page = await open(`${url}#${prefix}-${from}`);
        await settle(page);
        const link = control === '.turn' ? page.locator(`#${prefix}-${from} .turn`) : page.locator(control.replace('TO', to));
        await page.keyboard.press('Tab');
        await link.focus();
        // Leave a tab only partly in view, the case that used to lose focus.
        if (control !== '.turn') await link.evaluate(n => window.scrollBy(0, n.getBoundingClientRect().top + 10));
        await page.keyboard.press('Enter');
        await settle(page);
        const now = await page.evaluate(() => {
          const el = document.activeElement, cs = getComputedStyle(el), r = el.getBoundingClientRect();
          return { scene: el.dataset.scene, current: el.getAttribute('aria-current'), style: cs.outlineStyle, width: parseFloat(cs.outlineWidth), seen: r.top >= 0 && r.bottom <= innerHeight };
        });
        assert.deepEqual(now, { scene: to, current: 'true', style: 'solid', width: 3, seen: true });
        assert.equal(await page.locator(`#${prefix}-${to}`).isVisible(), true);
        assert.equal(await page.locator(`#${prefix}-${from}`).isVisible(), false);
        await page.goBack();
        await settle(page);
        assert.equal(await page.locator(`#${prefix}-${from}`).isVisible(), true, 'Back returns the earlier scene');
        return page;
      });
    }
  }
}

test('leaving for the excerpt and coming back clears the answer, as the tip says', async () => {
  const page = await open('/book-club/#guide-crate');
  await page.locator('#note-crate').fill('Ten families');
  assert.match(await page.locator('#tip-crate').textContent(), /clears when you leave or reload/);
  await page.locator('#guide-crate').getByText('Read the full scene excerpt').click();
  await page.waitForURL('**/start-reading/#read-crate');
  await page.goBack();
  await page.waitForURL('**/book-club/#guide-crate');
  await settle(page);
  assert.equal(await page.locator('#note-crate').inputValue(), '');
  return page;
});

for (const javaScriptEnabled of [true, false]) {
  for (const [scene, text] of [['crate', 'y'.repeat(8).concat(' ').repeat(26).trim()], ['sign', 'Leave your number and I will call.']]) {
    test(`print ${scene}: the answer shows with scripts ${javaScriptEnabled ? 'on' : 'off'}`, async () => {
      const page = await open(`/book-club/#guide-${scene}`, { javaScriptEnabled, viewport: { width: 700, height: 900 } });
      await page.locator(`#note-${scene}`).fill(text);
      await page.emulateMedia({ media: 'print' });
      const field = page.locator(`#note-${scene}`), hand = page.locator(`#guide-${scene} .hand`);
      assert.equal(await field.isVisible(), !javaScriptEnabled);
      assert.equal(await hand.isVisible(), javaScriptEnabled);
      if (javaScriptEnabled) assert.equal(await hand.textContent(), text);
      else {
        assert.equal(await field.inputValue(), text);
        assert.ok(await field.evaluate(n => n.scrollHeight <= n.clientHeight + 1), 'the whole answer fits');
      }
      assert.equal(await page.locator(`#guide-${scene} .interactive`).isVisible(), false);
      return page;
    });
  }
}

const results = [];
const queue = tests.slice();
await Promise.all(Array.from({ length: 4 }, async () => {
  for (let item; (item = queue.shift());) {
    const [name, run] = item;
    try { await (await run()).context().close(); results.push([name, null]); }
    catch (error) { results.push([name, error]); }
  }
}));
await browser.close();
server.close();
const failed = results.filter(([, error]) => error);
for (const [name, error] of failed) console.error(`FAIL ${name}\n     ${String(error.message).split('\n').slice(0, 12).join('\n     ')}`);
console.log(`Reader interactions: ${results.length - failed.length} of ${results.length} passed.`);
process.exit(failed.length ? 1 : 0);
