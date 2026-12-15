// SPDX-License-Identifier: Apache-2.0
// Optional end-to-end exercise. All inputs are local, including the worker.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const {pathToFileURL} = require('node:url');
const {resolve} = require('node:path');
const {readFileSync} = require('node:fs');

async function run() {
  const browser=await chromium.launch({headless:true,channel:process.env.CHROME_CHANNEL||undefined});
  try {
    const page=await browser.newPage({viewport:{width:1280,height:720},acceptDownloads:true});
    const issues=[];
    page.on('pageerror',e=>issues.push(e.message));
    page.on('request',r=>{ if (/^https?:/.test(r.url())) issues.push(r.url()); });
    await page.context().setOffline(true);
    await page.goto(pathToFileURL(resolve(process.argv[2] || __dirname+'/index.html')).href);
    const click=selector=>page.locator(selector).click();
    const value=selector=>page.locator(selector).innerText();
    const wait=condition=>page.waitForFunction(condition,null,{timeout:30000});
    const ready=()=>wait(()=>!document.querySelector('#test').hidden && !document.querySelector('#signals').disabled);
    const read=async (text,expected=text)=>{
      await ready();
      assert.equal(await value('#original'),text);
      assert.equal(await value('#proteus'),expected);
    };
    assert.equal(await page.locator('.cell').count(),121);
    assert.equal(await page.locator('.cell.on').count(),22);
    await click('#main');
    await wait(()=>document.querySelector('#tries').textContent==='2,212');
    await click('#main');
    assert.equal(await value('#main'),'Play');
    await click('#alt');
    await wait(()=>document.querySelector('#pairs').textContent==='420');
    assert.equal(await value('#groups'),'11');
    await click('#alt');
    await wait(()=>document.querySelector('#row-count').textContent==='427 / 512 rows');
    assert.equal(await page.locator('#memory .learned').count(),121);
    await click('#alt');
    await read('(* TWO STARS *)');
    await click('#alt');
    await read('TWO"NOT TOUCH');
    await click('#alt');
    await read('TWO"NOT TOUCH','TWO NOT TOUCH');
    assert.match(await value('#verdict'),/clock 129/);
    await click('#signals');
    assert.match(await value('#change'),/row 353/);
    assert.equal(await value('#selected'),'129 of 156');
    await page.locator('#clock').focus();
    await page.keyboard.press('Home');
    assert.equal(await value('#selected'),'1 of 156');
    const file=page.waitForEvent('download');
    await click('#save');
    const saved=JSON.parse(readFileSync(await (await file).path(),'utf8'));
    assert.equal(saved.firstDifferenceClock,129);
    assert.equal(saved.original[128],34);
    assert.equal(saved.proteus[128],32);
    await page.keyboard.press('Escape');
    await click('#alt');
    await read('TWO"NOT TOUCH');
    for (const width of [320,375,390,600,768,1024,1440]) {
      await page.setViewportSize({width,height:844});
      const clipped=await page.evaluate(()=>[...document.querySelectorAll('button,output,.readouts>div,header,#verdict,#chapters,body')]
        .filter(e=>e.clientWidth && e.scrollWidth>e.clientWidth+1).map(e=>e.id||e.className));
      assert.deepEqual(clipped,[],'overflow at '+width+'px in '+clipped);
    }
    await page.setViewportSize({width:390,height:844});
    await click('[data-board=empty]');
    await read('EMPTY SKY');
    await click('[data-board=full]');
    await read('BIG BANG');
    await click('[data-board=winner]');
    // Queue two edits behind a running board, then settle on only the last.
    await page.evaluate(()=>{for (const n of [0,1,2]) document.querySelectorAll('.cell')[n].click();});
    assert.equal(await value('#original'),'…');
    assert.equal(await page.locator('#signals').isDisabled(),true);
    await read('TRY AGAIN');
    await click('[data-board=random]');
    await ready();
    assert.equal(await page.locator('.cell.on').count(),22);
    await click('[data-board=winner]');
    await read('(* TWO STARS *)');
    await page.locator('.cell').first().focus();
    await page.keyboard.press('ArrowRight');
    await page.keyboard.press('Enter');
    await read('TRY AGAIN');
    await click('#main');
    await read('TRY AGAIN','URY AGAIN');
    await click('#main');
    await read('TRY AGAIN');
    await click('#reset');
    await click('#alt');
    await read('(* TWO STARS *)');
    await click('#about');
    assert.equal(await value('#dialog-title'),'How it works');
    await click('#close');
    await click('#reset');
    assert.equal(await value('#main'),'Play demo');
    assert.deepEqual(issues,[]);
    console.log('Six chapters, seven widths, five presets, rapid edits, keyboard, fault, repair, export and restart passed offline.');
  } finally {
    await browser.close();
  }
}
run().catch(error=>{console.error(error);process.exitCode=1;});
