// SPDX-License-Identifier: Apache-2.0
import * as T from '../../trading-floor/dist/lib/three.module.min.js';
import {bench} from "./bench.mjs";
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

const X=11.25;
const ch=(a,b)=>p(t,a,b), ease=(a,b)=>s(t,a,b);
const camera=(a,b,start,end)=>between(a,b,ch(start,end));
const fmt=n=>Math.round(n).toLocaleString('en-US');
const hex=n=>n.toString(16).padStart(2,'0').toUpperCase();
const two=()=>({controller:{x:-X},original:{x:X},active:true});
const swapped=(mode,progress)=>({controller:{x:-X},proteus:{x:X,mode,progress},active:true});
const dark=()=>{
  gradient(0,0,1130,0,[[0,'#030810ff'],[.48,'#040810f8'],[.77,'#040810bb'],[1,'#04081000']]);
};
function setup(){
  // View tuple: focus position, yaw, elevation, vertical extent and optical shift.
  if(t<0)return {board:false,cam:[0,1.55,0,0,.67,31,399,-46],
    original:{x:-3.5,z:-8,rot:-.23,y:1.29},
    proteus:{x:3.17,z:7.27,rot:.22,y:1.26,mode:'read',progress:.19}};
  if(t<9.5){
    const a=camera([X,2.45,0,.51,.48,14.7,446,42],[X,2.05,0,.09,.87,24.7,435,-15],0,7.57);
    const zoom=ease(6.25,7.55);
    return {...two(),cam:between(a,[0,1.8,0,.054-.07*ch(7.5,9.5),.85,30.5,0,-38],zoom),
      shade:1-zoom,active:t>7.38};
  }
  if(t<13.29){
    const u=ch(9.5,13.29);
    return {cam:camera([0,1.82,0,-.49,.44,15.8,453,-33],[0,1.74,0,-.14,.9,22.1,437,-12],9.5,13.29),
      board:false,solo:true,proteus:{y:.14*Math.sin(u*5),tilt:-.035,mode:'probe',progress:u,scan:mix(-12,12,u)}};
  }
  if(t<21.89){
    return {...two(),cam:camera([X,1.66,0,-.18,.98,24.4,444,-17],[X,1.91,0,.06,1.21,25.1,447,-24],13.29,21.89),
      solo:true,original:{x:X,unlocked:t>=18.83&&t<20.7}};
  }
  if(t<27.48){
    return {cam:camera([0,1.6,0,-.05,.79,30.6,0,-58],[0,1.6,0,.04,.94,31.7,0,-76],21.89,27.48),
      original:{x:X,unlocked:t>25.88},proteus:{x:-X,mode:'probe',progress:ch(21.93,27.38)},active:true};
  }
  if(t<30.69){
    const u=ch(27.66,30.06);
    return {cam:camera([-X,1.9,0,.23,.71,19.86,486,6],[-X,1.87,0,-.13,.98,22.86,447,-16],27.48,30.69),
      solo:true,proteus:{x:-X,mode:'load',progress:u,power:.55+.45*u,scan:mix(-13,13,u)}};
  }
  if(t<35.53){
    const exit=ease(31.12,32.23),arrive=1-ease(31.84,33.08);
    return {cam:camera([0,1.82,0,.038,.82,30.8,0,-46],[0,1.63,0,-.045,.695,30.3,0,-49],30.69,35.53),
      controller:{x:-X},
      original:exit===1?null:{x:X+14*exit**2,y:exit*18,z:exit*5.41,rot:exit*.39,tilt:-.11*exit},
      proteus:arrive===1?null:{x:X+3.75*arrive,y:21*arrive,z:-arrive*4,rot:-arrive*.4,mode:'locked',progress:ch(33.17,35.53)},
      active:t>33.23};
  }
  if(t<37.94){
    const u=ease(35.53,37.94);
    return {...swapped('read',ch(35.53,37.94)*.09),
      cam:between([0,1.48,0,-.047,.71,24,0,-17],[0,.29,0,.03,1.19,6.28,0,-44],u)};
  }
  if(t<43.24)return {};
  if(t<46.88){
    return {...swapped(t<45.06?'read':'empty',t<45.06?ch(43.24,44.6):ch(45.07,46.83)),
      cam:camera([X,1.82,0,-.18,1.08,24.6,471,-31],[X,1.9,0,.1,.74,20.91,482,3],43.24,46.88),solo:true};
  }
  if(t<52.05){
    return {...swapped('read',ch(46.88,52.05)),
      cam:camera([0,1.43,0,.075,.72,32.7,0,8],[0,1.32,0,-.055,.645,32.2,0,-6],46.88,52.05)};
  }
  if(t<55.38){
    const u=ch(52.05,55.38);
    return {cam:camera([X,2.22,0,2.72,.95,19.53,637,40],[X,2.34,0,3.33,1.19,15.2,681,79],52.05,55.38),
      solo:true,proteus:{x:X,progress:.10+.105*u,mode:t<54.01?'read':'fault',highlight:true}};
  }
  if(t<58.9){
    return {board:false,cam:camera([0,1.53,0,.014,.85,33,0,-159],[0,1.67,0,-.025,.79,32,0,-157],55.38,58.9),
      original:{x:-13.89,rot:.14},proteus:{x:13.89,rot:-.15,mode:'fault',progress:ch(55.38,58.84)}};
  }
  return {};
}
function name(text,x,y,color=white,size=45){
  label(text,x,y,size,color,578,'center');
}
function title(text,x=99,y=397,size=100){
  label(text,x,y,size,white,595);
}
function alert(text,x,y,color=green,size=42){
  dot(x+10,y-14,7,color,15);
  label(text,x+36,y,size,color,533);
}
function commandStrip(on,y){
  for(const [i,key] of net.key.entries()){
    const x=104+i*193,a=on[i],active=a>.8;
    rect(x,y,149,106,active?'#342a1c':'#101d2d',11);
    stroke(x,y,149,106,active?gold:'#465363',11);
    mono(active?hex(key):'··',x+74.5,y+76,65,active?gold:muted,'center',570,1);
    if(i<2){
      const xp=x+160;
      line(xp,y+52,xp+20,y+52,muted,3);
      line(xp+13,y+44,xp+21,y+52,muted,3);
      line(xp+13,y+60,xp+21,y+52,muted,3);
    }
    if(a>0&&a<1)glow(x+72,y+51,137,gold,a*(1-a)*1.9);
  }
}
function firstAct(){
  if(t<9.5){
    const focus=ease(.06,.74)*(1-ease(6.16,6.65));
    layer(focus,()=>{
      eyebrow('A DISCONTINUED CHIP',104,278,gold);
      title('The last one',97,424,104);
      const lost=[['Manufacturer','Closed'],['Manual','Missing'],['Source code','Missing']];
      for(const [i,[k,v]] of lost.entries()){
        const a=[2.99,4.75,5.72][i],y=555+i*74;
        enter(a,()=>{
          line(106,y-51,714,y-51,'#354051',1.5);
          label(k,106,y,39,muted,456);label(v,709,y,38,white,518,'right');
        },.5,7);
      }
    },-30*(1-focus));
    enter(7.22,()=>{
      name('The machine',536,176,white);
      name('Last working chip',1384,176,gold);
    },.42);
  } else if(t<13.29){
    enter(9.52,()=>{
      eyebrow('THE STAND-IN',107,312);
      title('Proteus',96,493,154);
      label('Programmable protocol emulator',104,592,45,white,469);
      const u=ease(9.82,12.04);
      line(107,662,106+605*u,662,blue,4);
    });
  } else if(t<21.89){
    eyebrow('THE ORIGINAL',104,241,gold);
    title(t<19.22?'Hidden message':t<20.7?'Unlocked':'Locked again',99,364,t<19.22?91:96);
    commandStrip([17.38,18,18.61].map(a=>ch(a,a+.2)),444);
    const reveal=ease(19.14,19.63);
    for(let i=0;i<8;i++){
      const visible=i<8*reveal&&t<20.7;
      const x=105+74*i;
      rect(x,614,64,84,visible?'#10312b':'#1b2634',7);
      if(visible)mono(net.answer[i],x+32,676,52,green,'center',600,0);
      else dot(x+32,655,6,t>=20.7?muted:gold);
    }
    if(t>19.3)enter(19.32,()=>label(t<20.7?'Read 1':'Read 2   ·   No message',105,785,40,t<20.7?green:muted,495));
  }
}
function readout(txt,x,y,color=white,mark=false){
  const advance=50;
  const left=x-3.5*advance;
  if(mark){glow(left,y-25,83,color,.25);rect(left-24,y-66,49,84,color+'19',5);stroke(left-24,y-66,49,84,color,5,2.6);}
  for(const [i,glyph] of [...txt].entries())mono(glyph,left+advance*i,y,69,i===0?color:white,'center',610,0);
}
function learning(){
  if(t<27.48){
    name('Proteus',555,152,blue);
    name('Original',1365,152,gold);
    if(t<25.85){
      const q=fmt(net.queries*ch(22.23,24.87));
      name(q+' probes sent',960,856,white,51);
    }else{
      name('Software found the sequence',715,857,white,44);
      mono(net.key.map(hex).join('   '),1282,856,47,gold,'center',580,1);
    }
  }else if(t<30.69){
    eyebrow('FROM PROBE TO REPLACEMENT',105,256);
    title('Load the rules',99,391,96);
    const n=Math.round(net.rows*ch(27.66,30.06));
    for(let i=0;i<512;i++){
      const color=i<n?(i%8===0?'#c9f8ff':blue):'#27394a';
      rect(107+21*(i%32),478+13*Math.floor(i/32),17,9,color,2);
    }
    mono(n+' / 512 rows',107,778,47,n===net.rows?green:blue,'left',520,0);
  }else if(t<35.53){
    name('Same controller',496,175,white);
    if(t<31.56)name('Original',1420,175,gold);
    if(t>32.96)enter(32.96,()=>name('Proteus',1420,175,blue));
    const off=t>34.26;
    const x=off?728:738;
    const col=off?green:gold;
    const f=ease(34.18,34.43);
    stroke(x-16,821,82,43,col,24,3);
    dot(x+4+(1-f)*41,842,13.3,col,10);
    label(off?'Learning software off':'Learning software on',x+92,856,42,white,510);
  }else{
    const f=ease(35.62,36.33);
    layer(f,()=>{
      gradient(0,0,0,422,[[0,'#030810ed'],[1,'#03081000']]);
      name('Controller',377,220,white,45);name('Proteus',1552,220,blue,45);
      const x=829;
      line(x,204,x+257,204,blue,3);
      line(x+18,189,x,204,blue,3);line(x+18,219,x,204,blue,3);
      mono('REPLY',948,180,29,blue,'center',560,2);
      name('6 MHz',960,838,white,74);
    });
  }
}
function clock(){
  rect(0,0,W,H,ink);glow(935,518,1100,'#0f455c',.35);
  const bits=net.raw.edges.slice(8,16),a=bits[0]-5;
  const start=405,unit=16.94;
  const px=n=>start+(n-a)*unit;
  const edge=bits[0]+(t-39.99)/.034;
  const until=px(Math.min(edge,bits[7]+5));
  eyebrow('FIRST LETTER   /   SLOWED DOWN',103,222);
  title('One bit per clock',98,330,77);
  function path(y,mask,color){
    const samples=net.raw.pins.filter(([n])=>n<=a+80);
    const v=(n)=>y-((samples.findLast(([k])=>k<=n)[1]&mask)?81:0);
    function trace(col,width){
      c.strokeStyle=col;c.lineWidth=width;c.lineJoin='round';c.beginPath();c.moveTo(start,v(a));
      for(const [n] of samples){
        if(n<=a)continue;
        c.lineTo(px(n),v(n-1));c.lineTo(px(n),v(n));
      }
      c.lineTo(px(a+80),v(a+80));c.stroke();
    }
    trace('#405469',4);
    c.save();c.beginPath();c.rect(0,300,Math.max(0,until),580);c.clip();
    c.shadowColor=color;c.shadowBlur=15;trace(color,5);c.restore();
    return v;
  }
  label('Clock',105,474,46,gold,551);
  label('Reply',105,659,46,blue,551);
  path(499,1,gold);const level=path(686,4,blue);
  for(const [i,k] of bits.entries()){
    const x=px(k), lit=edge>=k;
    const col=lit?blue:slate;
    c.setLineDash([7,10]);line(x,388,x,731,lit?'#5aabb9':'#293948',2);c.setLineDash([]);
    dot(x,level(k),lit?10:6,col,lit?20:0);
    rect(x-38,756,76,86,lit?'#14333f':'#112232',8);
    mono(lit?(net.raw.rx[1]>>(7-i)&1):'·',x,819,55,lit?white:muted,'center',570,0);
  }
  if(until>=start&&edge<bits[7]+5){
    glow(until,605,242,blue,.07);
    line(until,391,until,852,white,2);
  }
  if(edge>=bits[7])enter(42.37,()=>mono('01001010  =  '+net.answer[0],1762,316,55,green,'right',580,1),.28,8);
}
function finish(){
  if(t<46.88){
    const again=t>=45.33;
    eyebrow('WHAT THE CONTROLLER READS',106,237);
    title(again?'Second read':'First read',99,391,99);
    for(let i=0;i<8;i++){
      const x=108+85*i;
      rect(x,492,75,94,again?'#14212d':'#14323a',8);
      mono(again?hex(net.relocked[i]):net.answer[i],x+37.5,560,again?40:59,again?muted:blue,'center',610,0);
    }
    alert(again?'No message':'Message received',104,715,again?muted:green,46);
  }else if(t<52.05){
    const n=Math.round(net.transactions*(1-Math.pow(1-ch(47,49.39),1.85)));
    name(fmt(n)+' transactions',960,220,white,85);
    if(n===net.transactions)enter(49.82,()=>{
      check(711,858,20,green,6);label('Every bit matched',756,874,51,green,560);
    },.38,12);
  }else if(t<55.38){
    eyebrow('PROTEUS MEMORY',106,241);
    title('Change one bit',98,362,92);
    const [x,y]=project(),bad=t>=54.01;
    mono('Bank B   /   Row '+net.row,107,490,38,blue,'left',531,0);
    c.beginPath();c.moveTo(487,477);c.lineTo(731,477);c.lineTo(x-53,y);c.lineTo(x,y);c.strokeStyle=blue+'cb';c.lineWidth=2.6;c.stroke();
    circle(x,y,17+2*Math.sin(t*8),gold,3);dot(x,y,7,gold,20);
    const bits=(bad?net.bad:net.raw).rx[1].toString(2).padStart(8,'0');
    for(let i=0;i<8;i++){
      const a=105+76*i,hot=i===7;
      rect(a,567,66,86,hot?(bad?red:gold):'#172534',9);
      mono(bits[i],a+33,630,51,hot?ink:white,'center',650,0);
    }
    name((bad?net.other:net.answer)[0],148,788,bad?red:gold,91);
  }else if(t<58.9){
    name('Original',498,144,gold);name('Proteus',1418,144,blue);
    readout(net.answer,499,756,gold,true);
    readout(net.other,1419,756,red,true);
    enter(57.12,()=>name('Caught on transaction 5',960,862,red,48),.31,11);
  }
}
function captions(){
  const cue=assets.cues.find(([a,b])=>t>=a&&t<b);
  if(!cue)return;
  const lines=cue[2].split('\n');
  for(const [i,str] of lines.entries()){
    c.save();c.shadowColor='#000f';c.shadowBlur=9;c.shadowOffsetY=3;
    label(str,960,lines.length===2?948+60*i:991,50,white,494,'center',false,-.95);
    c.restore();
  }
}
function overlay(view,cc){
  if(t<0){
    glow(1220,180,863,'#a16a2e',.10);
    glow(1527,775,772,'#048daf',.11);
    dark();
    brand(93,80,1.14);
    eyebrow('A BLIND CHIP SWAP',104,415,blue);
    title('The Stand-In',91,587,144);
    label('Can the machine tell?',102,702,61,muted,461);
    return;
  }
  if(t>=58.9){
    rect(0,0,W,H,ink);glow(910,550,750,'#14495e',.23);
    enter(58.9,()=>brand(678,474,2.52),.31,14);
    return;
  }
  if(view.cam){
    gradient(0,0,0,H,[[0,'#020711ed'],[.19,'#04081016'],[.61,'#04081002'],[.8,'#040910c8'],[.925,'#030710fa'],[1,'#03070eff']]);
    if(view.solo)dark();
    if(view.shade)layer(view.shade,dark);
  }
  if(t<21.89)firstAct();
  else if(t<37.94)learning();
  else if(t<43.24)clock();
  else finish();
  if(t<9.5||t>=13.29)brand(74,52,.92);
  else mono('PROTOCOL EMULATION',80,84,24,muted,'left',500,1.5);
  mono('DIGITAL SIMULATION   /   SPI',1840,84,24,'#c0d0df','right',500,1.55);
  if(cc)captions();
}
export function createFilm(canvas,data){
  c=canvas.getContext('2d',{alpha:false});assets=data;net=data.shots;
  const renderer=new T.WebGLRenderer({antialias:true,powerPreference:'high-performance',preserveDrawingBuffer:true});
  renderer.setSize(W,H,false);
  const world=new T.Scene(),eye=new T.PerspectiveCamera(27,16/9,.1,240);
  const lab=bench(world,data);
  project=()=>lab.location(eye);
  function draw(time,cc=true){
    t=time;
    const view=setup();
    if(view.cam){
      const [x,y,z,yaw,elev,size,dx,dy]=view.cam;
      const d=size/(2*Math.tan(eye.fov*Math.PI/360));
      eye.position.set(x+d*Math.cos(elev)*Math.sin(yaw),y+d*Math.sin(elev),z+d*Math.cos(elev)*Math.cos(yaw));
      eye.lookAt(x,y,z);
      eye.setViewOffset(W,H,-dx,-dy,W,H);
      eye.updateProjectionMatrix();eye.updateMatrixWorld();
      lab.frame(t,view);renderer.render(world,eye);
      c.drawImage(renderer.domElement,0,0,W,H);
    }
    overlay(view,cc);
  }
  return {draw};
}
