// SPDX-License-Identifier: Apache-2.0
// The two dies, memories, package pins, light guides and PCB are drawn procedurally.
import * as T from './lib/three.module.min.js';

export const accents = ['#ff852d', '#24dce9'];
const bright = ['#ffbb69','#83faff'];
export const centers = [-10,10];
const plane = (width, depth, map, additive=false) => {
  const mat = new T.MeshBasicMaterial({map, transparent:additive, depthWrite:!additive,
    blending:additive ? T.AdditiveBlending : T.NormalBlending});
  const mesh = new T.Mesh(new T.PlaneGeometry(width,depth), mat);
  mesh.rotation.x = -Math.PI/2;
  return mesh;
};
function texture(width,height,draw) {
  const canvas = document.createElement('canvas');
  canvas.width = width; canvas.height = height;
  draw(canvas.getContext('2d'),width,height);
  const tex = new T.CanvasTexture(canvas);
  tex.colorSpace = T.SRGBColorSpace; tex.anisotropy = 4;
  return tex;
}
function rng(seed) {
  return () => ((seed=(Math.imul(seed,1664525)+1013904223)>>>0) / 4294967296);
}
function pcb() {
  return texture(3072,3072,(ctx,w,h) => {
    const random = rng(93176);
    ctx.fillStyle='#090e16'; ctx.fillRect(0,0,w,h);
    ctx.translate(w/2,h/2);
    // Fine pitch alignment marks, vias and dogleg traces on the solder mask.
    for (let x=-1536;x<1536;x+=24) for (let y=-1536;y<1536;y+=24) {
      ctx.fillStyle = (x%96===0 && y%96===0) ? '#303e4e' : '#19222d';
      ctx.fillRect(x,y,2,2);
    }
    ctx.lineWidth = 1.8;
    for (let k = 0; k < 235; k++) {
      ctx.save();
      ctx.rotate(Math.floor(random()*4)*Math.PI/2);
      const x=(random()-.53)*2550, z=(random()-.5)*2220, len=80+random()*420;
      const width=2+Math.floor(random()*8), diag=(random()<.5?-1:1)*(30+random()*88);
      for (let j=0;j<width;j++) {
        const a=x+j*7, b=z+j*2;
        ctx.strokeStyle=random()<.15?'#1b2734':random()<.45?'#141f2b':'#111923';
        ctx.beginPath();ctx.moveTo(a,b);ctx.lineTo(a,b+.65*len);ctx.lineTo(a+diag,b+.65*len+Math.abs(diag));ctx.lineTo(a+diag,b+len+Math.abs(diag));ctx.stroke();
        ctx.fillStyle='#253242';ctx.beginPath();ctx.arc(a,b,3,0,Math.PI*2);ctx.fill();
        ctx.fillStyle='#070c11';ctx.fillRect(a-1,b-1,2,2);
      }
      ctx.restore();
    }
    for (const side of [0,1]) {
      const center = centers[side]*32;
      ctx.save();ctx.translate(center,0);
      const aura = ctx.createRadialGradient(0,0,155,0,0,525);
      aura.addColorStop(0,accents[side]+'39'); aura.addColorStop(1,accents[side]+'00');
      ctx.fillStyle=aura; ctx.fillRect(-600,-600,1200,1200);
      for (let n=0;n<4;n++) {
        if (n!== (side?1:3)) for (let j=0;j<53;j++) {
          const x=(j-26)*8, a=232+random()*82, dir=Math.sign(x), b=20+random()*78;
          const hot=j%11===0 || random()<.13;
          ctx.strokeStyle=accents[side]+(hot?'b5':'38');
          ctx.lineWidth = hot?2.5:1.5;
          ctx.beginPath();ctx.moveTo(x,-202);ctx.lineTo(x,-a);
          ctx.lineTo(x+dir*b,-a-b);ctx.lineTo(x+dir*b,-a-b-45-random()*190);ctx.stroke();
          if(hot){ctx.fillStyle=bright[side];ctx.fillRect(x+dir*b-2,-a-b-47,4,4);}
        }
        ctx.rotate(-Math.PI/2);
      }
      ctx.restore();
    }
    const shade=ctx.createRadialGradient(0,15,370,0,15,1370);
    shade.addColorStop(0,'#05090f00'); shade.addColorStop(1,'#05090f');
    ctx.fillStyle=shade;ctx.fillRect(-1536,-1536,3072,3072);
  });
}

// A small instanced material. Actual sampled logic levels feed a separate attribute.
const vert = `
  attribute float signalValue;
  varying vec3 colorRGB;
  varying vec3 face;
  varying vec2 coord;
  varying float bit;
  varying float height;
  varying float radius;
  void main() {
    vec4 pos = instanceMatrix * vec4(position,1.);
    face=normal; coord=uv;
    height=position.y+.5;
    colorRGB=instanceColor;
    bit=signalValue; radius=length(pos.xz);
    gl_Position=projectionMatrix*modelViewMatrix*pos;
  }
`;
const frag = `
  uniform bool cells;
  uniform vec3 accent;
  varying vec3 colorRGB;
  varying vec3 face;
  varying vec2 coord;
  varying float bit;
  varying float height;
  varying float radius;
  void main() {
    float top = max(0.,face.y);
    vec2 d = min(coord,1.-coord);
    float shade = top>.5 ? 1. : (.23 + .12*face.z - .08*face.x) * (.38 + .62*height);
    float edge = 1.0-smoothstep(.0,.023,min(d.x,d.y));
    vec3 v = colorRGB * shade;
    if (cells) {
      v += accent*(.04 + bit*.78) * (top + .17*height);
      v += (vec3(.064) + accent*.18)*top*edge;
      v += accent*bit*.34*step(.88,height);
      v += bit * vec3(.16,.13,.096)*top;
    } else {
      v += vec3(.028,.037,.05)*edge*top;
      if (bit>.5) v=colorRGB*(.92+.08*height);
    }
    gl_FragColor=vec4(mix(v,vec3(.0016,.0027,.005),smoothstep(16.7,31.,radius)),1.);
    #include <colorspace_fragment>
  }
`;

class Boxes {
  constructor() {this.items=[];}
  add(x,y,z,w,h,d,color,on=0) {this.items.push([x,y,z,w,h,d,color,on]);}
  mesh(scene,side) {
    const cells = side!==undefined;
    const geometry = new T.BoxGeometry();
    const signalValue=new T.InstancedBufferAttribute(new Float32Array(this.items.length),1);
    geometry.setAttribute('signalValue',signalValue);
    const mat=new T.ShaderMaterial({vertexShader:vert,fragmentShader:frag,
      uniforms:{cells:{value:cells},accent:{value:new T.Color(accents[side||0])}}});
    const mesh=new T.InstancedMesh(geometry,mat,this.items.length);
    const matrix=new T.Matrix4(), col=new T.Color();
    this.items.forEach(([x,y,z,w,h,d,c,on],i)=>{
      mesh.setMatrixAt(i,matrix.makeScale(w,h,d).setPosition(x,y,z));
      mesh.setColorAt(i,typeof c==='string'?col.set(c):c);
      signalValue.setX(i,on);
    });
    scene.add(mesh);
    return mesh;
  }
}

function glowMap(){
  return texture(128,128,(c,w)=>{
    const grad=c.createRadialGradient(64,64,0,64,64,64);
    for (const [pos,alpha] of [[0,1],[.08,.76],[.25,.34],[.55,.09],[1,0]])
      grad.addColorStop(pos,'rgba(255,255,255,'+alpha+')');
    c.fillStyle=grad; c.fillRect(0,0,w,w);
  });
}
function addGlow(group,map,x,y,z,w,h,color,opacity) {
  const g=new T.Sprite(new T.SpriteMaterial({map,color,opacity,transparent:true,depthWrite:false,
    blending:T.AdditiveBlending}));
  g.position.set(x,y,z);g.scale.set(w,h,1);group.add(g);
  return g;
}

function packageBase(group,boxes,side,glow) {
  const x=centers[side], color=accents[side], light=bright[side];
  const tint = side ? '#18434e':'#613414', rubber='#101721', steel='#344556';
  const slab=(y,w,h,d,c,lit=0)=>boxes.add(x,y,0,w,h,d,c,lit);
  slab(.17,15.2,.28,15.2,rubber);
  slab(.36,15.3,.12,15.3,tint);
  slab(.48,15.0,.13,15.0,color,1);
  slab(.71,15.12,.38,15.12,'#36424c');
  slab(.96,14.86,.15,14.86,rubber);
  slab(1.06,14.76,.08,14.76,light,1);
  slab(1.19,14.88,.22,14.88,steel);
  slab(1.34,14.45,.1,14.45,'#0b1018');
  for (const edge of [-1,1]) {
    for (const swap of [false,true]) {
      const part=(a,y,b,w,h,d,c,lit=0)=>boxes.add(x+(swap?b:a),y,swap?a:b,swap?d:w,h,swap?w:d,c,lit);
      for(let i=-23;i<=23;i++) {
        const a=i*.288;
        part(a,.155,edge*7.91,.158,.18,.94,'#665034');
        part(a,.23,edge*8.25,.154,.074,.22,'#c4945a');
        part(a,.318,edge*7.62,.163,.27,.38,'#8c6536');
        part(a,.466,edge*7.54,.15,.034,.24,light,1);
        if(i%3!==0)part(a,1.4,edge*7.065,.154,.034,.245, i%4===1 ? light : '#9c7a51', i%4===1?1:0);
      }
      for(let i=-3;i<=3;i++) {
        part(i*1.9,1.441,edge*6.84,1.74,.072,.05,color,1);
        part(i*1.9,.714,edge*7.58,1.28,.055,.03,tint,1);
      }
      for (const corner of [-1,1]) {
        part(corner*6.96,1.48,edge*7.03,.77,.17,.46,steel);
        part(corner*6.96,1.58,edge*7.03,.53,.04,.15,light,1);
      }
    }
    addGlow(group,glow,x+edge*6.9,1.6,7.05,2.6,1.8,color,.57);
    addGlow(group,glow,x+edge*6.9,1.6,-7.05,2.6,1.8,color,.57);
  }
  // Sidewall heat spill below the top plane, drawn in world space.
  for (const edge of [-1,1]) {
    const p=plane(25,7,glow,true);
    p.material.opacity=.37;p.material.color.set(color);
    p.position.set(x,.035,edge*7.64);group.add(p);
    const q=plane(7,25,glow,true);q.material.opacity=.34;q.material.color.set(color);
    q.position.set(x+edge*7.64,.036,0);group.add(q);
  }
}

// Twelve-by-twelve banks of cells, with two memory banks along the outside edge.
// Each visible miniature column has a stable index into the actual circuit.
function chip(group,boxes,net,side,glow,lab) {
  const x=centers[side], hot=accents[side], light=bright[side], random=rng(159+side);
  const cells=new Boxes(), banks=new Boxes();
  const heights=[], colors=[];
  for (let r=0;r<12;r++) for(let c=0;c<12;c++){
    const core=r>=3&&r<=8&&c>=3&&c<=8;
    const tower=(r===4||r===7)&&(c===4||c===7);
    const level=tower?2.14:(core?1.02:.06)+(.3+random()*.85);
    heights.push(level);
    const color=new T.Color(side?'#20425a':'#573728').lerp(new T.Color('#101929'),random()*.93);
    if (r===1||r===10||c===0||c===11) color.lerp(new T.Color(hot),.12);
    colors.push(color);
    const cx=x+(c-5.5)*.99,cz=(r-5.5)*1.065;
    boxes.add(cx,1.375+level*.48,cz,.93,level*.96,1.01,'#192331');
    if (r%3===2)boxes.add(cx,1.46,cz+.53,.85,.018,.029,hot,1);
    if (c%3===2)boxes.add(cx+.496,1.46,cz,.026,.02,1.0,hot,1);
  }
  // Pad each bank to 8x8, then leave a service channel every third bank.
  for(let i=0;i<net.count;i++) {
    const block = i%144, c=block%12,r=Math.floor(block/12);
    const local=Math.floor(i/144), u=local%8,v=Math.floor(local/8);
    const cx = x+(c-5.5)*.99 + (u-3.5)*.114;
    const cz = (r-5.5)*1.065 + (v-3.5)*.124;
    const h=heights[block]+.035+((u>>1)+(v>>1)*3+block)%3*.042+(i>=net.gateCount?.09:.0);
    cells.add(cx,1.385+h/2,cz,.108,h,.118,colors[block]);
  }
  for(let k=0;k<2;k++){
    const mx=x+(k?1:-1)*6.335;
    boxes.add(mx,1.78,0,.82,.75,12.53,'#1b2838');
    for(let row=0;row<512;row++) {
      const height=(!lab&&row===15&&side===1&&k===0)?1.2:.28+(Math.floor(row/64)%2)*.16;
      banks.add(mx+(row%4-1.5)*.19,2.16+height/2,(Math.floor(row/4)-63.5)*.097,
        .169,height,.089,!lab&&row===15&&side===1&&k===0?'#ffcb35':(side?'#0e596d':'#803f1c'));
    }
  }
  const die=cells.mesh(group,side), mem=banks.mesh(group,side);
  die.userData={type:'cell',side};mem.userData={type:'ram',side};
  const signalValue=die.geometry.getAttribute('signalValue'), data=mem.geometry.getAttribute('signalValue');
  const lamp=addGlow(group,glow,x,3.5,0,15,10,hot,.22);
  for (let j=0;j<12;j++) {
    const a=j*Math.PI/6;
    addGlow(group,glow,x+Math.cos(a)*5,2.55,Math.sin(a)*5,3.8,2.7,hot,.25);
  }
  const point=banks.items[15];
  const rowPoint=new T.Vector3(point[0],point[1]+point[4]/2,point[2]);
  return {die,mem,lamp,rowPoint,update(frame,ram){
    signalValue.array.set(frame);signalValue.needsUpdate=true;
    for(let i=0;i<ram.length;i++) data.array[i]=ram[i]===0?.0:.65;
    if(side===1&&!lab)data.array[15]=1;
    data.needsUpdate=true;
  }};
}

function periphery(boxes,group,glow) {
  const random=rng(672);
  for(let i=0;i<1250;i++) {
    const x=(random()-.5)*68,z=(random()-.5)*49;
    if (Math.abs(x)<19.5 && Math.abs(z)<9.9)continue;
    const w=.12+random()*.28,d=.18+random()*.55,h=.08+random()*.23;
    const bright=random()<.065;
    boxes.add(x,h/2,z,w,h,d,bright?(x<0?'#a46138':'#287c8b'):'#192331',bright?1:0);
    if (bright && random()<.25) addGlow(group,glow,x,h,z,1.3,.8,accents[+(x>0)],.45);
  }
  for(let i=0;i<72;i++){
    const x=(random()-.5)*63,z=(random()-.5)*44;
    if(Math.abs(x)<20 && Math.abs(z)<11)continue;
    const w=1+random()*2,h=.4+random()*.9;
    for (let j=0;j<9;j++) boxes.add(x+w*j/10,h/2,z,w/13,h,1.95,'#1b2835');
    boxes.add(x+w*.4,.05,z,w*1.1,.12,2.12,'#3f4c5c');
  }
}

// A separate, opaque package represents the original exchange. Its hidden
// internal layout is never drawn as a Proteus die or made selectable.
function exchangeCap(scene,glow) {
  const cap=new T.Group();
  const shell=new Boxes(), x=centers[0];
  for(const [y,w,h,c,on] of [
    [1.79,13.63,.72,'#202536',0],[2.18,13.5,.09,'#e39142',1],
    [2.5,13.38,.56,'#2e323b',0],[2.81,13.22,.1,'#aa6b36',0],
    [2.95,13,.2,'#303337',0],[3.07,12.75,.06,'#171a1e',0]
  ]) shell.add(x,y,0,w,h,w,c,on);
  for(const edge of [-1,1]){
    for(let i=-20;i<=20;i++){
      const shade=i%5?'#ac6f36':'#ffc373';
      shell.add(x+i*.302,1.74,edge*6.84,.13,.16,.28,shade,1);
      shell.add(x+edge*6.84,1.74,i*.302,.28,.16,.13,shade,1);
    }
  }
  shell.mesh(cap);
  const face=texture(1024,1024,(ctx,w,h)=>{
    const g=ctx.createLinearGradient(0,0,w,h);
    g.addColorStop(0,'#3a3837');g.addColorStop(.5,'#17191f');g.addColorStop(1,'#27272a');
    ctx.fillStyle=g;ctx.fillRect(0,0,w,h);
    const rng1=rng(113);
    for(let i=0;i<37000;i++){
      ctx.fillStyle=rng1()<.5?'#ffffff0c':'#00000024';ctx.fillRect(rng1()*w,rng1()*h,2,2);
    }
    ctx.save();ctx.translate(512,512);
    for(let i=0;i<4;i++){
      ctx.rotate(Math.PI/2);
      for(let j=-10;j<=10;j++){
        const a=j*43,b=94+Math.abs(j)*16+rng1()*83;
        ctx.strokeStyle=j%3?'#795336':'#e8984b';ctx.lineWidth=j%3?2:4;
        ctx.beginPath();ctx.moveTo(a,-493);ctx.lineTo(a,-493+b*.44);
        ctx.lineTo(a*.77,-493+b*.44+Math.abs(a)*.23);ctx.lineTo(a*.77,-326+Math.abs(j)*8);
        ctx.stroke();
        ctx.fillStyle=ctx.strokeStyle;ctx.beginPath();ctx.arc(a*.77,-326+Math.abs(j)*8,6,0,Math.PI*2);ctx.fill();
      }
      ctx.fillStyle='#ffb76a';ctx.fillRect(-495,-495,100,9);ctx.fillRect(-495,-495,9,100);
    }
    ctx.fillStyle='#151619';ctx.beginPath();ctx.arc(0,0,301,0,Math.PI*2);ctx.fill();
    ctx.strokeStyle='#a26332';ctx.lineWidth=4;ctx.stroke();
    ctx.strokeStyle='#ffad58';ctx.setLineDash([5,15]);ctx.beginPath();ctx.arc(0,0,272,0,Math.PI*2);ctx.stroke();
    ctx.font='bold 420px monospace';ctx.textAlign='center';ctx.fillStyle='#ffc687';ctx.shadowColor='#ff801b';ctx.shadowBlur=34;
    ctx.fillText('?',0,150);ctx.restore();
  });
  const top=plane(12.72,12.72,face);
  top.position.set(x,3.11,0);cap.add(top);
  addGlow(cap,glow,x,3.25,0,10,10,'#ff792a',.19);
  scene.add(cap);
  return cap;
}


export function buildBoard(scene,net,lab=false) {
  const b=new Boxes(), glow=glowMap();
  scene.background=new T.Color('#05090f');
  const board=plane(96,96,pcb()); scene.add(board);
  periphery(b,scene,glow);
  const cap=lab?exchangeCap(scene,glow):null;
  const sender=lab?new T.Group():null;
  if(sender){scene.add(sender);sender.visible=false;}
  const chips = centers.map((x,s)=>{
    packageBase(scene,b,s,glow);
    if(sender && !s){
      const bulk=new Boxes();
      const model=chip(sender,bulk,net,s,glow,lab);
      bulk.mesh(sender);
      return model;
    }
    return chip(scene,b,net,s,glow,lab);
  });
  const pulses=[];
  for (let i=0;i<8;i++) {
    const z=(i-3.5)*.705, side=i<2?0:1;
    b.add(0,.31,z,4.94,.39,.51,'#2c3743');
    b.add(0,.57,z,4.88,.22,.364,'#1b2735');
    b.add(0,.696,z,4.9,.016,.086,side?'#21738b':'#954d21',1);
    for(const x of [-2.14,2.14]) b.add(x,.59,z,.28,.77,.37,'#717985');
    const pulse=addGlow(scene,glow,0,.83,z,2.04,1.05,accents[side],.77);
    const core=new T.Mesh(new T.BoxGeometry(.56,.042,.086),new T.MeshBasicMaterial({color:bright[side]}));
    core.position.set(0,.742,z);scene.add(core);
    pulses.push({pulse,core,side});
  }
  b.mesh(scene);
  return {chips,pulses,cap,sender};
}
