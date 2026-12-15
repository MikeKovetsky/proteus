// SPDX-License-Identifier: Apache-2.0
// Test the offline release (including its separately distributed video).
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');

async function test(browser, site, width, height) {
  const context = await browser.newContext({
    viewport: {width, height}, isMobile: width < 500, hasTouch: width < 500,
    offline: true
  });
  const page = await context.newPage();
  const errors = [];
  const text = selector => page.locator(selector).textContent();
  const click = selector => page.locator(selector).click();
  const fits = async () => assert.ok(await page.evaluate(() =>
    document.documentElement.scrollWidth <= window.innerWidth + 1), 'horizontal overflow');
  page.on('pageerror', err => errors.push(err.message));
  page.setDefaultTimeout(12000);
  try {
    await page.goto(pathToFileURL(path.resolve(site, 'swap.html')).href);
    await page.evaluate(() => document.fonts.ready);
    await fits();
    assert.equal(await text('#original'), 'JANE ST.');
    assert.equal(await text('#copy'), 'JANE ST.');
    await click('#play');
    await page.waitForFunction(() => document.querySelector('video').currentTime > 0.2);
    const meta = await page.locator('video').evaluate(v => {
      v.pause();
      v.currentTime = 55.9;
      return [v.duration, v.videoWidth, v.videoHeight];
    });
    assert.deepEqual(meta, [60, 1280, 720]);
    await page.waitForFunction(() => {
      const video = document.querySelector('video');
      return !video.seeking && video.readyState >= 2;
    });
    await click('summary');
    assert.match(await text('#transcript'), /Kane Street/);
    await click('summary');
    await click('#change');
    assert.equal(await text('#copy'), 'KANE ST.');
    assert.match(await text('#verdict'), /transaction 5/);
    assert.equal(await page.locator('.diff').count(), 1);
    await fits();
    await click('#change');
    assert.equal(await text('#copy'), 'JANE ST.');
    assert.match(await text('#verdict'), /3,606/);
    await click('.pins');
    assert.match(await text('#verdict'), /JANE ST/);
    for (const [selector, expected] of [
      ['[data-read="0"]', /locked/], ['[data-read="1"]', /JANE ST/],
      ['[data-read="2"]', /locked/], ['#fault', /Mismatch/], ['#fault', /JANE ST/]
    ]) {
      await click(selector);
      assert.match(await text('#verdict'), expected);
    }
    await fits();
    await page.goBack();
    await click('#change');
    await click('.pins');
    await page.waitForFunction(() => document.querySelector('#verdict')?.textContent.includes('Mismatch'));
    await click('#fault');
    assert.match(await text('#verdict'), /JANE ST/);
    assert.deepEqual(errors, []);
    console.log('Passed', width, height, 'playback, transcript, both traces, fault and repair');
  } finally {
    await context.close();
  }
}

async function main() {
  const site = process.argv[2] || path.resolve(__dirname, '../../trading-floor/dist');
  const browser = await chromium.launch({channel: process.env.CHROME_CHANNEL});
  try {
    for (const [w, h] of [[1380,860], [890,890], [768,1024], [390,844], [320,700]]) {
      await test(browser, site, w, h);
    }
  } finally {
    await browser.close();
  }
}
main().catch(err => { console.error(err); process.exitCode = 1; });
