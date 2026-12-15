// SPDX-License-Identifier: Apache-2.0
import {scenarios, lessonResult} from './lessons.mjs';
const $=id=>document.getElementById(id);
const all=q=>[...document.querySelectorAll(q)];
const launchTitle=$('question').textContent, launchCopy=$('explain').innerHTML;
const labels=['Watch the first race','Change the tie rule','Cancel 1 tick later','Repeat the receipt','Try your own race'];
const chapters=['4-step demo','The tie','The rule','The delay','The receipt'];
const prompts=[
  [],
  ['Two messages are on the way','A seller is ready. You want to cancel. Watch the exchange receive both messages on the same tick.'],
  ['Same timing, new rule','Keep both messages at the same time. This time, the exchange will cancel if they tie.'],
  ['Your cancellation is one tick later','A tick is one step of the chip’s clock. The exchange still favors cancellations in a tie.'],
  ['One purchase, two receipts','The exchange will send the same purchase confirmation twice. How many shares will each program count?']
];
const roles={
  racer:['Sender chip','The Racer program sends both signals. You set when your cancellation arrives compared with the seller’s message.'],
  venue:['Exchange chip','The Venue program acts on the first signal it receives. For a tie, it checks the rule in memory row 15.']
};
const hints={
  priority:'When both messages arrive together, Buy completes the purchase and Cancel stops it. The exchange stores this rule in row 15.',
  timing:'Zero is a tie. Minus sends your cancel earlier, plus sends it later. Each tick is one chip clock, about 16.7 nanoseconds.',
  repeat:'Send the same reply twice. The exchange still acts only once. Can a program tell the second message is a copy?',
  careful:'Reads what each reply says and counts each purchase only once. This should match the exchange.',
  assumes:'Assumes reply #4 means you canceled successfully. It misses a purchase whenever #4 actually confirms a trade.',
  counts:'Counts every purchase confirmation it receives. A repeated confirmation makes it count the same 100 shares twice.'
};

export function setRole(name) {
  const note=$('role-note');
  note.hidden=!roles[name];
  if(note.hidden) return;
  note.className=name==='racer'?'sender':'exchange';
  [$('role-title').textContent,$('role-copy').textContent]=roles[name];
}
$('role-close').onclick=()=>$('role-note').hidden=true;

function hintsSetup(){
  const tip=$('tooltip');
  let open=null, pinned=false;
  function hide(){
    tip.hidden=true;
    if(open) open.setAttribute('aria-expanded','false');
    open=null;pinned=false;
  }
  function show(button, pin){
    if(button===open && pinned && pin){hide();return;}
    if(pinned && !pin) return;
    hide();open=button; pinned=pin;
    tip.textContent=hints[button.dataset.help||button.dataset.view];
    tip.hidden=false;
    button.setAttribute('aria-expanded','true');
    const r=button.getBoundingClientRect(), h=tip.offsetHeight, w=tip.offsetWidth;
    tip.style.left=Math.max(10,Math.min(innerWidth-w-10,(r.left+r.right-w)/2))+'px';
    tip.style.top=(r.top>h+15?r.top-h-9:r.bottom+9)+'px';
  }
  for(const b of all('[data-help],.tag,nav [data-view="racer"],nav [data-view="venue"]')){
    const role=roles[b.dataset.view];
    const explainOnly=Boolean(role);
    if(explainOnly) hints[b.dataset.view]=role[1];
    b.setAttribute('aria-expanded','false'); b.setAttribute('aria-controls','tooltip');
    b.setAttribute('aria-description',hints[b.dataset.help||b.dataset.view]);
    b.addEventListener('pointerenter',e=>{if(e.pointerType==='mouse')show(b,false);});
    b.addEventListener('pointerleave',()=>{if(!pinned && open===b)hide();});
    b.addEventListener('focus',()=>{if(b.matches(':focus-visible'))show(b,false);});
    b.addEventListener('blur',()=>{if(open===b)hide();});
    b.addEventListener('click',()=>explainOnly?hide():show(b,true));
  }
  document.addEventListener('pointerdown',e=>{if(!open?.contains(e.target))hide();});
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&open){hide();e.stopPropagation();}
  });
  window.addEventListener('resize',hide);
  window.addEventListener('scroll',hide,{passive:true});
}
hintsSetup();

// Small, color-matched drawings of the chips use the same two footprints as the scene.
for(const die of all('[data-die]')) {
  die.innerHTML='<svg viewBox="0 0 56 52" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><path opacity=".42" fill="currentColor" fill-opacity=".14" d="m2 31 26 14 26-14-26-15z"/><path opacity=".75" fill="#111820" d="m2 25 26 14 26-14-26-15z"/><path fill="#111820" d="M3 17v5l25 14 25-14v-5"/><path fill="currentColor" fill-opacity=".2" d="m3 17 25 14 25-14L28 3z"/><path fill="currentColor" fill-opacity=".55" d="m14 17 14 8 14-8-14-8z"/><path d="M28 31v5m-18-9v4m6-1v4m24-4v4m6-7v4"/></svg>';
}

export function createGuide(start,free) {
  let step=location.hash==='#explore'?-1:0;
  let resumeStep=0;
  const active=()=>step>=0;
  const lanes=[$('match-lane'),$('cancel-lane')];
  const action=$('advance'), title=$('question'), desc=$('explain');
  const bar=$('race-banner');
  function layout() {
    document.body.classList.toggle('guided',active());
    $('story').hidden=!active();
    $('sandbox').hidden=active();
    $('roles').hidden=step!==0;
    $('arrivals').hidden=step<1;
    $('receipts').hidden=true;
    $('skip').hidden=step===4;
    document.querySelector('.next-lab').hidden=step!==4;
    $('again').hidden=$('back').hidden=step<1;
    bar.hidden=true;
    if(!active())return;
    $('chapter').textContent=step?step+'/'+scenarios.length+' · '+chapters[step]:chapters[0];
    all('#steps b').forEach((item,i)=>item.classList.toggle('done',i<step));
    action.querySelector('span').textContent=labels[step];
    action.querySelector('i').hidden=step===4;
    if(!step){title.textContent=launchTitle;desc.innerHTML=launchCopy;}
  }
  function pending() {
    action.disabled=$('again').disabled=$('back').disabled=true;
    for(const btn of all('#story [data-trace]'))btn.disabled=true;
    if(step<1)return;
    layout();
    title.textContent=prompts[step][0];
    desc.textContent=prompts[step][1];
    action.querySelector('span').textContent='Running…';
    $('rule').textContent='If tied · '+(scenarios[step-1].policy==='fill'?'Buy':'Cancel');
    $('arrival-title').textContent='Arrival times';
    for (const line of lanes){
      line.style.setProperty('--travel','0%');
      line.classList.remove('arrived');line.querySelector('output').textContent='Waiting';
    }
  }
  function atTick(data,t,playing){
    if(step<1)return;
    const times=[data.match,data.cancel];
    // A lane traces the time until its actual rising edge. The two clocks around
    // the match are slowed down in app.mjs to make a one-tick lead visible.
    lanes.forEach((el,i)=>{
      const done=t>=times[i];
      el.classList.toggle('arrived',done);
      el.style.setProperty('--travel',Math.min(100,t/times[i]*100)+'%');
      el.querySelector('output').textContent=done?'Tick '+times[i]:'In transit';
    });
    if(playing){
      bar.hidden=false;
      const both=t>=Math.max(...times);
      bar.textContent=t<Math.min(...times)?'Sending both messages':
        !both?'Seller found first':data.match===data.cancel?'Both arrived together':'Cancel arrived one tick later';
    }
  }
  function finish(data){
    if(!active())return;
    layout();
    action.disabled=$('again').disabled=$('back').disabled=false;
    for(const btn of all('#story [data-trace]'))btn.disabled=false;
    if(!step)return;
    atTick(data,data.decision,false);
    const gap = data.cancel - data.match;
    $('arrival-title').textContent = gap===0 ? 'Tie · 0 ticks apart' :
      'Cancel '+Math.abs(gap)+(Math.abs(gap)===1?' tick':' ticks')+(gap>0?' late':' early');
    $('rule').textContent='If tied · '+(data.policy==='fill'?'Buy':'Cancel');
    [title.textContent,desc.textContent]=lessonResult(step,data);
    if(step===4){
      $('arrivals').hidden=true;$('receipts').hidden=false;
      all('.receipt').forEach((el,i)=>{
        el.querySelector('strong').textContent=data.positions[i]+' shares';
        el.classList.toggle('correct',data.positions[i]===data.positions[0]);
      });
    }
  }
  function choose(n, play=n>0) {
    // Experimenting is a reversible detour. Re-run the guide's inputs on
    // return, so its explanation never describes the visitor's custom race.
    if(n<0){
      resumeStep=step>0 && step<scenarios.length ? step : 0;
      $('tour').querySelector('span').textContent=resumeStep?'Resume demo':'Guided demo';
      $('tour').title=resumeStep?'Return to step '+resumeStep+' of '+scenarios.length+' with its original settings':'Start the guided demo';
    }
    step=n; layout();
    if(active())start(scenarios[Math.max(0,step-1)],play);
    else free();
  }
  action.onclick=()=>choose(step===4?-1:step+1);
  $('back').onclick=()=>choose(Math.max(0,step-1));
  $('again').onclick=()=>choose(step);
  $('skip').onclick=()=>choose(-1);
  $('tour').onclick=()=>choose(resumeStep,false);
  for(const btn of all('[data-tour]'))btn.onclick=()=>{
    $('instructions').close();choose(0);
  };
  layout();
  return {active,pending,finish,atTick,initial:()=>step===0,
    advance:()=>action.click(),exit:()=>choose(-1)};
}
