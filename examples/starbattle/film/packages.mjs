// SPDX-License-Identifier: Apache-2.0
// Package and sampled die geometry adapted from the Proteus trading film.
import * as T from '../../trading-floor/dist/lib/three.module.min.js';

// Shared package, gate array and materials for the SPI replacement film.
export {Boxes,chip,packageBase,glowMap,addGlow,texture,plane,rng};

export const accents = ['#ff9b34','#1bd3f6'];
const bright = ['#ffc375','#94fbff'];
export const centers = [0,0];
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
// A small instanced material. Actual sampled logic levels feed a separate attribute.
const vert = `
  attribute float signalValue;
  varying vec3 colorRGB;
  varying vec3 face;
  varying vec2 coord;
  varying float bit;
  varying float height;
  varying float radius;
  varying float along;
  void main() {
    vec4 pos = instanceMatrix * vec4(position,1.);
    face=normal; coord=uv;
    height=position.y+.5;
    colorRGB=instanceColor;
    bit=signalValue; radius=length(pos.xz); along=pos.x+pos.z*.52;
    gl_Position=projectionMatrix*modelViewMatrix*pos;
  }
`;
const frag = `
  uniform bool cells;
  uniform float power;
  uniform float scan;
  varying float along;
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
      v += accent*(.018 + bit*.65) * (top + .17*height);
      v += (vec3(.064) + accent*.18)*top*edge;
      v += accent*bit*.34*step(.88,height);
      v += bit * vec3(.22,.2,.16)*top;
      v += accent * (1.-smoothstep(.01,.49,abs(scan-along))) * .58;
      if(bit>1.35) v=vec3(1.,.63,.16)*(.6+top*.5);
      v = v*(.085+power*.915);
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
      uniforms:{power:{value:1},scan:{value:-100},cells:{value:cells},accent:{value:new T.Color(accents[side||0])}}});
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
  const tint = side?'#124252':'#613414', rubber='#101721', steel='#344556';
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
function chip(group,boxes,net,side,glow) {
  const x=centers[side], hot=accents[side], light=bright[side], random=rng(181);
  const cells=new Boxes(), banks=new Boxes();
  const heights=[], colors=[];
  for (let r=0;r<12;r++) for(let c=0;c<12;c++){
    const core=r>=3&&r<=8&&c>=3&&c<=8;
    const tower=(r===4||r===7)&&(c===4||c===7);
    const level=tower?2.14:(core?1.02:.06)+(.3+random()*.85);
    heights.push(level);
    const color=new T.Color('#143751').lerp(new T.Color('#101929'),random()*.93);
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
      const height=.28+(Math.floor(row/64)%2)*.16;
      banks.add(mx+(row%4-1.5)*.19,2.16+height/2,(Math.floor(row/4)-63.5)*.097,
        .169,height,.089,('#0b465e'));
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
  const point=banks.items[net.slots[0]+512];
  const rowPoint=new T.Vector3(point[0],point[1]+point[4]/2,point[2]);
  return {die,mem,lamp,rowPoint,update(frame,ram,power=1,scan=-100,highlight=null){
    signalValue.array.set(frame);signalValue.needsUpdate=true;
    for(let i=0;i<ram.length;i++) data.array[i]=ram[i]===0?.0:.65;
    if(highlight!=null)data.array[highlight+512]=1.8;
    for(const obj of [die,mem]){
      obj.material.uniforms.power.value=power;
      obj.material.uniforms.scan.value=scan;
    }
    data.needsUpdate=true;
  }};
}


// The 11x11 grid is an explanatory model mounted on a ceramic lid. The
// scene can lift the two moving stars independently of the colored tiles.
function puzzle(group,hardware,net,glow) {
  for(const [h,w,d,col] of [[1.55,13.4,.25,'#a46833'],[1.88,13.4,.51,'#303442'],
      [2.2,13.3,.12,'#f39945'],[2.48,13.23,.51,'#10161f'],[2.78,13.02,.12,'#7a5c3b']])
    hardware.add(0,h,0,w,d,w,col);
  for(const e of [-1,1])for(let j=-20;j<=20;j++){
    const col=j%5===0?'#ffc178':'#94512e';
    hardware.add(j*.307,1.9,e*6.84,.165,.32,.36,col,1);
    hardware.add(e*6.84,1.9,j*.307,.36,.32,.165,col,1);
  }
  const lid=texture(1536,1536,(c,w,h)=>{
    const rand=rng(431), g=c.createLinearGradient(0,30,w,h);
    ['#5c432b','#28252a','#171c26','#413532'].forEach((color,i)=>g.addColorStop(i/3,color));
    c.fillStyle=g; c.fillRect(0,0,w,h);
    for(let i=0;i<70000;i++){
      c.fillStyle=rand()<.5?'#ffffff10':'#08091433';
      c.fillRect(rand()*w,rand()*h,rand()*3,rand()*3);
    }
    c.translate(768,768);
    for(let k=0;k<4;k++){
      c.rotate(Math.PI/2);
      for(let j=-19;j<=19;j++){
        const x=j*34,m=719+rand()*32;
        c.strokeStyle=j%4?'#b3804390':'#ffd9a0';
        c.lineWidth=j%4?2:4;
        c.beginPath();c.moveTo(x,768);c.lineTo(x,m);c.lineTo(x*.957,m-Math.abs(x*.043));
        c.lineTo(x*.957,659);c.stroke();
        c.fillStyle='#ffb95f';c.beginPath();c.arc(x,m,3.5,0,Math.PI*2);c.fill();
      }
      c.fillStyle='#ffad56'; c.fillRect(-740,-740,64,6); c.fillRect(-740,-740,6,64);
      c.strokeStyle='#ffbd79';c.lineWidth=3;c.strokeRect(-665,-665,1330,1330);
    }
    c.fillStyle='#05090f';c.fillRect(-657,-657,1314,1314);
  });
  const surface=plane(12.98,12.98,lid);
  surface.position.y=2.846; group.add(surface);
  const grid=new T.Group();
  grid.position.y=2.935; group.add(grid);
  const step=1.0;
  const xy=i=>[(i%11-5)*step,(Math.floor(i/11)-5)*step];
  // Beveled star tokens, with a separate dark side and luminous face.
  const outline=new T.Shape();
  for(let j=0;j<10;j++){
    const a=(5-j*2)*Math.PI/10, r=j%2?.195:.415;
    outline[j?'lineTo':'moveTo'](r*Math.cos(a),r*Math.sin(a));
  }
  outline.closePath();
  const geometry=new T.ExtrudeGeometry(outline,{depth:.105,bevelThickness:.043,bevelSize:.026,bevelSegments:2});
  geometry.rotateX(-Math.PI/2);
  const pos=geometry.getAttribute('position'), colors=[];
  for(let j=0;j<pos.count;j++){
    const k=pos.getY(j),u=pos.getZ(j);
    const col=new T.Color(k>.14?'#ffe290':k>.115?'#ffb530':k>.094?'#ff8c1a':'#b0520d');
    if(k>.14)col.lerp(new T.Color('#fffdeb'),Math.max(.02,.3-u));
    colors.push(col.r,col.g,col.b);
  }
  geometry.setAttribute('color',new T.Float32BufferAttribute(colors,3));
  const stars=new T.InstancedMesh(geometry,new T.MeshBasicMaterial({vertexColors:true}),121);
  const tiles=new T.InstancedMesh(new T.BoxGeometry(.963,.123,.963),new T.MeshBasicMaterial(),121);
  const dot=new T.InstancedMesh(new T.CylinderGeometry(.037,.037,.012,10),new T.MeshBasicMaterial({color:'#748395'}),121);
  for(const mesh of [stars,tiles,dot]) {mesh.frustumCulled=false;grid.add(mesh);}
  const stencil=new Boxes();
  const labels=net.regions;
  const matrix=new T.Matrix4();
  for(let i=0;i<121;i++){
    const [x,z]=xy(i);
    tiles.setMatrixAt(i,matrix.makeTranslation(x,0,z));
    dot.setMatrixAt(i,matrix.makeTranslation(x,.066,z));
    if (i%11 && labels[i]!==labels[i-1]) stencil.add(x-.5,.077,z,.045,.026,1.045,'#bdd5d9',1);
    if (i>=11 && labels[i]!==labels[i-11]) stencil.add(x,.077,z-.5,1.045,.026,.045,'#bdd5d9',1);
  }
  const boundaries=stencil.mesh(grid);
  const palette=['#563c3d','#174154','#5d4228','#354b75','#35364d','#503657',
                 '#184942','#653746','#324f3b','#44436d','#73452b'].map(c=>new T.Color(c));
  const dark=new T.Color('#172330'),base=new T.Color('#28303d'),sun=new T.Color('#b16c18');
  const greys=Array.from({length:121},(_,i)=>dark.clone().lerp(base,(i*11%23)/23));
  const orange=new T.Color('#ffae34'),red=new T.Color('#ff3b24');
  const color=new T.Color();
  const halos=Array.from({length:32},()=>addGlow(grid,glow,0,.32,0,1.74,1.7,'#ffab32',.4));
  const contact=new T.Mesh(new T.BoxGeometry(.088,.06,1),new T.MeshBasicMaterial({color:'#ff6c55'}));
  const [first,last]=net.collision.map(xy);
  contact.position.set((first[0]+last[0])/2,.346,(first[1]+last[1])/2);
  contact.rotation.y=Math.atan2(last[0]-first[0],last[1]-first[1]);
  grid.add(contact);
  const cursor=new T.LineSegments(new T.EdgesGeometry(new T.BoxGeometry(.955,.018,.955)),
    new T.LineBasicMaterial({color:'#ffe775'}));
  grid.add(cursor);
  const ring=addGlow(group,glow,0,3.3,0,17,16,'#f49a38',.085);
  function update(t,{bits=net.winner,region=false,focus=null,reveal=1,move=0,touch=false,hover=-1}){
    let active=0;
    ring.material.opacity=.05+.018*Math.sin(t*2.2);
    boundaries.visible=region;
    contact.visible=touch;
    cursor.visible=hover>=0;
    if (hover>=0){const [x,z]=xy(hover);cursor.position.set(x,.099,z);}
    for(let i=0;i<121;i++){
      let [x,z]=xy(i);
      const lit=focus?.includes(i), danger=touch && net.collision.includes(i);
      const light=bits[i] && i<Math.round(reveal*121);
      color.copy(region?palette[labels[i]]:greys[i]);
      if (light)color.lerp(sun,.091);
      if(focus)color.multiplyScalar(lit?1.1:.47);
      if(lit)color.lerp(orange,.32);
      if(danger)color.lerp(red,.76);
      if(i===hover)color.lerp(orange,.5);
      if(i===Math.floor(reveal*121))color.lerp(orange,.44);
      tiles.setColorAt(i,color);
      if(!light) {stars.setMatrixAt(i,matrix.makeScale(0,0,0));continue;}
      let h=.13,size=focus && !lit?.72:1;
      if(move>0) for(const [from,to] of net.moves) if(i===from){
        const end=xy(to);
        x+=(end[0]-x)*move;z+=(end[1]-z)*move;
        h+=Math.sin(move*Math.PI)*1.68;
        size+=.19*Math.sin(move*Math.PI);
      }
      stars.setMatrixAt(i,matrix.makeScale(size,size,size).setPosition(x,h,z));
      stars.setColorAt(i,color.set(focus&&!lit?'#a1978d':'#ffffff'));
      if(active<halos.length) {
        const halo=halos[active++];
        halo.visible=true;halo.position.set(x,h+.24,z);
        halo.material.color.set(danger?'#ff5b25':'#ffad2b');
        halo.material.opacity=danger?.85:lit?.65:focus?.077:.28+.075*Math.sin(1.46*t+i);
      }
    }
    while(active<halos.length)halos[active++].visible=false;
    stars.instanceMatrix.needsUpdate=true;
    if(stars.instanceColor)stars.instanceColor.needsUpdate=true;
    tiles.instanceColor.needsUpdate=true;
  }
  // Initialize the instance color attributes before compiling the shaders.
  update(0,{});
  return {grid,update,xy};
}

export function packages(scene,net){
  const glow=glowMap(), units=[],random=rng(8738);
  scene.background=new T.Color('#040810');
  for(const side of [0,1]){
    const group=new T.Group(),hardware=new Boxes();
    packageBase(group,hardware,side,glow);
    for(const [depth,w,col] of [[-.06,14.45,'#161d2b'],[-.22,13.91,'#293349'],[-.38,13.74,'#10161b']])
      hardware.add(0,depth,0,w,.18,w,col);
    const surface=side?chip(group,hardware,net,side,glow):puzzle(group,hardware,net,glow);
    hardware.mesh(group);
    for(const e of [-1,1]){
      addGlow(group,glow,0,.4,7.64*e,14,1.6,accents[side],.22);
      addGlow(group,glow,e*7.53,1.1,0,1,10,bright[side],.096);
    }
    const base=plane(31,26,glow,true);
    base.position.set(0,-.62,0);base.material.color.set(accents[side]);base.material.opacity=.23;group.add(base);
    const haze=addGlow(group,glow,0,-1.8,0,34,24,accents[side],.20);
    const frame=new T.Group();frame.add(group);group.position.y=-1.7;scene.add(frame);
    units.push({obj:frame,surface,haze,base});
  }
  const dust=new T.BufferGeometry(),coords=[],cols=[];
  for(let i=0;i<1850;i++){
    coords.push((random()-.5)*95,(random()-.6)*31,(random()-.5)*75);
    const amt=.1+random()*.44;
    cols.push(amt*.5,amt*.78,amt);
  }
  dust.setAttribute('position',new T.Float32BufferAttribute(coords,3));
  dust.setAttribute('color',new T.Float32BufferAttribute(cols,3));
  const sky=new T.Points(dust,new T.PointsMaterial({vertexColors:true,size:.058,opacity:.39,map:glow,blending:T.AdditiveBlending,transparent:true,depthWrite:false}));
  scene.add(sky);
  return {units,sky};
}
