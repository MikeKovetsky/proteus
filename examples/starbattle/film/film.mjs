// SPDX-License-Identifier: Apache-2.0
import * as T from '../../trading-floor/dist/lib/three.module.min.js';
import {packages} from './packages.mjs';
const W=1920,H=1080,ink='#040810',white='#f6f9fc',muted='#abc1d2',slate='#334556',ora='#ff9e53',blue='#54e5f3',green='#7ef3bc',red='#ff777a',gold='#ffcd64';
const clamp=x=>Math.max(0,Math.min(1,x));
const p=(t,a,b)=>clamp((t-a)/(b-a));
const sm=x=>x*x*(3-2*x),s=(t,a,b)=>sm(p(t,a,b));
const mix=(a,b,x)=>a+(b-a)*x;
const between=(v1,v2,f)=>v1.map((v,i)=>mix(v,v2[i],f));
const E=(t,a,d=.65)=>1-Math.pow(1-p(t,a,a+d),3);
let c,t,net,assets,project;
function layer(a,fn,x=0,y=0,scale=1){
  if(a<=.001)return;
  c.save();c.globalAlpha*=clamp(a);c.translate(x,y);c.scale(scale,scale);fn();c.restore();
}
function enter(a,fn,dt=.55,dy=26){const f=E(t,a,dt);layer(f,fn,0,(1-f)*dy)}
function rect(x,y,w,h,color,r=0){
  c.beginPath();c.roundRect(x,y,w,h,r);c.fillStyle=color;c.fill();
}
function stroke(x,y,w,h,color,r=0,sz=2){
  c.beginPath();c.roundRect(x,y,w,h,r);c.strokeStyle=color;c.lineWidth=sz;c.stroke();
}
function line(x,y,X,Y,color,sz=2){
  c.beginPath();c.moveTo(x,y);c.lineTo(X,Y);c.strokeStyle=color;c.lineWidth=sz;c.stroke();
}
function dot(x,y,r,color,glow=0){
  c.save();c.shadowColor=color;c.shadowBlur=glow;c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fillStyle=color;c.fill();c.restore();
}
function circle(x,y,r,color,sz=2){
  c.strokeStyle=color;c.lineWidth=sz;c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.stroke();
}
function label(txt,x,y,size=44,color=white,weight=550,align='left',mono=false,spacing=null){
  c.font=weight+' '+size+'px '+(mono?'geist-mono':'geist')+', sans-serif';c.fillStyle=color;
  c.textAlign=align;c.textBaseline='alphabetic';c.letterSpacing=(spacing??(mono?0:-size*.034))+'px';
  c.fillText(String(txt),x,y);
}
function mono(txt,x,y,size=24,color=muted,align='left',weight=500,space=1){label(txt,x,y,size,color,weight,align,true,space)}
function eyebrow(txt,x,y,col=blue){rect(x,y-21,37,4,col);mono(txt,x+54,y-11,24,col,'left',550,2.6)}
function gradient(x,y,X,Y,stops,w=W,h=H){
  const g=c.createLinearGradient(x,y,X,Y);for(const [f,col] of stops)g.addColorStop(f,col);
  rect(0,0,w,h,g);
}
function glow(x,y,r,col,op=1){
  const g=c.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,col);g.addColorStop(1,col.slice(0,7)+'00');
  layer(op,()=>rect(x-r,y-r,r*2,r*2,g));
}
function check(x,y,r,color=green,w=4){
  c.save();c.lineJoin=c.lineCap='round';
  c.beginPath();c.moveTo(x-.8*r,y);c.lineTo(x-.2*r,y+.55*r);c.lineTo(x+r*.85,y-.62*r);
  c.strokeStyle=color;c.lineWidth=w;c.stroke();c.restore();
}
function brand(x=83,y=57,scale=1){
  layer(1,()=>{c.drawImage(assets.mark,0,0,45,50);label('Proteus',61,39,43,white,616)},x,y,scale);
}

const colNames=['Row','Column','Region'];
const range=n=>Array.from({length:n},(_,i)=>i);
const boardWin=()=>net.winner;
const sample=(u)=>net.samples[Math.min(43,Math.floor(6+u*37))];
const num=x=>x.toLocaleString('en-US');
const ch=(start,stop)=>p(t,start,stop);
function focusGroup(){
  if(t<23.62)return range(11).map(i=>44+i);
  if(t<24.47)return range(11).map(i=>i*11+7);
  if(t<26.69)return net.groups[6];
  if(t<29.43)return [36,37,38,47,48,49,58,59,60];
  return null;
}
// All three packages in the earlier film shared these dimensions.
// Keep one puzzle lid and one fully exposed die in this sequence.
function layout(live) {
  if (live) {
    const a=live.angle || 0;
    return {cam:[34.6,1.28,0,-61],puzzle:{x:-14,rot:0,region:true,bits:live.bits,
        touch:live.touch,hover:live.hover},
        chip:{x:14,rot:-.11+a,tilt:.26,source:live.source,progress:live.progress,edit:live.edit}};
  }
  if(t<6){
    const u=ch(0,6), ease=s(t,0,2.85);
    const size=21.1+5.8*ease-.6*u;
    return {cam:[size,.46+.29*ease,0,-10],
      puzzle:{x:-10.66-.68*ease,y:.17*Math.sin(t),rot:.23-.26*u,tilt:-.11,
        bits:net.hint,region:true,touch:false},
      chip:{x:10.66+.68*ease,y:.19*Math.cos(t),rot:-.23+.31*u,tilt:.035,
        source:'hint',progress:ch(.1,5.6),scan:-11+23*ch(.25,2.4)}};
  }
  if (t<17.38) {
    const u=ch(6,17.38),a=ch(12.64,15.97);
    return {cam:[25.1-u*1.12,.975+.14*u,428,-12],puzzle:{
      rot:-.19+.3*u,tilt:.018,y:.14*Math.sin(t*.91),bits:t<12.5?net.example:sample(a).board,
      reveal:s(t,8.35,10.33)}};
  }
  if (t<22.53) {
    const u=ch(17.38,22.53);
    return {cam:[19.6+6*s(t,18.8,22.53),.46+.88*s(t,17.55,22.52),482,-22],
            puzzle:{rot:.44-.54*u,bits:net.example,region:t>=21.7,tilt:-.025}};
  }
  if(t<32.03) {
    const u=ch(22.53,32.03);
    return {cam:[25.55-.85*s(t,26,29)+1.5*s(t,29.7,32.03),1.38-.38*s(t,29.45,32.03),424,-15],
         puzzle:{rot:-.091+.077*u+.112*s(t,29.4,32.03),bits:boardWin(),region:true,focus:focusGroup()}};
  }
  if(t<39.02) {
    const u=ch(32.03,39.02),a=ch(32.25,34.45),play=t>=34.55;
    return {cam:[24.8-2.1*u,1.11-.46*s(t,34.35,39),424,-25],
      chip:{source:play?'win':'load',progress:play?ch(34.55,38.72):a,rot:-.18+.41*u,
        power:.43+.57*a,scan:-12+24*(play?ch(35,38.7):a)}};
  }
  if(t<42.42) {
    const u=s(t,39.1,42.0);
    return {cam:[25.8-4*u,1.39-.25*u,431,-10+118*u],
      puzzle:{bits:boardWin(),region:true,rot:-.08+.14*u,move:s(t,39.75,40.89),touch:t>=40.89}};
  }
  if(t>=46.6 && t<49.59) {
    const u=s(t,46.6,49.59);
    return {cam:[19.9-1.77*u,.89+.21*u,540,1],
      chip:{source:t<48.02?'hint':'fault',progress:.72+.22*u,rot:2.96+.24*u,edit:true}};
  }
  if(t>=58.03) return {cam:null};
  const a=t<46.60, fixed=t>=55.10, drift=Math.sin((t-42)*.54);
  return {cam:[32.93+drift*.43,.77+drift*.067,0,-125],
    puzzle:{x:-13.89,rot:.126-.055*drift,tilt:-.076,bits:net.hint,touch:true,region:true},
    chip:{x:13.89,rot:-.154+.054*drift,source:a?'hint':fixed?'repair':'fault',
      progress:a?ch(42.40,45.28):fixed?ch(55.1,57.54):ch(49.6,53),edit:!a&&!fixed}};
}

function flag(x,y,txt,col=green,ok=true){
  dot(x+8,y-12,7,col,14); label(txt,x+34,y,39,col,550);
}
function nameTag(x,y,txt,color) {
  label(txt,x,y,47,color,595,'center');
}
function chipReply(text,x,y,accent,index=-1,bad=false){
  const advance=39, left=x-advance*(text.length-1)/2;
  for(let i=0;i<text.length;i++){
    const X=left+advance*i;
    if(i===index){
      const tone=bad?red:gold;
      glow(X,y-18,98,tone,.16);rect(X-19,y-56,38,75,tone+'2f',7);stroke(X-19,y-56,38,75,tone,7,2.4);
    }
    label(text[i],X,y,61,i===index?gold:accent,600,'center',true,0);
  }
}
function resultLine(text,error=false){
  const col=error?red:green;
  label(text,W/2,863,41,col,540,'center');
}
function pairText(outcome,interactive=false) {
  const left=interactive?504:505, right=W-left;
  const Y=interactive?138:155;
  nameTag(left,Y,'Jane Street’s chip',ora);nameTag(right,Y,'Proteus',blue);
  if(!outcome){
    label('Running both circuits…',960,866,46,muted,530,'center');return;
  }
  const {original,proteus,first}=outcome;
  const reveal=interactive?1:ch(42.68,43.8);
  const hit=first>=0, idx=hit?first-125:original.indexOf('"');
  const q=idx>=0 && (interactive||t>44.7)?idx:-1;
  const messages=[original,proteus];
  for(const [i,txt] of messages.entries()) {
    const visible=txt.slice(0,Math.round(txt.length*reveal)).padEnd(txt.length,' ');
    chipReply(visible,i?right:left,interactive?906:759,white,q,hit&&i===1);
  }
  const f=interactive?1:t<46.6?s(t,43.71,44.18):1;
  const detected=hit && (interactive || t>=52.54);
  layer(f,()=>{
    if(hit && !detected)resultLine('Quotation mark  →  space',true);
    else if(detected) resultLine('First difference at clock '+(first+1),true);
    else resultLine('All 9 pins match for 156 clocks');
  },0,interactive?147:0);
}
function probeText(){
  const u=ch(12.65,15.96);
  eyebrow('ONLY THE PINS',102,235,ora);
  label(num(Math.round(2212*u)),98,395,151,white,625);
  label('boards tried',103,459,53,muted,500);
  const reveal=E(t,15.71,.35);
  if(reveal>0){
    layer(reveal,()=>flag(105,629,'No winner',red),0,16*(1-reveal));
    return;
  }
  const item=sample(u);
  line(104,544,771,544,slate,2);
  mono(item.text,108,631,57,ora,'left',575,2.6);
}
function logicText(){
  eyebrow('RECONSTRUCTED CIRCUIT',102,224,ora);
  label('Trace the wiring',100,326,83,white,585);
  const progress=ch(17.9,21.39);
  const r=net.fanIn;
  const glowTime=progress*6;
  function tree(node,x,y,k,span){
    if (glowTime<k-.92)return;
    const lit=Math.max(.06,1-Math.abs(k-glowTime));
    const radius=k<3?9:5;
    const col=node[0]<0?ora:gold;
    for(const [i,next] of node.slice(1).entries()){
      const y2=y+(i-.5)*span/2;
      const x2=x+113;
      c.beginPath();c.moveTo(x,y);c.lineTo(x+44,y);c.lineTo(x+44,y2);c.lineTo(x2,y2);
      c.strokeStyle=glowTime>k?ora+'b8':'#293a4c';c.lineWidth=2.1;c.stroke();
      if(glowTime>k && glowTime<k+1)dot(x2,y2,5,col,13);
      tree(next,x2,y2,k+1,span/2);
    }
    dot(x,y,radius,col,lit*21);
    if(node[0]<0)dot(x,y,radius*.53,ink);
  }
  tree(r,240,609,0,423);
  mono('WIN',106,619,30,ora,'left',575,2.5);
  line(180,609,234,609,ora,3);
}
function winText(){
  eyebrow('STAR BATTLE',104,262,ora);
  label('One solution',99,393,97,white,610);
  const d=E(t,30.03,.4);
  layer(d,()=>{
    const s=net.tests.win.original;
    mono(s.slice(0,Math.round(s.length*ch(30.02,30.9))),104,530,53,gold,'left',550,0);
    if(t>30.88)flag(106,670,'Winning board',green);
  },0,12*(1-d));
}
function ruleText(){
  if(t>=29.70)return winText();
  eyebrow('RULES FOUND',104,233,ora);
  label('Two stars',98,369,110,white,590);
  for(const [i,str] of ['In each row','In each column','In each region'].entries()) {
    const u=E(t,[22.62,23.62,24.47][i],.30);
    layer(u,()=>{
      check(128,463+81*i,14,gold,4.4);label(str,173,479+81*i,49,white,510);
    },16*(1-u),0);
  }
  enter(26.66,()=>flag(111,760,'No touching',ora),.35,12);
}
function memoryText() {
  const load=ch(32.25,34.45);
  eyebrow('INSIDE PROTEUS',104,220);
  if(t<34.56){
    label('Load the rules',100,345,89,white,600);
    const amount=Math.floor(t<34.45?load*net.rows:net.rows);
    for(let n=0;n<512;n++){
      const lit=n<amount;
      rect(105+21*(n%32),422+12*Math.floor(n/32),17,8,lit?(n%8===0?'#b8feff':blue):'#233446',2);
    }
    mono(amount+' / 512 rows',108,705,43,blue,'left',525,0);
    return;
  }
  label('On its own',100,344,97,white,600);
  const count=Math.min(121,Math.max(0,Math.floor(ch(34.55,38.72)*156)-4));
  const row=Math.min(10,Math.floor(count/11)),x=106,side=58;
  for(let i=0;i<11;i++){
    const j=row*11+i,shine=j===count-1;
    const col=j<count?blue:slate;
    rect(x+i*side,466,51,62,shine?blue:'#112334',6);
    mono(net.winner[j],x+i*side+25.5,511,38,shine?ink:col,'center',560,0);
  }
  mono(count+' / 121 squares',106,618,41,white,'left',515,0);
  label('One square per clock',105,715,44,blue,505);
}
function moveText(){
  eyebrow('A DIFFERENT BOARD',103,237,ora);
  label('Two stars move',97,358,88,white,590);
  for(let i=0;i<3;i++){
    label(colNames[i]+' counts',106,478+81*i,46,white,510);
    check(597,463+81*i,15,green,5);
  }
  enter(40.91,()=>flag(106,758,'Two stars touch',red),.27,13);
}
function faultText(){
  const fault=net.tests.fault;
  const {row}=fault.fault;
  const state=t>=48.02;
  const bits=(state?fault.copy:fault.source)[fault.first].toString(2).padStart(8,'0');
  const pop=s(t,47.02,47.51);
  eyebrow('PROTEUS MEMORY',104,243,blue);
  label('One bit',99,376,119,white,590);
  const a=project(1);
  const y=493;
  mono('Bank B  /  row '+row,106,y,36,blue,'left',540,1);
  c.beginPath();c.moveTo(493,y-12);c.lineTo(660,y-12);c.lineTo(a[0]-53,a[1]);c.lineTo(a[0],a[1]);
  c.lineJoin='round';c.strokeStyle=blue+'aa';c.lineWidth=2.4;c.stroke();
  dot(a[0],a[1],7,gold,15);circle(a[0],a[1],14+3*Math.sin(7*t),gold,3);
  for(let i=0;i<8;i++){
    const x=106+75*i;
    rect(x,566,63,79,'#182638',7);
    if(i===6)layer(pop,()=>{rect(x,566,63,79,state?red:gold,7)});
    mono(bits[i],x+31,624,53,i===6&&pop>.65?ink:white,'center',620,0);
  }
  label(state?'Space':'Quotation mark',106,752,50,state?red:gold,540);
}
function captions(){
  const cue=assets.timing.cues.find(([a,b])=>a<=t&&t<b);
  if(!cue)return;
  const lines=cue[2].split('\n');
  const y=lines.length===2?949:995;
  for(const [i,str] of lines.entries()){
    c.save();
    c.shadowColor='#000000f0';c.shadowBlur=10;c.shadowOffsetY=3;
    label(str,960,y+i*58,49,'#ffffff',485,'center',false,-.95);
    c.restore();
  }
}
function overlay(live,cc){
  gradient(0,0,0,H,[[0,'#020611bc'],[.2,'#0409120d'],[.69,'#04091200'],[.835,'#040912d8'],[1,'#03070eff']]);
  if((t>=6 && t<42.42 || t>=46.6 && t<49.59)&&!live){
    gradient(0,0,1110,0,[[0,'#040810ff'],[.53,'#040810f9'],[.75,'#040810d3'],[1,'#04081000']]);
  }
  if(!live&&t>=58.03) {
    const v=E(t,58.03,.47);
    rect(0,0,W,H,ink);
    glow(810,542,700,'#57331d',.19);
    layer(v,()=>{
      c.drawImage(assets.mark,614,480,110,122);
      label('PROTEUS',760,587,124,white,590,'left',false,7);
    },0,17*(1-v));
    return;
  }
  brand(73,50,.91);
  mono('DIGITAL SIMULATION   /   100 kHz',1844,84,24,'#a7bfd1','right',500,1.65);
  if(live) {pairText(live.outcome,true);return;}
  if(t<6) {
    const u=E(t,.36,.72);
    layer(u,()=>{
      nameTag(474,177,'Jane Street’s chip',ora);nameTag(1446,177,'Proteus',blue);
    },0,20*(1-u));
  } else if(t<12.50){
    eyebrow('JANE STREET’S PUZZLE',104,269,ora);
    label('Star Battle',96,412,119,white,612);
    const n=Math.round(121*s(t,8.35,10.33));
    if(t>=8.33) {
      for(let i=0;i<121;i++)rect(108+(i%41)*16,515+Math.floor(i/41)*17,11,11,i<n?(net.example[i]?gold:'#b46937'):'#22303e',2);
      if(t<10.78)mono(n+' squares',107,683,45,muted,'left',525,0);
      else mono(net.tests.example.original,107,688,58,gold,'left',565,3);
    }
  } else if(t<17.38) probeText();
  else if(t<22.53) logicText();
  else if(t<32.03) ruleText();
  else if(t<39.02) memoryText();
  else if(t<42.42) moveText();
  else if(t<46.60) pairText(net.tests.hint);
  else if(t<49.59) faultText();
  else pairText(t<55.1?net.tests.fault:net.tests.repair);
  if(cc)captions();
}


// Decode an immutable sample. SRAM words are little endian, unaligned in
// the compact file. Only material brightness and timing are illustrative.
export function createFilm(canvas,data){
  net=data.shots; assets=data;
  c=canvas.getContext('2d',{alpha:false});
  const renderer=new T.WebGLRenderer({antialias:true,powerPreference:'high-performance',preserveDrawingBuffer:true});
  renderer.setSize(W,H,false);
  const scene=new T.Scene(),camera=new T.PerspectiveCamera(27,16/9,.05,240);
  const {units,sky}=packages(scene,net);
  const stride=net.count+4096;
  const memory=new Uint32Array(1024);
  const buffer=new Uint8Array(memory.buffer);
  const ray=new T.Raycaster();
  function hit(x,y) {
    const grid=units[0].surface.grid;
    ray.setFromCamera(new T.Vector2(x*2-1,1-y*2),camera);
    const local=ray.ray.clone().applyMatrix4(new T.Matrix4().copy(grid.matrixWorld).invert());
    const v=local.intersectPlane(new T.Plane(new T.Vector3(0,1,0),-.08),new T.Vector3());
    if(!v || Math.abs(v.x)>=5.5 || Math.abs(v.z)>=5.5)return -1;
    return (5+Math.round(v.z))*11 + 5+Math.round(v.x);
  }
  function draw(time,cc=true,live=null){
    t=time;
    const view=layout(live);
    if(view.cam){
      const [size,elev,dx=0,dy=0]=view.cam;
      const d=size/(2*Math.tan(camera.fov*Math.PI/360));
      camera.position.set(0,d*Math.sin(elev),d*Math.cos(elev));
      camera.lookAt(0,0,0);
      camera.setViewOffset(W,H,-dx,-dy,W,H);
      camera.updateProjectionMatrix();camera.updateMatrixWorld();
      sky.rotation.y=t*.012;sky.position.y=Math.sin(t*.12)*2.6;
      for(const side of [0,1]){
        const part=side?view.chip:view.puzzle;
        const {obj,surface,haze}=units[side];
        obj.visible=!!part;
        if(!part)continue;
        const {x=0,y=0,z=0,rot=0,tilt=0,source='win',progress=0,power=1,scan=-99,edit=false}=part;
        obj.position.set(x,y,z);obj.rotation.set(tilt,rot,0,'YXZ');
        haze.material.opacity=.23+.04*Math.cos(t+side);
        if(!side) {surface.update(t,part);continue;}
        const [start,count]=net.activity[source];
        const pos=(start+Math.round(clamp(progress)*(count-1)))*stride;
        const raw=live?.frames || assets.frames;
        const j=live?.frames?Math.round(clamp(progress)*155)*stride:pos;
        const frame=raw.subarray(j,j+net.count);
        buffer.set(raw.subarray(j+net.count,j+stride));
        const highlight=live?live.outcome?.fault?.row:edit?net.slots[0]:null;
        surface.update(frame,memory,power,scan,highlight);
        surface.lamp.material.opacity=power*(.13+.04*Math.sin(2*t));
      }
      renderer.render(scene,camera);
      c.drawImage(renderer.domElement,0,0,W,H);
      project=index=>{
        const u=units[index];
        const v=u.surface.mem.localToWorld(u.surface.rowPoint.clone()).project(camera);
        return [(1+v.x)*W/2,(1-v.y)*H/2];
      };
    }
    overlay(live,cc);
  }
  return {draw,hit};
}
