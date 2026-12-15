// SPDX-License-Identifier: Apache-2.0
import {BEFORE, FRAME_END, ops} from './engine.mjs';
import {icon} from './icons.mjs';
import {createGuide, setRole} from './guide.mjs';
import {describeReplies, explainRace, scenarios} from './lessons.mjs';
import {createScene} from './scene.mjs';

const $=id=>document.getElementById(id);
const all=q=>[...document.querySelectorAll(q)];
const signed=n=>(n>=0?'+':'')+n;
const hex=(n,k=2)=>n.toString(16).toUpperCase().padStart(k,'0');
const defaults={policy:'fill',offset:0,replay:true};
let settings={...defaults}, net, scene, result, selected, t=0, current=0, sound=false, audio;
let pending, inFlight=false, task, raf, busy=false, broken=false;
const totals=all('.total');
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
for (const i of all('[data-i]')) i.innerHTML=icon(i.dataset.i);
const help=$('hints').innerHTML;
const guide=createGuide((choice,play)=>{
  scene?.moveTo('overview');
  settings={...choice}; controls(); run(play);
},()=>{
  scene?.moveTo('overview');
  controls();run();
});
if(guide.initial()) settings={...scenarios[0]};
function mode(name) {
  setRole(name);
  for(const btn of all('nav button')) btn.setAttribute('aria-pressed',name===btn.dataset.view || (name==='row'&&btn.dataset.view==='venue'));
  $('pad').hidden=name!=='walk';
  $('hints').innerHTML=name==='walk'?'<span>'+icon('walk')+'WASD to move</span><span>Drag to look</span>':help;
}
function beep(frequency,duration=.12) {
  if(!sound||!audio)return;
  const osc=audio.createOscillator(), gain=audio.createGain(), start=audio.currentTime;
  osc.type='sine';osc.frequency.value=frequency;
  gain.gain.setValueAtTime(.0001,start);
  gain.gain.exponentialRampToValueAtTime(.08,start+.01);
  gain.gain.exponentialRampToValueAtTime(.0001,start+duration);
  osc.connect(gain).connect(audio.destination);osc.start();osc.stop(start+duration+.02);
}
function inspect(selection){
  selected=selection;
  $('inspector').hidden=!selection || !result;
  if(!selection || !result)return;
  $('role-note').hidden=true;
  const {type,side,index}=selection;
  const mem=type==='ram';
  $('part-side').textContent=(side?'Exchange':'Sender')+' / '+(mem?'SRAM '+(index>>9):'Wire '+net.outputs[index]);
  $('part-side').style.color=side?'var(--cyan)':'var(--amber)';
  $('part-name').textContent=mem?'Memory row '+(index%512):
    (ops[net.kinds[index]]??(net.kinds[index]===10?'Rising register':'Falling register'))+' · '+index;
  const v=result.frames[(2*t+side)*net.count+index];
  $('part-value').textContent=mem?'0x'+hex(result.ram[side][index],8):'Output '+v+' · tick '+signed(t);
  $('flip').hidden=!(mem&&side===1&&index===15);
  $('flip').textContent=guide.active()?'Explore the tie rule':'Switch tie rule';
}
function setClock(n,running=false) {
  t=n;
  $('decision-label').hidden=running||result?.decision!==t;
  $('sim-clock').textContent='Tick '+t;
  if(running) guide.atTick(result,t,true);
  scene?.sample(result,t,running);
  if(selected)inspect(selected);
}
function controls() {
  for(const p of ['fill','cancel']) $(p).setAttribute('aria-pressed',settings.policy===p);
  $('replay').setAttribute('aria-checked',settings.replay);
  $('offset').value=settings.offset;
  $('unit').textContent=Math.abs(settings.offset)===1?'tick':'ticks';
  $('value').textContent=settings.offset?signed(settings.offset):'0';
  $('plus').disabled=settings.offset>=16;
  $('minus').disabled=settings.offset<=-16;
}
function showResult() {
  busy=false;
  const {decision,verdict,positions}=result;
  const filled=verdict==='FILL';
  $('verdict').textContent=filled?'Bought '+positions[0]+' shares':'Canceled';
  $('verdict').className=filled?'':'cancel';
  $('why').textContent=explainRace(result);
  totals.forEach((el,i)=>{
    const ok=positions[i]===positions[0];
    el.querySelector('b').textContent=positions[i];
    el.querySelector('i').innerHTML=icon(ok?'ok':'bad');
    el.classList.toggle('wrong',!ok);
    el.parentElement.setAttribute('aria-label',el.parentElement.querySelector('.label').textContent+
      ', '+positions[i]+' shares, '+(ok?'correct':'incorrect'));
  });
  $('progress').style.width='0';
  $('run').disabled=$('trace').disabled=false;
  $('run').querySelector('span').textContent='Watch in slow motion';
  $('online').textContent='Two simulated chips';
  setClock(guide.initial()?0:decision);
  guide.finish(result);
}
function animate(data,slow) {
  result=data;
  if(reduced || guide.initial()){showResult();return;}
  const start=performance.now(), duration=slow?(guide.active()?2850:2100):420;
  let last=-1;
  const step=ms=>{
    const r=Math.min(1,(ms-start)/duration);
    const first=Math.min(data.match,data.cancel);
    // Linger on the arrival and the following tick. Tick indices come from the measured pins.
    const clock=guide.active() ? (r<.48 ? Math.floor(first*r/.48) :
      r<.72 ? first : r<.87 ? first+1 :
      Math.min(data.decision,first+2+Math.floor((r-.87)/.13*(data.decision-first-1)))) :
      Math.floor(r*(data.decision+1));
    if(r>=1){
      showResult();beep(data.verdict==='FILL'?780:425,.22);return;
    }
    if(clock!==last){
      if(last<data.match && clock>=data.match)beep(520);
      if(last<data.cancel && clock>=data.cancel)beep(365);
      setClock(clock,true);last=clock;
      $('progress').style.width=r*100+'%';
      $('why').textContent=clock<Math.min(data.match,data.cancel)?'Waiting for both messages…':
        clock<Math.max(data.match,data.cancel)?(clock>=data.match?'Seller found first.':'Cancel arrived first.'):'Exchange deciding…';
    }
    raf=requestAnimationFrame(step);
  };
  raf=requestAnimationFrame(step);
}
function fail(message){
  broken=true;busy=false;
  $('loading').hidden=false;
  $('loading').textContent='Simulation unavailable. '+message+' Reload to retry.';
  $('online').textContent='Engine stopped';$('advance').disabled=true;$('race-banner').hidden=true;$('verdict').textContent='Stopped';$('why').textContent=message;
  $('run').disabled=$('trace').disabled=true;
}
const worker=new Worker(new URL('./worker.mjs',import.meta.url),{type:'module'});
function dispatch(){
  if(!pending || inFlight)return;
  inFlight=true;worker.postMessage(pending);pending=null;
}
worker.onmessage=({data})=>{
  if(data.error){fail(data.error);return;}
  if(data.model){
    net=data.model;
    try{
      scene=createScene(net,inspect,mode);
      $('loading').hidden=true;
    }catch(e){
      console.error(e);$('loading').textContent='3D view requires WebGL 2. You can still run races and inspect the trace.';
      for(const btn of all('[data-view],#tools button,#row'))btn.disabled=true;
    }
    return;
  }
  inFlight=false;
  if(data.id===current) {
    if(data.id===1) {result=data.result;showResult();}
    else animate(data.result,task.slow);
  }
  dispatch();
};
worker.onerror=()=>fail('The simulator did not start.');
function run(slow=false) {
  if(broken)return;
  cancelAnimationFrame(raf);
  busy=true;
  task=pending={...settings,slow,id:++current};
  guide.pending();
  $('online').textContent='Running';
  $('verdict').textContent='Racing';$('verdict').className='pending';
  $('why').textContent='Programming both chips…';
  $('trace').disabled=$('run').disabled=true;
  $('run').querySelector('span').textContent='Running…';
  for (const el of totals) {
    el.querySelector('b').textContent='–';el.querySelector('i').innerHTML='';
    el.parentElement.removeAttribute('aria-label');
  }
  if(slow)beep(280);
  dispatch();
}
function change(next) {
  if(broken)return;
  settings={...settings,...next};controls();run();
}
for(const p of ['fill','cancel']) $(p).onclick=()=>change({policy:p});
$('flip').onclick=()=>guide.active()?guide.exit():change({policy:settings.policy==='fill'?'cancel':'fill'});
$('plus').onclick=()=>change({offset:Math.min(16,settings.offset+1)});
$('minus').onclick=()=>change({offset:Math.max(-16,settings.offset-1)});
$('offset').oninput=e=>change({offset:+e.target.value});
$('replay').onclick=()=>change({replay:!settings.replay});
$('run').onclick=()=>run(true);
$('reset').onclick=()=>{scene?.moveTo('overview');change(defaults);};
$('sound').onclick=()=>{
  audio??=new AudioContext();audio.resume();sound=!sound;
  const label=sound?'Mute sound':'Enable sound';
  $('sound').querySelector('i').innerHTML=icon(sound?'volume':'mute');
  $('sound').setAttribute('aria-label',label);$('sound').setAttribute('aria-pressed',sound);
  $('sound').title=label;beep(640);
};
$('full').hidden=!document.fullscreenEnabled;
$('full').onclick=async()=>{if(document.fullscreenElement) await document.exitFullscreen();else await document.documentElement.requestFullscreen();};
document.addEventListener('fullscreenchange',()=>{
  const active=!!document.fullscreenElement;
  $('full').querySelector('i').innerHTML=icon(active?'collapse':'expand');
  $('full').title=active?'Exit fullscreen':'Fullscreen';$('full').setAttribute('aria-label',$('full').title);
});
for(const b of all('[data-view]'))b.onclick=()=>scene?.moveTo(b.dataset.view);
$('row').onclick=()=>scene?.moveTo('row');
$('zoom-in').onclick=()=>scene?.zoom(1.25);
$('zoom-out').onclick=()=>scene?.zoom(.8);
$('home').onclick=()=>scene?.moveTo('overview');
$('close-inspect').onclick=()=>scene?.clearSelection();
$('guide').onclick=()=>$('instructions').showModal();
for(const b of all('[data-close]'))b.onclick=()=>b.closest('dialog').close();
for(const d of all('dialog'))d.addEventListener('click',e=>{
  if(e.target!==d)return;
  const r=d.getBoundingClientRect();
  if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)d.close();
});
window.addEventListener('keydown',e=>{
  if(document.querySelector('dialog[open]')||e.repeat||e.metaKey||e.ctrlKey||e.altKey)return;
  if(e.key==='Escape'&&!e.defaultPrevented)scene?.moveTo('overview');
  if(e.code==='Space' && !e.target.closest('button:focus-visible, input, a')){
    e.preventDefault();if(!busy){if(guide.active())guide.advance();else run(true);}
  }
});

function drawWave(){
  const x=n=>98+n*5.15;
  let svg='<svg role="img" aria-label="Settled signals, clocks 0 to 64" viewBox="0 0 444 148">';
  const compact=innerWidth<490;
  for(let n=0;n<=64;n+=compact?16:8)svg+='<path d="M'+x(n)+' 0v122" stroke="#233142"/><text x="'+x(n)+'" y="140" fill="#a5b2bf" text-anchor="middle" font-size="'+(compact?17:12)+'">'+n+'</text>';
  ['Seller','Cancel','Ready','Bought','Canceled'].forEach((name,j)=>{
    const y=5+24*j;
    const color=['#ff9856','#53daee','#97a5bb','#51e5ad','#87b8ff'][j];
    let line='M98 '+(y+((result.pins[BEFORE]>>j&1)?0:13));
    for(let n=0;n<=64;n++)line+='V'+(y+((result.pins[n+BEFORE]>>j&1)?0:13))+'H'+x(n+1);
    svg+='<text x="0" y="'+(y+11)+'" font-size="'+(compact?17:13)+'" fill="'+color+'">'+name+'</text><path d="'+line+'" fill="none" stroke="'+color+'" stroke-width="1.8"/>';
  });
  $('waves').innerHTML=svg+'<path id="needle" d="M0 0v122" stroke="white" stroke-width="1.5" stroke-dasharray="4 2"/></svg>';
  const update=()=>{
    const k=+$('scrub').value;
    $('tick').textContent=signed(k);
    $('needle').setAttribute('transform','translate('+x(k+.5)+' 0)');
    setClock(k);
  };
  $('scrub').max=FRAME_END;$('scrub').value=t;$('scrub').oninput=update;update();
}
window.addEventListener('resize',()=>{
  if($('trace-panel').open) drawWave();
});
for(const btn of all('[data-trace]'))btn.onclick=()=>{
  if(!result||busy)return;
  const {match,cancel,decision,verdict,events}=result;
  $('trace-summary').textContent='The seller’s message arrived on tick '+match+
    ' and your cancellation on tick '+cancel+'. On tick '+decision+' the exchange '+
    (verdict==='FILL'?'completed the purchase.':'canceled the order.');
  const sentences=describeReplies(events);
  const actions={A:'Received',E:'Bought',C:'Canceled',I:'Too late'};
  $('events').replaceChildren();
  $('bytes').replaceChildren();
  $('raw').open=false;
  for (const [i,e] of events.entries()){
    const row=$('events').insertRow();
    for(const s of [signed(e.at),'#'+e.seq,sentences[i]])row.insertCell().textContent=s;
    const raw=$('bytes').insertRow();
    const [seq,action,order,qty]=e.bytes.map(b=>hex(b));
    for(const s of [signed(e.at),seq,action+' '+actions[e.type],order,qty])raw.insertCell().textContent=s;
  }
  const receipt=events.find(e=>e.type==='E'||e.type==='C');
  $('byte-example').textContent='For example, '+receipt.bytes.map(b=>hex(b)).join(' ')+
    ' is reply #'+receipt.seq+' for order #'+receipt.order+'. Its last byte, '+hex(receipt.qty)+
    ', means '+receipt.qty+' shares '+(receipt.type==='E'?'bought.':'canceled.');
  drawWave();$('trace-panel').showModal();$('trace-panel').scrollTop=0;
};
$('save-trace').onclick=()=>{
  const rows=['clock,P0_MATCH,P1_CANCEL,P2_ARMED,P3_FILLED,P4_CANCELED,P7_TX'];
  result.pins.forEach((p,i)=>rows.push([i-BEFORE,...[0,1,2,3,4,7].map(k=>(p>>k)&1)].join(',')));
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([rows.join('\n')+'\n'],{type:'text/csv'}));
  a.download='proteus-'+result.policy+'-'+signed(result.offset)+(result.replay?'-replay':'')+'.csv';
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
};
controls();run();
