// SPDX-License-Identifier: Apache-2.0
// Physical geometry is illustrative. Gate levels and SRAM are sampled.
import * as T from '../../trading-floor/dist/lib/three.module.min.js';
import {Boxes,chip,packageBase,glowMap,addGlow,texture,plane,rng} from '../../starbattle/film/packages.mjs';

const cyan='#55e8f6',amber='#ffb357',mint='#8be7c1';
const clamp=x=>Math.max(0,Math.min(1,x));
const smooth=(v,a,b)=>{const x=clamp((v-a)/(b-a));return x*x*(3-2*x);};
const X=11.25;
function boardTexture(){
  return texture(4096,3072,(c,w,h)=>{
    const r=rng(917),scale=w/96;
    c.fillStyle='#080e19';c.fillRect(0,0,w,h);
    c.translate(w/2,h/2);
    for(let i=-100;i<=100;i++)for(let j=-70;j<=70;j++){
      c.fillStyle=r()<.12?'#263446':'#141e2a';
      c.fillRect(i*22,j*22,2,2);
    }
    function via(x,y){
      c.fillStyle='#425266';c.beginPath();c.arc(x,y,4,0,2*Math.PI);c.fill();
      c.fillStyle='#080d14';c.beginPath();c.arc(x,y,2.2,0,2*Math.PI);c.fill();
    }
    for(const s of [-1,1]){
      c.save();c.translate(scale*s*X,0);
      for(let k=0;k<4;k++){
        if(!(s===1&&k===1||s===-1&&k===3))for(let j=-24;j<=24;j++){
          const x=j*.288*scale,y=scale*(7.9+r()*1.9),dx=Math.sign(x)*(54+r()*104),length=75+520*r();
          c.strokeStyle=j%8===0?(s>0?'#75583c':'#315568'):r()<.27?'#2a3f52':'#1b2a39';
          c.lineWidth=2.5;
          c.beginPath();c.moveTo(x,scale*7.45);c.lineTo(x,y);c.lineTo(x+dx,y+Math.abs(dx));c.lineTo(x+dx,y+Math.abs(dx)+length);c.stroke();
          via(x+dx,y+Math.abs(dx)+length);
        }
        c.rotate(Math.PI/2);
      }
      c.lineWidth=2;c.strokeStyle='#475467';c.strokeRect(-373,-373,746,746);
      c.restore();
    }
    for(let i=-19;i<=19;i++){
      const z=i*.288*scale;
      c.fillStyle=i%4?'#192532':'#313e50';c.fillRect(-152,z,304,2);
    }
  });
}
function pcb(scene,glow){
  const board=new T.Group(),boxes=new Boxes(),r=rng(1380);scene.add(board);
  const base=plane(96,72,boardTexture());base.position.y=-.36;board.add(base);
  for(let i=0;i<1590;i++){
    const x=(r()-.5)*71,z=(r()-.5)*51;
    if(Math.abs(x)<21.4&&Math.abs(z)<10.3)continue;
    const w=.13+r()*.22,d=.17+r()*.33,h=.07+r()*.19;
    boxes.add(x,-.35+h/2,z,w,h,d,r()>.95?'#ab7d43':'#2a3542');
    for(const f of [-1,1])boxes.add(x,-.33+h/2,z+f*d*.45,w,h,d*.18,'#485461');
  }
  for(const s of [-1,1]){
    for(const z of [-10.12,10.12])for(let j=-12;j<13;j++){
      const x=X*s+j*.59;
      if(j%8===0)continue;
      boxes.add(x,-.17,z,.39,.38,.87,'#293646');
      boxes.add(x,.03,z,.36,.05,.21,'#49515c');
    }
    for(const [w,y,h,color] of [[17.65,-.24,.29,'#17202c'],[17.44,-.063,.115,'#38404c'],[17.24,.004,.08,'#0b1521']]){
      boxes.add(X*s,y,0,w,h,w,color);
    }
    for(let i=-13;i<=13;i++)for(let j=-13;j<=13;j++){
      const a=Math.max(Math.abs(i),Math.abs(j));if(a<8)continue;
      const x=X*s+i*.55,z=j*.55;
      boxes.add(x,.062,z,.34,.099,.34,'#765237');
      boxes.add(x,.124,z,.17,.05,.17,'#d3b979',1);
    }
    for(let n=-23;n<=23;n++)for(const edge of [-1,1]){
      for(const swap of [false,true]){
        const x=swap?n*.288:edge*8.14,z=swap?edge*8.14:n*.288;
        boxes.add(X*s+x,.066,z,swap?.161:.642,.085,swap?.642:.161,'#ab814e',1);
      }
    }
    for(const dx of [-1,1])for(const dz of [-1,1]){
      boxes.add(X*s+dx*8.17,.1,dz*8.33,.56,.06,.065,'#d4c8b6',1);
      boxes.add(X*s+dx*8.43,.1,dz*8.09,.065,.06,.51,'#d4c8b6',1);
    }
  }
  const trails=[];
  for(let i=-2;i<=2;i++){
    const z=i*.9,col=i===0?cyan:i===-1?amber:'#536883';
    boxes.add(0,.03,z,6.11,.17,.43,'#101923');
    boxes.add(0,.128,z,6.25,.025,.085,col,1);
    for(const side of [-1,1])boxes.add(2.85*side,.155,z,.24,.1,.25,'#f1d396',1);
    const tip=addGlow(board,glow,0,.25,z,1.94,1.04,col,.72);
    const bar=new T.Mesh(new T.BoxGeometry(.71,.08,.11),new T.MeshBasicMaterial({color:col}));
    board.add(bar);
    trails.push({tip,bar,i,z});
  }
  boxes.mesh(board);
  return {board,trails};
}
function face(color,original,unlocked){
  return texture(1240,1240,c=>{
    const r=rng(306),g=c.createLinearGradient(0,0,1200,1240);
    [original?'#5c4536':'#344e55','#222b36','#111923',original?'#4f413c':'#2b3a49'].forEach((v,i)=>g.addColorStop(i/3,v));
    c.fillStyle=g;c.fillRect(0,0,1240,1240);
    for(let i=0;i<105000;i++){
      c.fillStyle=r()>.51?'#ffffff11':'#0205102a';c.fillRect(r()*1240,r()*1240,r()*3,r()*3);
    }
    c.translate(620,620);
    for(let k=0;k<4;k++){
      for(let i=-16;i<=16;i++){
        const x=i*33,y=-556+52*r(),x1=x*.87,end=-452+14*r();
        c.strokeStyle=color+(i%5?'7f':'d7');c.lineWidth=i%5?2:4;
        c.beginPath();c.moveTo(x,-620);c.lineTo(x,y);
        c.lineTo(x1,y+Math.abs(x-x1));c.lineTo(x1,end);c.stroke();
        c.fillStyle=color;c.beginPath();c.arc(x1,end,i%3?3.3:5.2,0,2*Math.PI);c.fill();
      }
      c.fillStyle=color;c.fillRect(-587,-589,75,6);c.fillRect(-587,-589,6,75);
      c.rotate(Math.PI/2);
    }
    c.lineWidth=3;c.strokeStyle=color;c.fillStyle='#101722';
    c.beginPath();c.roundRect(-420,-420,840,840,52);c.fill();c.stroke();
    c.beginPath();c.roundRect(-398,-398,796,796,32);c.lineWidth=1;c.strokeStyle=color+'69';c.stroke();
    c.fillStyle=color;c.textAlign='center';c.letterSpacing='8px';c.font='520 39px geist-mono';
    c.fillText(original?'SPI   /   01':'6   MHz',0,-296);c.letterSpacing='0px';
    c.lineCap='round';c.lineJoin='round';c.shadowBlur=24;c.shadowColor=color+'66';c.strokeStyle=color;c.lineWidth=23;
    if(original){
      const offset=unlocked?-45:0;
      c.beginPath();c.moveTo(-91,0);c.lineTo(-91,-80+offset);c.arc(0,-80+offset,91,Math.PI,2*Math.PI);c.lineTo(91,unlocked?-103:0);c.stroke();
      c.beginPath();c.roundRect(-156,-44,312,201,22);c.fill();
      c.fillStyle='#171d25';c.beginPath();c.arc(0,40,31,0,Math.PI*2);c.fill();c.fillRect(-14,40,28,65);
    }else{
      c.beginPath();c.moveTo(-239,72);c.lineTo(-183,72);
      for(const x of [-183,4]){c.lineTo(x,-77);c.lineTo(x+92,-77);c.lineTo(x+92,72);c.lineTo(x+187,72);}
      c.lineTo(237,72);c.stroke();
    }
    c.shadowBlur=0;c.fillStyle='#f1f6fc';c.font='600 108px geist';c.letterSpacing='-4px';
    c.fillText(original?'Original':'Controller',0,304);
  });
}
function ceramic(group,boxes,isPart,glow){
  const color=isPart?amber:mint;
  for(const [y,w,h,c] of [[1.55,13.59,.2,'#ac7738'],[1.93,13.45,.55,'#313a48'],[2.24,13.41,.08,color],
                     [2.56,13.26,.56,'#141d28'],[2.88,12.9,.075,'#586576'],[2.95,12.75,.09,'#171b24']])
    boxes.add(0,y,0,w,h,w,c);
  for(const edge of [-1,1])for(let i=-20;i<=20;i++){
    const hot=i%6?0:1;
    boxes.add(i*.31,1.9,edge*6.81,.17,.32,.38,hot?color:'#896b44',hot);
    boxes.add(edge*6.81,1.9,i*.31,.38,.32,.17,hot?color:'#896b44',hot);
  }
  const closed=face(color,isPart,false),open=isPart?face(mint,true,true):closed;
  const lid=plane(12.76,12.76,closed);lid.position.y=3.006;group.add(lid);
  addGlow(group,glow,0,3.5,0,12,12,color,.081);
  return unlocked=>{lid.material.map=unlocked?open:closed;};
}

export function bench(scene,data){
  const net=data.shots,glow=glowMap(),pad=pcb(scene,glow);
  const units={};
  scene.background=new T.Color('#040810');
  for(const name of ['controller','original','proteus']){
    const g=new T.Group(),boxes=new Boxes(),blue=name==='proteus',color=blue?cyan:name==='controller'?mint:amber;
    packageBase(g,boxes,Number(blue),glow);
    boxes.add(0,.015,0,14.68,.21,14.68,'#171c26');
    const surface=blue?chip(g,boxes,{...net,slots:[net.row]},1,glow):ceramic(g,boxes,name==='original',glow);
    boxes.mesh(g);
    for(const s of [-1,1]){
      addGlow(g,glow,s*7.55,1.4,0,1.5,9,color,.16);
      addGlow(g,glow,0,.7,s*7.65,13,1.7,color,.21);
    }
    const shade=plane(29,29,glow,true);
    shade.position.y=.09;shade.material.color.set(color);shade.material.opacity=.32;g.add(shade);
    scene.add(g);units[name]={g,surface};
  }
  const memory=new Uint32Array(1024),buf=new Uint8Array(memory.buffer);
  const stride=net.count+4096;
  function frame(t,v){
    const {board,trails}=pad;
    board.visible=v.board!==false;
    for(const [name,{g,surface}] of Object.entries(units)){
      const unit=v[name];
      g.visible=!!unit;
      if(!unit)continue;
      const {x=0,y=0,z=0,rot=0,tilt=0}=unit;
      g.position.set(x,y+.154,z);g.rotation.set(tilt,rot,0,'YXZ');
      if(name!=='proteus'){surface(!!unit.unlocked);continue;}
      const {mode='read',progress=0,power=1,scan=-90,highlight=false}=unit;
      const [start,len]=net.activity[mode];
      const i=(start+Math.round(clamp(progress)*(len-1)))*stride;
      buf.set(data.frames.subarray(i+net.count,i+stride));
      surface.update(data.frames.subarray(i,i+net.count),memory,power,scan,highlight?net.row:null);
      surface.lamp.material.opacity=.1+.04*Math.sin(t*2.9);
    }
    for(const {tip,bar,i,z} of trails){
      const u=(t*(i===0?1.7:1.18)+i*.12+32)%1;
      tip.visible=bar.visible=!!v.active;
      const x=(i===0?-1:1)*(u-.5)*5.6;
      tip.material.opacity=(i===0?.79:.46)*Math.sin(Math.PI*u);
      tip.position.x=x;bar.position.set(x,.22,z);
    }
  }
  function location(camera){
    const {surface}=units.proteus;
    const a=surface.mem.localToWorld(surface.rowPoint.clone()).project(camera);
    return [(a.x+1)*960,(1-a.y)*540];
  }
  return {frame,location};
}
