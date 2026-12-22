// SPDX-License-Identifier: Apache-2.0
// Serve the local bundle through Playwright's request interception. No server,
// account, video download or external connection is needed.
const assert = require('node:assert/strict');
const path = require('node:path');
const {chromium} = require('playwright');

const root = 'https://proteus.test/';
const dist = path.join(__dirname, 'dist');
async function intercept(route) {
  const url = new URL(route.request().url());
  if (url.origin !== new URL(root).origin) return route.abort();
  const name = url.pathname.slice(1) || 'index.html';
  if (name === 'stand-in.mp4') return route.fulfill({status:404, body:''});
  return route.fulfill({path:path.join(dist, name)});
}

// Read the canvas back in the same task as the draw, before it is cleared.
const picture = frame => frame.evaluate(() => {
  draw();
  const {width, height} = canvas, px = new Uint8Array(width * height * 4);
  gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, px);
  let lit = 0, sum = 0;
  for (let i = 0; i < px.length; i += 4) {
    if (px[i] + px[i+1] + px[i+2] > 150) lit++;
    sum = (sum * 31 + px[i] + px[i+1] * 3 + px[i+2] * 7) >>> 0;
  }
  return {lit: lit / (width * height), sum};
});

// The 3D viewer, embedded or on its own page.
async function checkChip(frame) {
  await frame.locator('#status:empty').waitFor({state:'attached'});
  assert.equal(await frame.locator('#layer-regs b').textContent(), '2,114');
  assert.equal(await frame.locator('#layer-sram b').textContent(), '2');
  assert.ok(await frame.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  const whole = await picture(frame);
  assert.ok(whole.lit > .08, 'the chip is not visible');
  await frame.locator('#layer-m3').click();
  assert.notEqual((await picture(frame)).sum, whole.sum, 'hiding a layer changed nothing');
  await frame.locator('#layer-m3').click();
  assert.equal((await picture(frame)).sum, whole.sum);
  await frame.locator('#viewClose').click();
  assert.equal(await frame.locator('#heightOut').textContent(), '3× real');
  assert.ok((await picture(frame)).lit > .3, 'the close-up is empty');
}

async function check(browser, width, height) {
  const phone = width < 500;
  const context = await browser.newContext({
    viewport:{width,height}, isMobile:phone, hasTouch:phone, reducedMotion:'reduce'
  });
  await context.route('**/*', intercept);
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.setDefaultTimeout(15000);
  const click = selector => page.locator(selector).click();
  const visible = selector => page.locator(selector).waitFor({state:'visible'});
  const fits = async () => assert.ok(await page.evaluate(() =>
    document.documentElement.scrollWidth <= innerWidth + 1), 'horizontal overflow');
  try {
    await page.goto(root);
    await visible('.cap.ready');
    await page.evaluate(() => document.fonts.ready);
    assert.equal(await page.locator('.photo').evaluate(img => img.naturalWidth), 1536);
    assert.equal(await page.locator('#die-small').getAttribute('src'), null);
    await fits();
    if (width <= 800) {
      await click('#menu');
      await visible('#nav');
      await page.keyboard.press('Escape');
      assert.ok(await page.locator('#nav').isHidden());
    }
    await click('.cap');
    await visible('#die-mode[aria-pressed=true]');
    await page.locator('#die-small').evaluate(img => img.decode());
    await click('#enlarge');
    await page.locator('#layout-full').evaluate(img => img.decode());
    await click('#zoom');
    assert.ok(await page.locator('.layout-image').evaluate(el => el.scrollWidth > el.clientWidth));
    await page.keyboard.press('Escape');
    assert.ok(await page.locator('#inspector').isHidden());
    await click('#package-mode');
    await visible('#package-mode[aria-pressed=true]');
    assert.equal(await page.locator('#chip-view iframe').count(), 0);
    await click('#open-3d');
    assert.equal(new URL(page.url()).hash, '#chip');
    await visible('#chip-view iframe');
    const embedded = await (await page.locator('#chip-view iframe').elementHandle()).contentFrame();
    await embedded.waitForLoadState();
    assert.ok(await embedded.locator('header').isHidden());
    await checkChip(embedded);
    await fits();
    await click('#play');
    await visible('#missing');
    await click('#exit-film');
    const pair = () => page.locator('#talk tr').evaluateAll(rows => rows.map(row =>
      [...row.cells].map(cell => cell.textContent)));
    const first = await pair();
    assert.equal(first.length, 11);
    assert.deepEqual(first[10], ['11', '10 2D 31', 'FF 00 09', 'FF FF FF']);
    assert.ok(first.slice(0, 10).every(row => row[2] === row[3]), 'a difference before the one flagged');
    assert.equal(await page.textContent('#caught'), 'Caught in transaction 11');
    assert.ok(await page.evaluate(() => document.querySelector('.talk').getBoundingClientRect().right <=
      document.getElementById('pair').getBoundingClientRect().right - 12), 'the table leaves its panel');
    await click('#teach');
    assert.ok((await pair()).every(row => row[2] === row[3]), 'the corrected copy still differs');
    assert.equal(await page.textContent('#caught'), 'No difference');
    await click('#teach');
    assert.deepEqual(await pair(), first);
    await click('.calls a');
    assert.equal(new URL(page.url()).hash, '#try');
    for (const [bits, letter] of [['01001011','K'], ['01001010','J']]) {
      await click('#change');
      assert.equal(await page.textContent('#signal'), bits);
      assert.equal(await page.textContent('#copy'), letter + 'ANE ST.');
    }
    for (const demo of ['race','learn']) {
      await click('.demo.' + demo);
      await visible('#advance:enabled');
      await fits();
      await click('.brand .home');
      await visible('.cap.ready');
    }
    await click('.chip .meta a');
    await page.waitForURL('**/chip.html');
    await checkChip(page.mainFrame());
    await click('h1 a');
    await visible('.cap.ready');
    await page.goto(root + '#explore');
    await visible('#sandbox #offset');
    assert.equal(new URL(page.url()).hash, '#explore');
    assert.deepEqual(errors, []);
    console.log('Passed', width, height, 'lid, zoom, 3D layout, side-by-side run, offline fallback, bit readout and demo routes');
  } finally {
    await context.close();
  }
}

async function main() {
  const browser = await chromium.launch({channel:process.env.CHROME_CHANNEL,
    args:['--enable-unsafe-swiftshader']});
  try {
    for (const [w,h] of [[1440,900], [820,900], [768,1024], [390,844], [320,700]]) {
      await check(browser,w,h);
    }
  } finally {
    await browser.close();
  }
}
main().catch(e => {console.error(e);process.exitCode = 1;});
