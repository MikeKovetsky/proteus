// SPDX-License-Identifier: Apache-2.0
import * as T from './lib/three.module.min.js';
import {buildBoard, centers} from './board.mjs';
import {BEFORE} from './engine.mjs';

const clamp=T.MathUtils.clamp;
const presets={
  overview:[0,1.28,0,.22,.617,1],
  racer:[-10,1.9,0,-.35,.82,1],
  venue:[10,1.9,0,.35,.82,1],
  row:[3.66,2.82,-5.85,-.62,.78,1],
  walk:[0,4.6,13,.04,.225,1]
};
const $=id=>document.getElementById(id);
export function createScene(net,inspect,setMode,lab=false) {
  const canvas=$('scene'), stage=$('stage');
  const renderer=new T.WebGLRenderer({canvas,alpha:false,antialias:true,powerPreference:'high-performance'});
  const scene=new T.Scene(), camera=new T.PerspectiveCamera(27,1,.05,240);
  const {chips,pulses,cap,sender}=buildBoard(scene,net,lab);
  let swapping=0, probeLine=0;
  const ray=new T.Raycaster();
  const cursor=new T.Vector2();
  const pointer=new Map(),keys=new Set();
  let mode='overview',w=1,h=1,walk=false,dragged=false,lastPinch=0;
  const dest=presets.overview.slice(), pos=dest.slice();
  let focus=null,snapshot=null,clock=0,modified=false;
  let runTime=0,changed=true,active=true,previous=0;
  const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
  const select=new T.Mesh(new T.BoxGeometry(1,1,1),new T.MeshBasicMaterial({color:0xffffff,
    wireframe:true,transparent:true,opacity:.96,depthTest:false}));
  select.visible=false;select.renderOrder=8;scene.add(select);
  const ring=lab?new T.Mesh(new T.TorusGeometry(.23,.022,8,40),
    new T.MeshBasicMaterial({color:0xffa039,depthTest:false})):null;
  if(ring){ring.visible=false;ring.renderOrder=9;scene.add(ring);}

  function moveTo(name) {
    if (!presets[name]) return;
    mode=name; walk=name==='walk'; modified=false;keys.clear();
    dest.splice(0,6,...presets[name]);changed=true;
    if (name==='overview' && w<650) dest[4]=.805;
    if (walk) pos.splice(0,6,...dest);
    if (name==='row') selectIndex(chips[1].mem,15);
    else clearSelection();
    setMode(name);
  }
  function selectIndex(object,index) {
    const matrix=new T.Matrix4();
    object.getMatrixAt(index,matrix);
    matrix.decompose(select.position,select.quaternion,select.scale);
    select.scale.multiplyScalar(1.08);
    focus={...object.userData,index};select.visible=true;
    if(ring){
      ring.visible=focus.type==='ram';
      ring.position.copy(select.position);
    }
    inspect(focus);changed=true;
  }
  function clearSelection() {
    focus=null;select.visible=false;if(ring)ring.visible=false;inspect(null);changed=true;
  }
  function resize(){
    w=stage.clientWidth;h=stage.clientHeight;
    renderer.setPixelRatio(Math.min(devicePixelRatio,1.75,Math.sqrt(3300000/(w*h))));
    renderer.setSize(w,h,false);
    camera.aspect=w/h;changed=true;
    if (mode==='overview' && !modified) dest[4]=w<650?.805:presets.overview[4];
  }
  new ResizeObserver(resize).observe(stage);
  resize();
  function updateCamera(dt){
    if(walk && keys.size){
      const ax=(keys.has('d')?1:0)-(keys.has('a')?1:0);
      const az=(keys.has('s')?1:0)-(keys.has('w')?1:0);
      const speed=Math.min(.05,dt)*8;
      dest[0]=clamp(dest[0]+(ax*Math.cos(dest[3])+az*Math.sin(dest[3]))*speed,-21,21);
      dest[2]=clamp(dest[2]+(az*Math.cos(dest[3])-ax*Math.sin(dest[3]))*speed,-12,16);
      changed=true;
    }
    let moving=false;
    for (let i=0;i<pos.length;i++){
      if (Math.abs(dest[i]-pos[i])<.0001||reduced)pos[i]=dest[i];
      else {pos[i]+=(dest[i]-pos[i])*(1-Math.exp(-dt*(walk?24:11)));moving=true;}
    }
    const [x,y,z,yaw,tilt,zoom]=pos;
    const wide=w/h;
    camera.fov=walk?74:27;
    const base=mode==='overview'?Math.max(46/wide, 20.35):mode==='row'?Math.max(5.6/wide,4.2):Math.max(24/wide,20.8);
    const distance=base/(2*Math.tan(camera.fov*Math.PI/360)*zoom);
    const direction=new T.Vector3(Math.cos(tilt)*Math.sin(yaw), Math.sin(tilt),Math.cos(tilt)*Math.cos(yaw));
    if(walk){
      camera.position.set(x,y,z);
      camera.lookAt(camera.position.clone().sub(direction));
    }else{
      camera.position.copy(direction).multiplyScalar(distance).add(new T.Vector3(x,y,z));
      if (camera.position.y < 1.5) camera.position.y=1.5;
      camera.lookAt(x,y,z);
    }
    camera.updateProjectionMatrix();camera.updateMatrixWorld();
    if(ring?.visible)ring.quaternion.copy(camera.quaternion);
    for(const side of [0,1]){
      const label=$(side?'venue-tag':'racer-tag');
      const projected=new T.Vector3(centers[side], 3.45, -5.2).project(camera);
      const sy=clamp((.5-projected.y/2)*h,w<726?88:79,h-70);
      const sx=(.5+projected.x/2)*w;
      label.style.transform='translate(-50%,-100%) translate('+sx+'px,'+sy+'px)';
      label.hidden=mode!=='overview'||modified||sx<46||sx>w-46;
    }
    changed=moving;
  }
  function zoom(factor) {
    if(walk){dest[1]=clamp(dest[1]/factor,4.12,11);}
    else dest[5]=clamp(dest[5]*factor,.62,mode==='overview'?5.5:lab?8:4.3);
    modified=true;changed=true;
  }
  function pick(e) {
    const r=canvas.getBoundingClientRect();
    cursor.set(2*(e.clientX-r.left)/r.width-1,1-2*(e.clientY-r.top)/r.height);
    ray.setFromCamera(cursor,camera);
    const visible=cap?.visible?chips.slice(1):chips;
    const [hit]=ray.intersectObjects(visible.flatMap(c=>[c.die,c.mem]),false);
    if(hit)selectIndex(hit.object,hit.instanceId);
    else clearSelection();
  }
  canvas.addEventListener('pointerdown',e=>{
    if(e.button!==0&&e.button!==2)return;
    canvas.setPointerCapture(e.pointerId);
    dragged=pointer.size>0;
    pointer.set(e.pointerId,[e.clientX,e.clientY]);
    if(pointer.size===2)lastPinch=pinch();
    canvas.classList.add('grabbing');
  });
  function pinch(){
    const [a,b]=pointer.values();
    return Math.hypot(a[0]-b[0],a[1]-b[1]);
  }
  canvas.addEventListener('pointermove',e=>{
    const p=pointer.get(e.pointerId); if(!p)return;
    const dx=e.clientX-p[0],dy=e.clientY-p[1];
    if(!dragged && Math.abs(dx)+Math.abs(dy)<4)return;
    dragged=true;modified=true;changed=true;
    pointer.set(e.pointerId,[e.clientX,e.clientY]);
    if(pointer.size===2){
      const d=pinch();if(d&&lastPinch)zoom(d/lastPinch);lastPinch=d;
    }else if(!walk && (e.shiftKey||e.buttons===2)){
      const speed=(mode==='overview'?44:20)/w/dest[5];
      dest[0]=clamp(dest[0]-(dx*Math.cos(dest[3])+dy*Math.sin(dest[3]))*speed,-21,21);
      dest[2]=clamp(dest[2]+(dx*Math.sin(dest[3])-dy*Math.cos(dest[3]))*speed,-12,12);
    }else{
      dest[3]-=dx*.006;
      dest[4]=clamp(dest[4]+dy*(walk?-.005:.006),walk?-1.35:.15,1.52);
    }
  });
  for(const t of ['pointerup','pointercancel','lostpointercapture']) canvas.addEventListener(t,e=>{
    if(!pointer.has(e.pointerId))return;
    if(!dragged && t==='pointerup' && e.button===0)pick(e);
    pointer.delete(e.pointerId);if(!pointer.size)canvas.classList.remove('grabbing');
  });
  canvas.addEventListener('contextmenu',e=>e.preventDefault());
  canvas.addEventListener('wheel',e=>{e.preventDefault();zoom(Math.exp(-clamp(e.deltaY,-100,100)*.003));},{passive:false});
  window.addEventListener('keydown',e=>{
    if(!walk||e.ctrlKey||e.metaKey||document.querySelector('dialog[open]'))return;
    const key=e.key.toLowerCase();
    if(['a','d','w','s'].includes(key)){keys.add(key);e.preventDefault();}
  });
  window.addEventListener('keyup',e=>keys.delete(e.key.toLowerCase()));
  window.addEventListener('blur',()=>keys.clear());
  for(const el of document.querySelectorAll('[data-key]')){
    el.addEventListener('pointerdown',e=>{el.setPointerCapture(e.pointerId);keys.add(el.dataset.key);});
    el.addEventListener('lostpointercapture',()=>keys.delete(el.dataset.key));
  }
  function sample(result,t,running=false) {
    const start=t*2*net.count;
    if(snapshot!==result || clock!==t){
      for(let side=0;side<2;side++){
        const at=start+side*net.count;
        chips[side].update(result.frames.subarray(at,at+net.count),result.ram[side]);
      }
      snapshot=result;clock=t;changed=true;
      if(focus)inspect(focus);
    }
    runTime=running?1:0;
  }
  function render(ms) {
    if(!active)return;
    requestAnimationFrame(render);
    if (document.hidden) return;
    const dt=(ms-previous)*.001;
    if(!changed && !keys.size && dt < (runTime?.016:.04)) return;
    if(reduced && !changed && !keys.size && !runTime)return;
    previous=ms;
    updateCamera(dt);
    if(swapping){
      const r=clamp((ms-swapping)/950,0,1);
      cap.position.y=22*r*r;
      sender.position.y=-4*(1-r)**3;
      if(r>=1){swapping=0;cap.visible=false;}
      changed=true;
    }
    const pins=snapshot?snapshot.pins[(lab?0:BEFORE)+clock]:probeLine;
    pulses.forEach(({pulse,core,side},i)=>{
      const high=(pins>>i)&1;
      const f=(((reduced?0:ms*.001)*(runTime?1.7:.42)+i*.371)%1);
      const x=(f-.5)*4.9*(side?-1:1);
      pulse.position.x=core.position.x=x;
      pulse.material.opacity=high?.98:.26;
      core.scale.x=high?1.4:.48;
      core.visible=Boolean(high);
      pulse.visible=core.visible;
    });
    for (let i=0;i<2;i++){
      chips[i].lamp.material.opacity=.14+(reduced?0:.05*Math.sin(ms/900+i))+(runTime?.26:0);
    }
    renderer.render(scene,camera);
  }
  canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();active=false;});
  canvas.addEventListener('webglcontextrestored',()=>{active=true;changed=true;requestAnimationFrame(render);});
  requestAnimationFrame(render);
  function sealed(on){
    clearSelection();
    swapping=!on&&!reduced?performance.now():0;
    cap.visible=on||!!swapping;cap.position.y=0;
    sender.visible=!on;sender.position.y=0;
    snapshot=null;probeLine=0;changed=true;
    moveTo('overview');
  }
  function observe(side,data,running=false){
    chips[side].update(data.wires,data.ram);
    snapshot=null;probeLine=data.line;changed=true;runTime=running?1:0;
  }
  function memory(row){
    moveTo('venue');
    selectIndex(chips[1].mem,512+row);
    dest.splice(0,6,select.position.x,select.position.y,select.position.z,1.32,1.05,5);
    changed=true;
  }
  return {moveTo,zoom,clearSelection,sample,sealed,observe,memory,get mode(){return mode;}};
}
