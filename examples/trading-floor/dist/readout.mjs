// SPDX-License-Identifier: Apache-2.0
// Render only received bytes, the learner's table and recorded pin levels.
import {analyze} from './learning.mjs';
const $=id=>document.getElementById(id);
export const hex=(value,n=2)=>'0x'+value.toString(16).toUpperCase().padStart(n,'0');
export const qty=event=>(event&15)*10;
export function describe(event){
  return !(event&96)?'Closed':((event&16?'Canceled ':'Bought ')+qty(event));
}
export function timings(n) {
  return n===0?'Same tick':Math.abs(n)+' tick'+(Math.abs(n)===1?'':'s')+(n<0?' early':' late');
}

// One selected trial starts from reset. The automated suite has already run.
export function trialSummary(r,tests,stage){
  const cancel=Boolean(r.want.event&16);
  const recorded=qty(r.want.event), reported=qty(r.got.event);
  const arrival=r.offset>0?'Seller first':r.offset<0?'Cancel first':cancel?'Tie · cancel wins':'Tie · buy wins';
  const attempt='Order '+r.order+' · '+timings(r.offset)+' · '+arrival;
  if(r.damaged){
    const action=cancel?'canceled':'bought';
    const problem=reported>100?'more than the entire order':reported===0?'a zero-share trade':'an error of '+Math.abs(recorded-reported)+' shares';
    return {attempt,title:'One bit changed the reply.',
      copy:`The recording says <b class="orange">${recorded} shares ${action}</b>. The blue chip reports <b class="fault">${reported}</b>, ${problem}. The fault in row ${r.row} first shows up at tick <b>${r.first}</b>.`};
  }
  if(stage==='suite'){
    return {attempt,title:`All ${tests.length} recorded tests matched.`,
      copy:`The sender tested the copy once per learned rule. We compared four signals with the recordings for ${r.pins.length} ticks per test. Each change below starts a fresh 100-share order.`};
  }
  const title=stage==='repair'?'The replies match again.':'The copy matches the recording.';
  const outcome=cancel?'The order was canceled before any shares were bought.':
    `The first purchase was ${recorded} shares. That leaves ${100-recorded} to buy.`;
  return {attempt,title,copy:`${outcome} The blue chip matched the original recording for all ${r.pins.length} ticks in this trial.`};
}

export function inferred(rows) {
  return [0,3].map(base=>{
    const clips=[],ties=[];
    let q=0;
    for(let i=0;i<3;i++){
      const [next,b]=rows[q][base+2];
      clips.push(qty(b));
      ties.push(rows[q][base+1][1]&16?'cancel':'buy');
      q=next;
    }
    return {clips,ties};
  });
}

// Use the two stage fields in the next replies as grid coordinates. Only
// non-looping trade edges are drawn. The full table also records cancellations.
export function drawMap(rows,frames){
  const xy=row=>[2,5].map((a,i)=>[22,18][i]+[71,34][i]*((((row[a][1]>>5)&3)||4)-1));
  const positions=rows.map(xy);
  const lines=[],nodes=[];
  for(let q=0;q<rows.length;q++){
    const [x,y]=positions[q], last=q===rows.length-1;
    for(const a of [2,5]){
      const [target]=rows[q][a];
      if(target===q||!positions[target])continue;
      const [tx,ty]=positions[target];
      lines.push(`<path d="M${x},${y} L${tx},${ty}" stroke="${a===2?'#f59a59':'#4ddae5'}" stroke-width="2"/>`);
    }
    nodes.push(`<circle cx="${x}" cy="${y}" r="12.5" fill="${last?'#286675':'#192936'}" stroke="${last?'#98f5fc':'#557d93'}"/><text x="${x}" y="${y+4}" font-size="11.5" fill="#daecf8" font-family="Mono, monospace" text-anchor="middle">${q}</text>`);
  }
  $('graph').innerHTML=lines.join('')+nodes.join('');
  $('states').textContent=rows.length;
  $('rules').textContent=rows.length*6;
  $('frames').textContent=frames.toLocaleString('en-US');
}

export function memoryGrid(count,slots=[]){
  let cells='';
  const used=new Set(slots);
  for(let i=0;i<512;i++){
    const fill=i>=count?'#293844':used.has(i)?'#ffab69':'#47cfe0';
    cells+=`<rect x="${i%32*17.34}" y="${(i>>5)*7}" width="15.2" height="5" rx="1.25" fill="${fill}"/>`;
  }
  $('banks').innerHTML=cells;
  $('written').textContent=count+' / 512 rows';
}

export function wave(pins,mask,first=-1){
  const x=t=>1.25*t,y=t=>pins[t]&mask?6:30;
  let line='M0,'+y(0);
  for(let i=1;i<pins.length;i++)if(y(i)!==y(i-1))line+=' H'+x(i)+' V'+y(i);
  const diff=first<0?'':`<rect x="${x(first)}" width="25" height="36" fill="#ff775b44"/><path d="M${x(first)},0v36" stroke="#ff826f" stroke-width="1.5"/>`;
  const grid=Array.from({length:11},(_,i)=>`<path d="M${x(20*(i+1))} 0v36" stroke="#283745"/>`).join('');
  return grid+diff+`<path d="${line} H300" stroke="currentColor" fill="none" stroke-width="2" vector-effect="non-scaling-stroke"/><line class="cursor" x1="0" x2="0" y1="0" y2="36" stroke="#fff" stroke-width="1.25"/>`;
}
export function cursor(t){
  for(const el of document.querySelectorAll('.cursor'))el.setAttribute('transform','translate('+(1.25*t+.625)+' 0)');
}
function signals(r){
  const {pins,expected,want,got,first,row,before,after}=r;
  const rows=[['Seller',pins,1,''],['Cancel',pins,2,''],['Ready',pins,4,''],['Recording',expected,128,'orange'],['Blue chip',pins,128,'blue']];
  const levels=rows.map(([title,series,mask,color])=>
    `<div class="${color}"><span>${title}</span><svg viewBox="0 0 300 36" preserveAspectRatio="none">${wave(series,mask,mask===128?first:-1)}</svg></div>`).join('');
  return `<p><b>Order ${r.order} · ${timings(r.offset)}</b> · 100 shares to buy. The seller arrives at tick ${got.match} and the cancellation at tick ${got.cancel}. Tick 0 is when the exchange becomes ready.</p>
    <div class="wave-area">${levels}
      <label for="scrub"><span id="tick"></span><span id="readback"></span></label>
      <input type="range" min="0" max="239" id="scrub" aria-label="Select clock tick"></div>
    <p><b class="${first<0?'pass':'fault'}">${first<0?'All four signals match for 240 ticks.':'First difference at tick '+first+'.'}</b> The recorded reply was <b class="orange">${hex(want.event)} · ${describe(want.event)}</b>. The blue chip sent <b class="blue">${hex(got.event)} · ${describe(got.event)}</b>.</p>
    <h3>Inside the blue chip</h3>
    <p>Memory row ${row}, bank B, holds the reply. The browser wrote <span class="mono">${hex(before,8)}</span>. ${r.damaged?'Flipping its last bit changed the word to <span class="mono fault">'+hex(after,8)+'</span>.':'The chip read the same word back.'} The lowest four bits give the number of ten-share lots. The first data bit goes onto the wire 20 ticks after the start of the reply.</p>`;
}
function ruleBook(model,tests){
  const {rows,frames,queries}=model;
  const byOrder=inferred(rows).map(({clips,ties},i)=>
    `<p><b>Order ${i+1}</b> buys ${clips.join(', then ')} shares. On a tie at each of those stages the exchange chooses <b>${ties.join(', ')}</b>, in that order.</p>`).join('');
  const transitions=rows.map((row,i)=>
    `<tr><td>${i}</td>${row.map(([q,b])=>'<td>'+q+' / '+hex(b)+'</td>').join('')}</tr>`).join('');
  return `<h3>What the browser learned</h3>${byOrder}
    <p>Proteus read ${frames.toLocaleString('en-US')} reply bytes from ${queries} sequences. Software compared what the exchange would do next for either order with an early, tied or late cancellation. It found ${rows.length} distinct states.</p>
    ${tests?'<p><b class="pass">'+tests.length+' tests matched before any fault.</b> Each learned rule got one test. We compared the seller and cancel inputs, the ready signal and the reply. In '+tests.filter(t=>Math.abs(t.offset)>1).length+' tests the cancellation came more than one tick early or late. During learning the browser tried only one tick early, tied or one tick late.</p>':''}
    <details><summary>All ${rows.length*6} learned rules</summary>
      <p>Each cell shows the next state and reply byte. The column gives the order and when the cancellation arrives. State 0 is the start.</p>
      <div class="scroll"><table><thead><tr><th>State</th><th>1 early</th><th>1 tie</th><th>1 late</th><th>2 early</th><th>2 tie</th><th>2 late</th></tr></thead><tbody>${transitions}</tbody></table></div>
    </details>`;
}

export function evidence({result,model,tests,program},tick,seek){
  $('proof').innerHTML=(result?signals(result):'')+'<section id="follow"></section>'+ruleBook(model,tests);
  followReply(model,program,result);
  if(result){
    const scrub=$('scrub');
    scrub.value=tick;
    scrub.oninput=()=>{
      const t=+scrub.value;
      $('tick').textContent='Tick '+t;
      $('readback').textContent='Recorded '+(result.expected[t]>>7)+' · Blue '+(result.pins[t]>>7);
      seek(t);
    };
    scrub.oninput();
  }
  $('download').onclick=()=>{
    const report={format:'Proteus Learn & Replace v1',inputOrder:['1 early','1 tie','1 late','2 early','2 tie','2 late'],
      offsets:[-1,0,1,-1,0,1],transition:['next state','reply byte'],transcript:['inputs by index','reply bytes'],
      model,program:program&&{image:[...program.image],replyRows:program.slots,rows:program.rows},tests,
      pins:{0:'seller',1:'cancel',2:'armed',7:'reply'}};
    if(result){
      const {frames,ram,pins,expected,...trial}=result;
      report.trial={...trial,originalPins:[...expected],replacementPins:[...pins]};
    }
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([JSON.stringify(report)],{type:'application/json'}));
    a.download='proteus-learn.json';a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  };
}

// The wire samples come from the first six probes. Match them to the byte
// received through the host port and to the instruction that uses that byte.
function followReply(model,program,trial){
  let order=trial?.order??1;
  let timing=Math.sign(trial?.offset??1);
  const root=$('follow');
  function update(){
    const action=3*(order-1)+timing+1;
    const pins=model.singles[action],{start}=analyze(pins);
    const [next,reply]=model.rows[0][action];
    const byte=model.transcript[action][1][0];
    const bits=Array.from({length:8},(_,i)=>pins[start+30+i*20]>>7);
    const slot=program?.slots[action];
    const state=timing<0?'the cancellation comes first':timing?'the seller comes first':'both arrive together';
    const conclusion=slot===undefined?
      'The program will pair that reply with the next state.':
      `The browser wrote <b class="blue">${hex(reply)}</b> into memory row <b>${slot}</b> for this case. It also stored where to find state ${next}.`;
    for(const button of root.querySelectorAll('button')){
      const isOrder=button.hasAttribute('data-probe');
      button.setAttribute('aria-pressed',isOrder?+button.dataset.probe===order:+button.dataset.timing===timing);
    }
    $('path').innerHTML=`<p>Start with order ${order}. In this probe ${state}.</p>
      <div class="bitpath">
        <div class="bits" aria-label="Eight data bits in wire order">${bits.map(b=>'<b>'+b+'</b>').join('')}</div>
        <b aria-hidden="true">→</b><b class="blue">${hex(byte)}</b>
      </div>
      <p><b class="orange">Wire.</b> The exchange sends these eight bits, lowest bit first. The blue Proteus samples its input pin and passes the byte to your browser in two halves.</p>
      <p><b class="blue">Browser.</b> The byte means “${describe(byte).toLowerCase()} shares.” By testing what happens next, the browser learns that this takes the exchange from state 0 to state ${next}.</p>
      <p><b>Memory.</b> ${conclusion}</p>`;
  }
  root.innerHTML=`<h3>Follow one reply from wire to memory</h3>
    <div class="choices">
      <div class="seg" aria-label="Opening order"><button data-probe="1">Order 1</button><button data-probe="2">Order 2</button></div>
      <div class="seg" aria-label="Opening cancellation"><button data-timing="-1">Cancel first</button><button data-timing="0">Tie</button><button data-timing="1">Seller first</button></div>
    </div>
    <div id="path"></div>`;
  root.onclick=e=>{
    const button=e.target.closest('button');
    if(!button)return;
    if(button.hasAttribute('data-probe'))order=+button.dataset.probe;
    else timing=+button.dataset.timing;
    update();
  };
  update();
}
