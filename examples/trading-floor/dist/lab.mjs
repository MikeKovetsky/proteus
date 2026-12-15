// SPDX-License-Identifier: Apache-2.0
import {createScene} from './scene.mjs';
import {ops} from './engine.mjs';
import {icon} from './icons.mjs';
import {hex,trialSummary,describe,inferred,timings,drawMap,memoryGrid,wave,cursor,evidence} from './readout.mjs';

const $=id=>document.getElementById(id);
const all=s=>[...document.querySelectorAll(s)];
const put=(id,text)=>$(id).textContent=text;
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
const before=Object.fromEntries(['headline','explanation','order-intro','order-title'].map(id=>[id,$(id).innerHTML]));
for(const el of all('[data-i]'))el.innerHTML=icon(el.dataset.i);

let scene,worker,net,snapshots,selection,model,program,tests,result;
let rows,step,raf,tick,order,damaged,waiting,timer,ruleSet;
let pending=[];
function story(phase,title,copy){
  put('phase',phase);
  put('headline',title);
  $('explanation').innerHTML=copy;
}
function primary(action,label,ico='play',detail=''){
  step=action;
  $('advance').disabled=!action;
  $('advance').innerHTML='<i>'+icon(ico)+'</i><span>'+label+'</span>';
  $('detail').hidden=!detail;
  put('detail',detail);
  $('replay-test').hidden=action!=='fault';
}
function show(section){
  for(const el of all('.visual>section'))el.hidden=el.id!==section;
}
function progress(n){
  $('progress').style.width=(100*n)+'%';
  $('progress').hidden=!n;
}
function inspect(sel){
  selection=sel;
  $('inspector').hidden=!sel;
  if(!sel)return;
  const {side,index,type}=sel;
  const mem=type==='ram';
  const label=mem?'Bank '+(index>>9?'B':'A'):'Wire '+net.outputs[index];
  put('part-side',(side?'Proteus':'Test sender')+' / '+label);
  $('part-side').className='eyebrow '+(side?'blue':'orange');
  if(mem){
    const word=(result?result.ram[side]:snapshots[side].ram)[index];
    const change=side&&result?.damaged&&index===result.row+512;
    put('part-name','Memory row '+index%512+(change?' · bit flipped':''));
    put('part-value',(change?hex(result.before,8)+' → ':'')+hex(word,8));
  }else{
    put('part-name',(ops[net.kinds[index]]??(net.kinds[index]===10?'Rising register':'Falling register'))+' · '+index);
    const value=result?result.frames[(2*tick+side)*net.count+index]:snapshots[side].wires[index];
    put('part-value','Output '+value+(result?' · tick '+tick:''));
  }
}
function observe(side,data,running=false){
  snapshots[side]=data;
  scene?.observe(side,data,running);
  if(selection)inspect(selection);
}
function label(side,title,job){
  const el=$(side?'venue-tag':'racer-tag');
  el.querySelector('strong').textContent=title;
  el.querySelector('span').textContent=job;
}
function wire(html=''){
  $('wire').hidden=!html;
  $('wire').innerHTML=html;
}
function proof(help=false){
  if(!help&&!model)return;
  stopPlayback();
  if(result&&!help)seek(focusTick());
  $('help-content').hidden=!help;
  $('download').hidden=help;
  $('proof').hidden=help;
  put('info-title',help?'How it works':result?'Compare the signals':'The learned rules');
  if(!help)evidence({result,model,tests,program},tick,seek);
  $('info').showModal();
  $('info').scrollTop=0;
}
function stopPlayback(){
  cancelAnimationFrame(raf);
  if(result)scene?.sample(result,tick,false);
}
function seek(t,running=false){
  tick=t;
  scene?.sample(result,t,running);
  cursor(t);
  put('online','Original offline · tick '+t);
}
function focusTick(){return result.first>=0?result.first:result.got.start+20;}
function play(animate){
  stopPlayback();
  if(!animate||reduced){seek(focusTick());return;}
  seek(0,true);
  let start;
  function step(ms){
    start??=ms;
    const t=Math.floor((ms-start)/8);
    if(t<240){
      seek(t,true);
      raf=requestAnimationFrame(step);
    }else seek(focusTick());
  }
  raf=requestAnimationFrame(step);
}
function ready(data){
  net=data.circuit;
  ruleSet=data.shuffle?'Random rules':'Example rules';
  $('loading').hidden=true;
  if(scene===undefined){
    try{
      scene=createScene(net,inspect,()=>{},true);
    }catch(e){
      console.warn('3D view unavailable',e);
      scene=null;
      $('scene').hidden=$('tools').hidden=document.querySelector('.hints').hidden=true;
      $('stage').insertAdjacentHTML('beforeend','<div id="no3d"><b>Simulation ready in 2D</b><p>You can run the full experiment below. Enable WebGL 2 to explore the chip in 3D.</p></div>');
    }
  }
  scene?.sealed(true);
  observe(1,data);
  put('online',data.shuffle?'Random exchange':'Probe ready');
  primary('probe','Probe the exchange');
}
function probe(){
  story('1/4 · Discover','Listening to the exchange…',
    'Your browser tries both orders with early, tied and late cancellations. Proteus passes back the replies. Each circle marks a different stage of the two orders.');
  put('online','Reading replies');
  drawMap([],0);
  put('map-count','');
  put('frames','0');
  show('model');
  primary(null,'Probing…','wave');
  worker.postMessage({type:'probe'});
}
function learned(data){
  model=data.model;
  const jobs=inferred(model.rows);
  const numbers=jobs.flatMap(j=>j.clips);
  all('.order b').forEach((el,i)=>el.textContent=numbers[i]);
  $('orders').classList.add('solved');
  put('order-title','The hidden trade sizes, in shares');
  put('order-intro','Read each row from left to right. If the seller always arrives first, the three purchases add up to 100 shares.');
  put('online','Learning complete');
  story('2/4 · Program','Your browser found the rules.',
    `From <b class="blue">${model.frames.toLocaleString('en-US')} replies</b>, your browser identified ${model.rows.length} states of the two orders. It learned six rules per state, ${model.rows.length*6} in all. Load them into the blue chip that read the replies.`);
  show('orders');
  wire();
  observe(1,snapshots[1]);
  progress(0);
  $('evidence').hidden=false;
  primary('program','Program Proteus','chip','How it learned');
}
function loadProgram(){
  scene?.moveTo('overview');
  put('online','Writing memory');
  label(1,'Proteus','Loading new rules');
  story('2/4 · Program','From replies to memory',
    'Your browser turns the rules into a program. It sends four bits at a time through the pins of the same blue chip that listened to the exchange.');
  memoryGrid(0);
  put('ram-info','Each square is one row in the chip’s memory.');
  show('memory');
  primary(null,'Writing…','chip');
  worker.postMessage({type:'program'});
}
function programmed(data){
  program=data;
  observe(1,data);
  progress(0);
  memoryGrid(data.rows,data.slots);
  put('ram-info','All '+data.rows+' rows are in the blue chip. The '+data.slots.length+' orange rows hold learned rules. The other '+(data.rows-data.slots.length)+' handle signaling.');
  label(1,'Proteus','Ready to replace');
  put('online','Memory verified');
  story('3/4 · Replace','The blue chip is now the copy.',
    `Your browser will record the <b class="orange">original exchange</b> and disconnect it. A second simulated Proteus will take the orange socket and send test signals to the <b class="blue">blue copy</b>.`);
  primary('swap','Disconnect & test','play','How it learned');
}
function checked(n){
  progress(n/96);
  put('tested',n+' / 96');
  all('#checks i').forEach((el,i)=>el.classList.toggle('done',i<n));
}
function swap(){
  put('online','Recording replies');
  primary(null,'Testing…','wave');
  $('checks').innerHTML='<i></i>'.repeat(96);
  checked(0);
  show('checking');
  worker.postMessage({type:'swap'});
}
function unplugged({sender}){
  scene?.sealed(false);
  observe(0,sender,true);
  label(0,'Proteus · Sender','Sends test signals');
  label(1,'Proteus · Copy','Acts as the exchange');
  put('online','Original offline');
  story('3/4 · Replace','Can you tell the difference?',
    'The original exchange is offline. The orange chip sends seller and cancel signals. Your browser checks the blue chip’s replies against the recordings, tick by tick.');
}
function settings(){
  const offset=+$('delay').value;
  $('earlier').disabled=offset<=-16;
  $('later').disabled=offset>=16;
  put('delta',timings(offset));
  $('delay').setAttribute('aria-valuetext',timings(offset));
  for(const el of all('[data-offset]'))el.setAttribute('aria-pressed',+el.dataset.offset===offset);
  for(const [id,dir] of [['earlier',-1],['later',1]]){
    const btn=$(id);
    const move='Move cancel one tick '+(dir<0?'earlier':'later');
    btn.title=btn.disabled?move:move+' (to '+timings(offset+dir).toLowerCase()+')';
    btn.setAttribute('aria-label',btn.title);
  }
  for(const el of all('[data-order]'))el.setAttribute('aria-pressed',+el.dataset.order===order);
  return {type:'race',order,offset,damaged};
}
// Keep only the most recent timing if a slider produces many input events.
function refresh(){
  stopPlayback();
  const req=settings();
  // Never pair the new control settings with the previous trial's signals.
  put('attempt','Checking order '+order+' · '+timings(req.offset).toLowerCase()+'…');
  if(waiting)return;
  $('lab-console').setAttribute('aria-busy','true');
  put('online','Running trial');
  waiting=true;
  for(const el of ['advance','replay-test','detail','trace','evidence'])$(el).disabled=true;
  worker.postMessage(req);
}
function trial(r){
  const firstRun=!result, change=firstRun||result.damaged!==r.damaged;
  waiting=false;
  if(r.order!==order || r.offset!==+$('delay').value || r.damaged!==damaged){refresh();return;}
  result=r;
  progress(0);
  settings();
  show('trial');
  for(const [id,pins] of [['before',r.expected],['after',r.pins]])$(id).innerHTML=wave(pins,128,r.first);
  put('expected',describe(r.want.event));
  put('observed',describe(r.got.event));
  $('observed').classList.toggle('fault',damaged);
  const {title,copy,attempt}=trialSummary(r,tests,firstRun?'suite':change?'repair':'manual');
  put('attempt',attempt);
  story('4/4 · '+ruleSet,title,copy);
  $('lab-console').removeAttribute('aria-busy');
  primary('fault',damaged?'Restore the bit':'Flip one bit',damaged?'reset':'chip',scene?'Inspect row '+r.row:'How it learned');
  for(const el of ['advance','replay-test','detail','trace','evidence'])$(el).disabled=false;
  if(selection?.type==='ram'&&selection.side&&scene?.mode==='venue')scene.memory(r.row);
  play(change&&!$('info').open);
}
function handle(data){
  switch(data.type){
    case 'ready':ready(data);break;
    case 'sample':
      observe(1,data,true);
      put('frames',data.count.toLocaleString('en-US'));
      wire(`Reply #${data.count} &nbsp; ${hex(data.byte)} → <b>${describe(data.byte)}</b>`);
      break;
    case 'state':
      rows[data.q]=data.row;
      put('map-count',data.queries+' probes');
      drawMap(rows,data.frames);
      progress(rows.length/16);
      break;
    case 'learned':learned(data);break;
    case 'write':
      observe(1,data,true);
      memoryGrid(data.count);
      progress(data.count/data.total);
      break;
    case 'programmed':programmed(data);break;
    case 'unplugged':unplugged(data);break;
    case 'checked':checked(data.count);break;
    case 'verified':tests=data.tests;break;
    case 'race':trial(data.result);break;
    case 'error':fail(data.message);break;
    default:throw Error('Unexpected worker response.');
  }
}
// Show each real programming snapshot and test batch long enough to see.
function drain(){
  timer=null;
  try{
    while(pending.length){
      const data=pending.shift();
      handle(data);
      if(!reduced && (data.type==='write'||data.type==='checked')){
        timer=setTimeout(drain,data.type==='write'?56:70);
        return;
      }
    }
  }catch(e){fail(e.message);}
}
function stop(){
  $('lab-console').removeAttribute('aria-busy');
  worker?.terminate();
  stopPlayback();
  clearTimeout(timer);timer=null;pending=[];
}
function fail(message){
  stop();
  $('loading').hidden=$('evidence').hidden=true;
  wire();
  progress(0);
  put('online','Experiment stopped');
  put('headline','This run could not finish.');
  put('explanation',message);
  primary('restart','Start again','reset');
  show('orders');
}
function reset(shuffle){
  stop();
  model=program=tests=result=null;
  rows=[];snapshots=[];selection=null;
  order=1;tick=0;damaged=waiting=false;
  $('delay').value=5;
  $('evidence').hidden=true;
  $('inspector').hidden=true;
  for(const el of ['replay-test','detail','trace','evidence'])$(el).disabled=false;
  $('proof').replaceChildren();
  $('download').onclick=null;
  $('orders').classList.remove('solved');
  all('.order b').forEach(el=>el.textContent='?');
  for(const [name,html] of Object.entries(before))$(name).innerHTML=html;
  $('loading').hidden=false;
  label(0,'Mystery exchange','Hides the rules');
  label(1,'Proteus','Listens to replies');
  put('phase','1/4 · Discover');
  put('online','Loading circuits');
  wire();progress(0);show('orders');
  primary(null,'Probe the exchange');
  scene?.sealed(true);
  try {
    const run=new Worker(new URL('./lab-worker.mjs',import.meta.url),{type:'module'});
    worker=run;
    run.onmessage=({data})=>{
      if(run!==worker)return;
      pending.push(data);if(!timer)drain();
    };
    run.onerror=e=>{if(run===worker)fail(e.message||'Reload to try again in a browser with WebAssembly and module workers.');};
    run.postMessage({type:'start',shuffle});
  }catch(e){fail(e.message);}
}

$('advance').onclick=()=>{
  if(step==='probe')probe();
  else if(step==='program')loadProgram();
  else if(step==='swap')swap();
  else if(step==='fault'){damaged=!damaged;refresh();}
  else if(step==='restart')reset(false);
};
$('restart').onclick=()=>reset(true);
$('detail').onclick=()=>{
  if(result&&scene){
    stopPlayback();seek(focusTick());scene.memory(result.row);
    if($('stage').getBoundingClientRect().top<0)$('stage').scrollIntoView({block:'start'});
  }else proof();
};
$('replay-test').onclick=()=>play(true);
$('earlier').onclick=()=>{$('delay').stepDown();refresh();};
$('later').onclick=()=>{$('delay').stepUp();refresh();};
$('delay').oninput=refresh;
for(const el of all('[data-offset]'))el.onclick=()=>{$('delay').value=el.dataset.offset;refresh();};
for(const el of all('[data-order]'))el.onclick=()=>{order=+el.dataset.order;refresh();};
$('zoom-in').onclick=()=>scene?.zoom(1.25);
$('zoom-out').onclick=()=>scene?.zoom(.8);
$('home').onclick=()=>scene?.moveTo('overview');
$('venue-tag').onclick=()=>scene?.moveTo('venue');
$('racer-tag').onclick=()=>scene?.moveTo('racer');
$('close-inspect').onclick=()=>scene?.clearSelection();
$('about').onclick=()=>proof(true);
$('evidence').onclick=$('trace').onclick=()=>proof();
$('info').onclick=e=>{if(e.target===$('info')||e.target.closest('[data-close]'))$('info').close();};
$('full').hidden=!document.fullscreenEnabled;
$('full').onclick=async()=>{
  try{
    if(document.fullscreenElement)await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  }catch{$('full').hidden=true;}
};
document.addEventListener('fullscreenchange',()=>{
  $('full').innerHTML=icon(document.fullscreenElement?'collapse':'expand');
  $('full').setAttribute('aria-label',document.fullscreenElement?'Leave fullscreen':'Fullscreen');
});
reset(false);
