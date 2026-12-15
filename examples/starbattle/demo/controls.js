// SPDX-License-Identifier: Apache-2.0
'use strict';
const $ = id => document.getElementById(id);
const icon = id => `<svg aria-hidden="true"><use href="#i-${id}"/></svg>`;
const fmt = n => n.toLocaleString('en-US');
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const app = $('app');
const N = 11;
const scenes = [
  ['probe','Probe',6300,'The chip keeps<br> saying no.',
    'We sent 2,212 patterns of stars to the chip without looking inside. Almost every reply was <b>TRY AGAIN</b>. Where did we go wrong?'],
  ['rules','Discover',7700,'The wiring gives<br> it away.',
    'The browser traced the wires that decide a win. Each row, column and colored region needs <b>two stars</b>. Stars can’t touch, even at a corner.'],
  ['load','Program',6600,'One board wins.',
    'The browser found the only solution and loaded the <b>rules</b> into Proteus. The chip can now judge new boards, one square at a time.'],
  ['match','Compare',6200,'Both say yes.',
    'We sent the winning board to both chips. Proteus answered on its own, sending the same message at the same time as the original.'],
  ['hint','The typo',7400,'Even the typo.',
    'We moved two stars. The counts still work, but two stars now touch. Both chips put the same strange <b>quotation mark</b> where a space should be.'],
  ['fault','Flip a bit',6000,'One bit breaks<br> the match.',
    'Flip one bit in Proteus’s memory. The quote becomes a space. The hint reads better, but the circuits now disagree.'],
];
const startTitle = $('title').innerHTML, startBody = $('lede').innerHTML;
const sceneName = i => i===-1 ? 'start' : i===scenes.length ? 'live' : scenes[i][0];
const palette = ['#534044','#1e4656','#57432d','#334968','#34384d','#443958',
                 '#284c48','#54424a','#374d3a','#43435d','#584330'];
const cells = [];
let scene=-1, playing=false, elapsed=0, lastTime=0, raf=0, focusedCell=0;
let lab={}, worker, request=0, inflight=null, queued=null, result=null;
let board = new Uint8Array(121), damaged=false, preset='winner', failure='';
const live = () => scene===scenes.length;

function drawHardware() {
  let pins='', pcb='<rect x="-140" y="-75" width="880" height="750" fill="url(#dots)" opacity=".13"/>';
  for (let side=0;side<4;side++) {
    let paths='', leads='';
    for (let j=0;j<22;j++) {
      const x=111+18*j, left=j<11;
      const sign=left?-1:1, step=left?j:21-j;
      const y=38-6*(step%5), bend=step<5?48-step*5:15;
      const dx=step<5?70+9*step:0;
      const endX=x+sign*(bend+dx), endY=y-bend-(step>4?(4*step+4):0);
      const d=`M${x} 65V${y}l${sign*bend} ${-bend}L${endX} ${endY}`;
      const hot = (j+side*5)%8===1;
      paths+=`<path class="track${hot?' hot':''}" d="${d}"/><circle class="via${hot?' hot':''}" cx="${endX}" cy="${endY}" r="3.1"/>`;
      if (hot) paths+=`<path class="pulse" d="${d}" style="animation-delay:-${j*.21}s"/>`;
      leads+=`<use href="#pin" x="${x}"/>`;
    }
    const rotate=`rotate(${side*90} 300 300)`;
    pcb+=`<g transform="${rotate}">${paths}</g>`;
    pins+=`<g transform="${rotate}">${leads}</g>`;
  }
  $('pcb').innerHTML=pcb;
  $('pins').innerHTML=pins;
  $('lights').innerHTML=Array.from({length:8},(_,i)=>
    `<rect x="${412+10*i}" y="511" width="6" height="5" rx="1" fill="${i<3?'#ffcc39':'#50545b'}"/>`).join('');
  for (let i=0;i<121;i++) {
    const cell=document.createElement('button');
    cell.className='cell';
    cell.tabIndex=-1;
    cell.setAttribute('aria-disabled','true');
    cell.innerHTML=icon('star');
    cell.setAttribute('aria-label',`Row ${Math.floor(i/N)+1}, column ${i%N+1}`);
    cell.onclick=()=>{
      if (!live() || !lab.rows) return;
      moveFocus(i,false);
      board[i]^=1;
      preset='custom';
      renderTrial();
    };
    cell.onkeydown=e=>{
      const delta={ArrowLeft:-1,ArrowRight:1,ArrowUp:-N,ArrowDown:N}[e.key];
      if (delta && live()) {
        e.preventDefault();
        moveFocus(Math.min(120,Math.max(0,i+delta)),true);
      }
    };
    $('board').append(cell);
    cells.push(cell);
  }
  for (let i=0;i<512;i++) $('memory').append(document.createElement('i'));
  scenes.forEach(([,name],i)=>{
    const b=document.createElement('button');
    b.innerHTML=`<small>0${i+1}</small>${name}`;
    b.onclick=()=>go(i,playing);
    $('chapters').append(b);
  });
}

function moveFocus(i,focus) {
  cells[focusedCell].tabIndex=-1;
  focusedCell=i;
  cells[i].tabIndex=0;
  if (focus) cells[i].focus({preventScroll:true});
}

function paint(bits, colored=false, conflicts=false) {
  board=bits;
  let stars=0, lines='', contacts='';
  const hits=new Set(), map=lab.rules?.labels;
  if (conflicts) for (const [a,b] of lab.rules.pairs) if (board[a] && board[b]) {
    hits.add(a); hits.add(b);
    contacts+=`M${a%N*36+18} ${Math.floor(a/N)*36+18}L${b%N*36+18} ${Math.floor(b/N)*36+18}`;
  }
  $('board').classList.toggle('colored',colored);
  for (let i=0;i<121;i++) {
    stars+=board[i];
    const cell=cells[i], x=i%N*36, y=Math.floor(i/N)*36;
    cell.classList.toggle('on',!!board[i]);
    cell.classList.toggle('hit',hits.has(i));
    cell.setAttribute('aria-pressed',String(!!board[i]));
    if (colored) {
      cell.style.setProperty('--area',palette[map[i]]);
      if (x && map[i]!==map[i-1]) lines+=`M${x} ${y}v36`;
      if (y && map[i]!==map[i-N]) lines+=`M${x} ${y}h36`;
    }
  }
  $('star-count').textContent=stars+' '+(stars===1?'STAR':'STARS');
  $('overlay').innerHTML=`<path d="${lines}" fill="none" stroke="#c0cbd7" stroke-width="1.9" stroke-linecap="round"/>`+
    (hits.size<12?`<path d="${contacts}" fill="none" stroke="#ff7967" stroke-width="3" stroke-linecap="round"/>`:'')+
    '<path id="highlight" fill="none" stroke="#ffdc6b" stroke-width="3"/>';
}
function heroBoard() {
  // Illustrative opening only. Neither the program nor the solver can see it.
  const demo=new Uint8Array(121);
  for (const i of [2,7,11,16,21,25,30,34,39,48,54,55,62,68,71,86,89,95,102,109,115,118]) demo[i]=1;
  paint(demo);
}
function boot() {
  if (worker || failure) return;
  try {
    const url=URL.createObjectURL(new Blob([$('worker').textContent],{type:'text/javascript'}));
    worker=new Worker(url);
    URL.revokeObjectURL(url);
    worker.onerror=e=>fail(e.message || 'The simulator could not start.');
    worker.onmessage=({data})=>{
      if (data.kind==='error') { fail(data.reason); return; }
      if (data.kind==='result') {
        inflight=null;
        if (data.id===request) {
          result=data;
          drawResults();
          animate();
        }
        if (queued) submit(queued);
        return;
      }
      Object.assign(lab,data);
      if (data.kind==='found') lab.highlight=new Set(data.regionRows);
      if (data.kind==='loading') {
        if (scene===2) updateMemory(data.written);
      } else if (scene>=0) showStep();
    };
    worker.postMessage({kind:'init',payload:JSON.parse($('parts').textContent)});
  } catch (e) { fail(e.message); }
}
function fail(reason) {
  playing=false;
  failure=reason;
  result=null;
  $('test').hidden=true;
  $('loading').hidden=false;
  $('loading').querySelector('i').hidden=true;
  $('load-text').textContent='Simulation stopped. '+reason+' Open this file in a recent browser and restart.';
  $('main').disabled=$('alt').disabled=true;
  $('reset').hidden=false;
  $('caption').hidden=true;
}
function submit(job) {
  queued=null;
  inflight=job.id;
  worker.postMessage(job);
}
function renderTrial() {
  paint(board,true,true);
  for (const b of document.querySelectorAll('[data-board]'))
    b.setAttribute('aria-pressed',String(b.dataset.board===preset));
  result=null;
  drawResults();
  const job={kind:'trial',id:++request,board:board.slice(),damage:damaged};
  if (inflight===null) submit(job);
  else queued=job;
  buttons();
}
function label(el,text,at) {
  const out=$(el);
  if (at<0 || at>=text.length) {out.textContent=text;return;}
  const mark=document.createElement('mark');
  mark.textContent=text[at];
  out.replaceChildren(text.slice(0,at),mark,text.slice(at+1));
}
function drawResults() {
  const diff=result && result.first>=0;
  const index=diff ? result.first-125 : scene===4 ? 3 : -1;
  $('test').classList.toggle('bad',!!diff);
  label('original',result?.original ?? '…',index);
  label('proteus',result?.proteus ?? '…',index);
  $('verdict').className=!result?'pending':diff?'bad':'';
  $('verdict').innerHTML=!result?'Running both circuits…':diff?
    icon('bolt')+'First difference at clock '+(result.first+1):icon('check')+'All 9 pins match for 156 clocks';
  $('signals').disabled=!result;
  if (scene>=3 && scene<=5 && result) {
    if (diff!==damaged || result.first!==(damaged?128:-1)) {
      $('title').textContent='Unexpected result.';
      $('lede').textContent='Open Signals to inspect what the two circuits actually returned.';
      playing=false;
      buttons();
    } else {
      $('title').innerHTML=scenes[scene][3];
      $('lede').innerHTML=scenes[scene][4];
    }
  }
  if (live() && result) {
    $('caption').textContent=damaged?`One bit flipped in Proteus row ${result.fault.row}.`:
      (result.source[125]&256?'Both chips accept this board.':'Both chips reject this board.');
  } else if (live()) $('caption').textContent='Checking this board…';
}
function buttons() {
  const name=sceneName(scene);
  const main=$('main'),alt=$('alt');
  main.disabled=alt.disabled=!!failure;
  if (name==='start') {
    main.innerHTML=icon('play')+'Play demo';
    alt.innerHTML='Try a board'+icon('next');
  } else if (live()) {
    main.innerHTML=damaged?icon('again')+'Restore bit':icon('bolt')+'Flip one bit';
    main.disabled=!lab.rows || !!failure;
    alt.innerHTML=icon('again')+'Replay demo';
  } else {
    main.innerHTML=playing ? icon('pause')+'Pause' : icon('play')+'Play';
    alt.innerHTML=(scene===5?'Restore & try a board':'Next')+icon('next');
  }
}
function selectBoard(key) {
  if (!lab.winner) return;
  preset=key;
  if (key==='winner') board=lab.winner.slice();
  else if (key==='miss') board=lab.miss.board.slice();
  else {
    board=new Uint8Array(121).fill(key==='full'?1:0);
    if (key==='random') for (let i=0;i<lab.rules.total;) {
      const pos=Math.floor(Math.random()*121);
      if (!board[pos]) {board[pos]=1;i++;}
    }
  }
  renderTrial();
}
function go(next,auto=false) {
  if (failure) return;
  delete $('memory').dataset.count;
  const previous=scene;
  scene=next;
  playing=auto && scene>=0 && !live();
  elapsed=0;
  lastTime=performance.now();
  result=null; queued=null; request++;
  damaged=scene===5;
  preset=previous===5 || scene===4 || scene===5 ? 'miss':'winner';
  if (scene===3) preset='winner';
  app.dataset.scene=sceneName(scene);
  if (scene>=0) boot();
  if (!failure) showStep();
}
function showStep() {
  if (failure) return;
  const intro=scene===-1;
  const edit=live() && !!lab.rows;
  $('board').inert=!edit;
  for (const [i,cell] of cells.entries()) {
    cell.tabIndex=edit && i===focusedCell ? 0 : -1;
    cell.setAttribute('aria-disabled',String(!edit));
  }
  const info=scenes[scene];
  $('step').textContent=intro?'Jane Street’s ASIC puzzle':live()?'Your turn':`0${scene+1} / 06    ${info[1]}`;
  $('title').innerHTML=intro?startTitle:live()?'Test the copy.':info[3];
  $('lede').innerHTML=intro?startBody:live()?
    'Tap a square to add or remove a star. Aim for two in each row, column and region. No touching, even diagonally.':info[4];
  $('reset').hidden=intro;
  $('caption').hidden=!intro && !live();
  if (live() && !lab.rows) $('caption').textContent='';
  if (intro) $('caption').innerHTML='<span class="dot"></span>Browser simulation <span>·</span> About 40 seconds';
  $('probes').hidden=scene!==0 || !lab.probe;
  $('learned').hidden=scene!==1 || !lab.rules;
  $('program').hidden=scene!==2 || !lab.rules;
  $('choices').hidden=!live() || !lab.rows;
  $('test').hidden=scene<3 || !lab.rows;
  if (scene>=3 && scene<=5 && !result) {
    $('title').textContent=['Testing the winner…','Moving two stars…','Flipping one bit…'][scene-3];
    $('lede').textContent='Both circuits are reading the same board. We’ll check every pin on every clock.';
  }
  $('board-id').textContent=scene<2?'U1 · PUZZLE':scene===2?'U2 · PROTEUS':'U1 + U2 · INPUT';
  $('board-phase').textContent=intro?'STAR BATTLE':live()?'EDIT BOARD':info[1].toUpperCase();
  $('loading').hidden=intro || !!(scene===0?lab.probe:scene<=2?lab.rules:lab.rows);
  $('load-text').textContent=!lab.probe?'Trying boards…':!lab.rules?'Tracing the win signal…':'Programming Proteus…';
  if (intro) heroBoard();
  else if (scene===0 && lab.probe) {
    $('tries').textContent=fmt(lab.probe.count);
    $('misses').textContent=fmt(lab.probe.replies[0][1]);
    $('wins').textContent=lab.probe.wins;
  } else if (scene===1 && lab.rules) {
    $('groups').textContent=lab.rules.regions.length;
    $('stars').textContent=lab.rules.regions[0].target;
    $('pairs').textContent=lab.rules.pairs.length;
    paint(lab.winner.slice(),true);
  } else if (scene===2 && lab.rules) {
    paint(lab.winner.slice(),true);
    updateMemory(lab.rows || lab.written || 0);
  } else if (scene>=3 && lab.rows) {
    selectBoard(preset);
  } else if (scene>=3 && lab.winner) paint(lab.winner.slice(),true);
  buttons();
  animate();
}
function updateMemory(count) {
  $('row-count').textContent=`${count} / 512 rows`;
  for (const [i,el] of [...$('memory').children].entries())
    el.className=i<count?(lab.highlight.has(i)?'learned':'set'):'';
}
function playable() {
  if (scene===0) return !!lab.probe;
  if (scene===1) return !!lab.rules;
  if (scene===2) return !!lab.rows;
  return !!result;
}
function animate() {
  cancelAnimationFrame(raf);
  const time=performance.now();
  if (playing && playable() && !document.hidden) elapsed+=Math.min(100,time-lastTime);
  lastTime=time;
  const fraction=scenes[scene]?Math.min(1,elapsed/scenes[scene][2]):0;
  for (const [i,b] of [...$('chapters').children].entries()) {
    b.setAttribute('aria-current',scene===i?'step':'false');
    b.style.setProperty('--progress',i<scene?1:i===scene?fraction:0);
  }
  if (scene===0 && lab.probe) {
    const samples=lab.probe.samples;
    const k=reduced?8:Math.min(samples.length-1,Math.floor(fraction*14)*3+6);
    $('board-phase').textContent=samples[k].text;
    if ($('board').dataset.sample!==String(k)) {
      $('board').dataset.sample=String(k);
      paint(samples[k].board);
    }
  } else {
    delete $('board').dataset.sample;
    if (scene===1 && lab.rules && !reduced) {
      const part=Math.floor(fraction*4);
      $('highlight').setAttribute('d',part===0?'M2 2h392v32H2Z':part===1?'M2 2h32v392H2Z':
        part===2?regionContour(0):'');
    }
    if (scene===2 && lab.rows) {
      // Replay the completed load at a readable speed in the guided tour.
      const n=reduced || (!playing && !elapsed) ? lab.rows :
        Math.min(lab.rows,Math.floor(fraction*lab.rows*2.5));
      if ($('memory').dataset.count!==String(n) || !playing) {
        updateMemory(n);
        $('memory').dataset.count=String(n);
      }
    }
  }
  if (!playing) return;
  if (fraction>=1) {go(scene+1,true);return;}
  raf=requestAnimationFrame(animate);
}
function regionContour(k) {
  let d='';
  for (const i of lab.rules.regions[k].cells) {
    const x=i%11*36, y=Math.floor(i/11)*36, labels=lab.rules.labels;
    if (!x || labels[i-1]!==k) d+=`M${x+1} ${y}v36`;
    if (!y || labels[i-11]!==k) d+=`M${x} ${y+1}h36`;
    if (x===360 || labels[i+1]!==k) d+=`M${x+35} ${y}v36`;
    if (y===360 || labels[i+11]!==k) d+=`M${x} ${y+35}h36`;
  }
  return d;
}
function redrawTrace() {
  if (!result) return;
  const idx=Number($('clock').value)-1;
  const start=idx<125?Math.max(0,Math.min(idx-15,94)):125;
  const pinBits=n=>n.toString(2).padStart(9,'0');
  $('selected').textContent=String(idx+1)+' of 156';
  $('pin-plot').replaceChildren();
  $('pin-bits').replaceChildren();
  for (const [name,data] of [['Original',result.source],['Proteus',result.copy]]) {
    const section=document.createElement('div');
    const squares=[];
    data.slice(start,start+31).forEach((value,i)=>{
      const diff=value^result.source[i+start];
      for (let bit=8;bit>=0;bit--) {
        const fill=value&(1<<bit)?'var(--foreground)':'var(--border)';
        const border=diff&(1<<bit)?'stroke="var(--destructive)" stroke-width="1.8"':'';
        squares.push(`<rect x="${i*14+2}" y="${(8-bit)*8+2}" width="10" height="6" rx="1" fill="${fill}" ${border}/>`);
      }
    });
    section.innerHTML=`<b>${name} · clocks ${start+1}–${start+31}</b><svg aria-hidden="true" viewBox="0 0 434 74">${squares.join('')}<rect x="${(idx-start)*14+1}" y="1" width="12" height="72" rx="1" stroke="#e7a811" fill="none" stroke-width="2"/></svg>`;
    const plot=section.querySelector('svg');
    plot.onclick=e=>{
      $('clock').value=start+1+Math.min(30,Math.floor(e.offsetX*31/plot.getBoundingClientRect().width));
      redrawTrace();
    };
    $('pin-plot').append(section);
    const ch=data[idx]&255;
    for (const field of [name,pinBits(data[idx]),ch===32?'space':ch?String.fromCharCode(ch):'zero']) {
      const span=document.createElement('span');
      span.textContent=field;
      $('pin-bits').append(span);
    }
  }
}
function details(signals) {
  if (signals && !result) return;
  if (playing) {playing=false;buttons();animate();}
  $('dialog-title').textContent=signals?'Pin comparison':'How it works';
  $('notes').hidden=signals;
  $('trace').hidden=!signals;
  if (signals) {
    const {first,fault}=result;
    $('trace-summary').textContent=first<0?'All 1,404 pin samples match. Each reply starts at clock 126.':
      `The first difference is at clock ${first+1}. One changed bit is marked in red. Each reply starts at clock 126.`;
    $('clock').value=first<0?(result.original.includes('"')?129:126):first+1;
    const hex=x=>'0x'+(x>>>0).toString(16).padStart(8,'0');
    $('change').textContent=fault?`Bank B, row ${fault.row} changed from ${hex(fault.before)} to ${hex(fault.after)} for this test.`:
      'Proteus ran the recovered program without any changes.';
    redrawTrace();
  }
  $('details').showModal();
  $('details').scrollTop=0;
}
$('clock').oninput=redrawTrace;
$('main').onclick=()=>{
  if (scene===-1) go(0,true);
  else if (live()) {damaged=!damaged;renderTrial();}
  else {playing=!playing;lastTime=performance.now();buttons();animate();}
};
$('alt').onclick=()=>{
  if (scene===-1) go(scenes.length);
  else if (live()) go(0,true);
  else go(scene+1,playing);
};
$('reset').onclick=()=>{
  if (worker) worker.terminate();
  worker=null; lab={}; inflight=null; queued=null;
  failure='';
  $('loading').querySelector('i').hidden=false;
  go(-1);
  $('main').focus({preventScroll:true});
};
for (const b of document.querySelectorAll('[data-board]')) b.onclick=()=>selectBoard(b.dataset.board);
$('about').onclick=()=>details(false);
$('signals').onclick=()=>details(true);
$('close').onclick=()=>$('details').close();
$('details').onclick=e=>{if (e.target===$('details') && !$('details').matches(':hover')) $('details').close();};
$('save').onclick=()=>{
  if (!result) return;
  const receipt={version:1,simulation:true,source:'Star Battle reconstruction with n806 low',
    puzzleHz:100000,coreHz:60000000,rows:lab.rows,baseProgramSHA256:lab.hash,board:board.join(''),
    original:result.source,proteus:result.copy,firstDifferenceClock:result.first<0?null:result.first+1,
    outputs:'Bit 8 success, bits 7 to 0 character, one word per rising edge.',fault:result.fault};
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([JSON.stringify(receipt,null,2)],{type:'application/json'}));
  link.download='proteus-star-battle.json';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),3000);
};
document.addEventListener('visibilitychange',()=>{lastTime=performance.now();});
drawHardware();
go(-1);
