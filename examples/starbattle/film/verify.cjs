// SPDX-License-Identifier: Apache-2.0
// Exercise the deliverable directly from disk with networking disabled.
const {chromium}=require('playwright');
const {pathToFileURL}=require('node:url');
const {resolve}=require('node:path');
const assert=require('node:assert/strict');

async function verify(file) {
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined,
    headless:true,args:['--enable-gpu','--use-gl=angle']});
  try {
    const page=await browser.newPage({viewport:{width:1280,height:800},hasTouch:true});
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push(r.url());});
    // Observe the same worker responses the player receives without modifying them.
    await page.addInitScript(()=>{
      window.Worker=class extends Worker{
        constructor(...args){
          super(...args);
          this.addEventListener('message',e=>{window.lastTrial=e.data;});
        }
      };
    });
    await page.context().setOffline(true);
    await page.goto(pathToFileURL(resolve(file)).href);
    const wait=fn=>page.waitForFunction(fn,null,{timeout:30000});
    const click=id=>page.locator('#'+id).click();
    const text=id=>page.locator('#'+id).textContent();
    const sizes=[320,390,610,612,768,1024,1366];
    async function layout(board){
      for(const width of sizes){
        await page.setViewportSize({width,height:844});
        await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))));
        const result=await page.evaluate(board=>{
          const issues=[];
          if(document.documentElement.scrollWidth>innerWidth)issues.push('Horizontal overflow');
          const rect=id=>document.getElementById(id).getBoundingClientRect();
          for(const button of document.querySelectorAll('button:not([hidden])')){
            const r=button.getBoundingClientRect();
            if(!r.width)continue;
            if(r.left<0||r.right>innerWidth+1||button.scrollWidth>button.clientWidth+1)
              issues.push('Clipped '+button.id);
          }
          if(board){
            // Sample across the visible portion of the canvas, including on phones.
            const stage=rect('stage'),screen=rect('screen'),seen=new Set();
            for(let y=stage.top;y<stage.bottom;y+=5)
              for(let x=stage.left;x<stage.right/2+(innerWidth<=610?stage.width/2:0);x+=5)
                seen.add(window.screening.hit((x-screen.left)/screen.width,(y-screen.top)/screen.height));
            seen.delete(-1);
            if(seen.size!==121)issues.push('Only '+seen.size+' squares accessible');
          }
          return issues;
        },board);
        assert.deepEqual(result,[],width+'px '+result.join(', '));
      }
    }
    await wait(()=>!!window.screening||window.failed);
    assert.equal(await page.evaluate(()=>window.failed),undefined);
    await layout(false);
    await click('play');
    await wait(()=>document.querySelector('audio').currentTime>1);
    await click('play');
    assert.match(await text('reader'),/impersonate another chip/);
    assert(await page.evaluate(()=>document.querySelector('audio').paused));
    await click('cc');
    assert.equal(await text('reader'),'');
    await click('cc');
    await page.locator('#chapter').selectOption('8');
    await page.locator('#progress').focus();
    await page.keyboard.press('ArrowRight');
    assert.ok(Math.abs(await page.evaluate(()=>document.querySelector('audio').currentTime)-42.47)<.05);
    const scriptChecks=await page.evaluate(()=>{
      const {timing}=JSON.parse(document.querySelector('#bundle').textContent);
      const seek=document.querySelector('#progress'),reader=document.querySelector('#reader');
      return timing.cues.map(([a,b,s])=>{
        seek.value=(a+b)/2;
        seek.dispatchEvent(new Event('input'));
        return reader.textContent===s.replace('\n',' ');
      });
    });
    assert.equal(scriptChecks.length,24);
    assert(scriptChecks.every(Boolean));
    await click('try');
    let checked=0;
    async function compare(original,copy=original,first=-1){
      await wait(()=>document.querySelector('#copy').textContent!=='…'||/stopped/.test(document.querySelector('#liveStatus').textContent));
      const msg=await text('liveStatus');
      assert.equal(await text('original'),original,msg);
      assert.equal(await text('copy'),copy,msg);
      const evaluation=await page.evaluate(()=>{
        const {frames,result:r}=window.lastTrial;
        const stride=8425+4096;
        const value=r.fault?new DataView(frames.buffer).getUint32(stride*128+8425+(512+r.fault.row)*4,true):null;
        return {first:r.source.findIndex((v,i)=>r.copy[i]!==v),edges:r.source.length,bytes:frames.length,
          wordCorrect:!r.fault||value===r.fault.after};
      });
      assert.deepEqual(evaluation,{first,edges:156,bytes:(8425+4096)*156,wordCorrect:true});
      checked++;
    }
    const hint='TWO"NOT TOUCH',win='(* TWO STARS *)';
    await compare(hint);
    await layout(true);
    await click('flip');
    await compare(hint,'TWO NOT TOUCH',128);
    assert.match(await text('liveStatus'),/Clock 129/);
    await click('flip');
    await compare(hint);
    await click('win');
    await compare(win);
    await click('flip');
    await compare(win,')* TWO STARS *)',125);
    await click('flip');
    await compare(win);
    await click('clear');
    await compare('EMPTY SKY');
    await page.setViewportSize({width:390,height:844});
    await page.touchscreen.tap(195,180);
    await compare('TRY AGAIN');
    await page.locator('#screen').focus();
    await page.keyboard.press('ArrowRight');
    await page.keyboard.press('Space');
    await compare('TRY AGAIN');
    await page.evaluate(()=>{for(const id of ['clear','hint','flip','clear','flip','win'])document.getElementById(id).click();});
    await compare(win);
    await click('back');
    await click('play');
    await wait(()=>document.querySelector('audio').ended);
    assert.match(await text('play'),/Replay/);
    await click('play');
    await wait(()=>document.querySelector('audio').currentTime<2&&!document.querySelector('audio').paused);
    assert.deepEqual(errors,[]);
    console.log('Passed offline playback, 24 cues, CC, seek and replay,',sizes.length,'widths,',
      checked,'live comparisons, touch, keyboard and rapid edits.');
  } finally {await browser.close();}
}
verify(process.argv[2]).catch(e=>{console.error(e);process.exitCode=1;});
