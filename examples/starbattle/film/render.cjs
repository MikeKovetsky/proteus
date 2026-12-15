// SPDX-License-Identifier: Apache-2.0
// Render from the same local WebGL player that viewers receive.
const {chromium}=require('playwright');
const {resolve}=require('node:path');
const {pathToFileURL}=require('node:url');
const {spawn}=require('node:child_process');
const {once}=require('node:events');
const fs=require('node:fs');

async function render(){
  const [file,directory,mode,...times]=process.argv.slice(2);
  const out=resolve(directory);
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined,headless:true,
    args:['--enable-gpu','--use-gl=angle','--disable-background-timer-throttling']});
  let enc;
  try{
    const page=await browser.newPage({viewport:{width:1280,height:810}});
    page.on('console',m=>{if(m.type()==='error')console.log(m.text().slice(0,280));});
    page.on('pageerror',e=>console.log('page error',e.message));
    await page.context().setOffline(true);
    await page.goto(pathToFileURL(resolve(file)).href);
    await page.waitForFunction(()=>window.screening||window.failed);
    const failed=await page.evaluate(()=>window.failed);
    if(failed)throw Error(failed);
    async function still(t,cc){
      const encoded=await page.evaluate(({t,cc})=>{
        window.screening.draw(t,cc);
        return document.querySelector('#screen').toDataURL('image/jpeg',.975).split(',')[1];
      },{t,cc});
      return Buffer.from(encoded,'base64');
    }
    if(mode==='preview'){
      for(const time of times){
        fs.writeFileSync(resolve(out,time+'.jpg'),await still(+time,true));
      }
      return;
    }
    if(!['open','clean'].includes(mode))throw Error('Use preview, open or clean.');
    const path=resolve(out,mode+'.mp4');
    if(fs.existsSync(path))throw Error('Choose a new output path.');
    enc=spawn('ffmpeg',['-v','error','-n','-f','image2pipe','-framerate','24','-vcodec','mjpeg','-i','-',
      '-an','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
      '-c:v','libx264','-threads','2','-preset','fast','-crf','16','-color_primaries','bt709',
      '-color_trc','bt709','-colorspace','bt709','-movflags','+faststart',path],{stdio:['pipe','inherit','inherit']});
    const end=once(enc,'close'), start=Date.now();
    for(let i=0;i<1440;i++){
      const frame=await still(i/24,mode==='open');
      if(!enc.stdin.write(frame))await once(enc.stdin,'drain');
      if(i%120===0)console.log(i,'of 1440 in',Math.round((Date.now()-start)/1000),'seconds');
    }
    enc.stdin.end();
    const [code]=await end;
    if(code)throw Error('Video encoding failed.');
  } finally {
    if(enc && !enc.stdin.writableEnded)enc.stdin.end();
    await browser.close();
  }
}
render().catch(e=>{console.error(e);process.exitCode=1;});
