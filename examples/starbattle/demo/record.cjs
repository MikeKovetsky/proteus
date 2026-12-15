// SPDX-License-Identifier: Apache-2.0
// Capture the real offline app. Let each simulation finish, then advance
// the presentation time deterministically. No network, audio or server.
const {chromium} = require('playwright');
const {resolve} = require('node:path');
const {pathToFileURL} = require('node:url');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const {existsSync} = require('node:fs');

async function record() {
  const fps=24, output=process.argv[2];
  if (!output || existsSync(output)) throw Error('Provide a new output .mp4 path.');
  const browser=await chromium.launch({headless:true,channel:process.env.CHROME_CHANNEL||undefined});
  const encoder=spawn('ffmpeg',['-v','error','-n','-f','image2pipe','-framerate',String(fps),'-i','-',
    '-an','-c:v','libx264','-threads','2','-preset','veryfast','-crf','16','-pix_fmt','yuv420p',
    '-movflags','+faststart','-metadata','title=Proteus · Star Battle',output],{stdio:['pipe','inherit','inherit']});
  const end=once(encoder,'close');
  try {
    const page=await browser.newPage({viewport:{width:1280,height:720},deviceScaleFactor:1.5});
    await page.context().setOffline(true);
    await page.goto(pathToFileURL(resolve(process.argv[3] || __dirname+'/index.html')).href);
    await page.addStyleTag({content:`
      *,*::before,*::after {animation:none!important;transition:none!important}
      .tools,.actions,#caption,.presets,#signals {display:none!important}
      .standalone header {height:66px;padding:5px 0 14px}
      .standalone header::after {content:"BROWSER SIMULATION    /    100 kHz";margin-left:auto;font:500 14px var(--font-mono);letter-spacing:.04em}
      .standalone main {padding:7px 0 12px}
      #lede {font-size:21px;max-width:22.4em}
      #app h1 {font-weight:630}
      .metrics,.memtitle,#memory-key,#verdict {font-size:17px}
      .readouts {font-size:21px}
      .kicker {font-size:14px}
      .status-line {margin-top:15px}
      #app[data-scene="live"] #proteus,#app[data-scene="live"] #original {white-space:pre}
    `});
    await page.evaluate(async()=>{await document.fonts.ready; boot();});
    await page.waitForFunction(()=>!!lab.rows || !!failure);
    const durations=[5.5,6,7.5,6.5,6,7,6,5.5];
    let total=0;
    for (let part=0;part<durations.length;part++) {
      const step=part-1, frames=Math.round(durations[part]*fps);
      await page.evaluate(i=>go(i,false),step);
      if (step>=3) await page.waitForFunction(()=>!!result || !!failure);
      await page.evaluate(i=>{
        if (failure || (i>=3 && result.first!==(i===5?128:-1))) throw Error('Unexpected simulation result.');
        if (i===6) {
          if (!result.original.includes('"') || result.fault) throw Error('Repair did not restore the hint.');
          $('step').textContent='Bit restored';
          $('title').textContent='Back in sync.';
          $('lede').textContent='We restored the bit and sent the same board again. Proteus even put the typo back.';
          $('board-phase').textContent='RESTORED';
          for (const id of ['original','proteus']) label(id,result.original,3);
        }
        if ($('chapters').getBoundingClientRect().bottom>720) throw Error('Chapter controls clipped.');
      },step);
      console.log('Recording',part+1,await page.locator('h1').innerText());
      for (let frame=0;frame<frames;frame++) {
        await page.evaluate(({f,t})=>{
          if (scene>=0 && scene<scenes.length) {
            playing=true;
            elapsed=scenes[scene][2]*f;
            lastTime=performance.now();
            animate();
            cancelAnimationFrame(raf);
            playing=false;
          }
          const ease=1-Math.pow(1-Math.min(1,f*9),3);
          for (const el of document.querySelectorAll('.story,.instruments')) {
            el.style.opacity=String(.1+.9*ease);
            el.style.transform='translateY('+(12*(1-ease))+'px)';
          }
          document.querySelectorAll('.pulse').forEach((el,i)=>{
            el.style.strokeDashoffset=String((t*105+i*56)%265-160);
          });
        },{f:frame/frames,t:total/fps});
        const shot=await page.screenshot({type:'jpeg',quality:97});
        if (!encoder.stdin.write(shot)) await once(encoder.stdin,'drain');
        total++;
      }
    }
    encoder.stdin.end();
    const [code]=await end;
    if (code) throw Error('Encoding failed.');
    console.log(total,'frames,',total/fps,'seconds.');
  } finally {
    if (!encoder.stdin.writableEnded) encoder.stdin.end();
    await browser.close();
  }
}
record().catch(error=>{console.error(error);process.exitCode=1;});
