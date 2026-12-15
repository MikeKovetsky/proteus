// SPDX-License-Identifier: Apache-2.0
import {Chip, setup} from './engine.mjs';
import {discover,assemble} from './discover.mjs';

export const learnFiles=['chip.wasm','circuit.bin','racer.bin','exchange.wasm','probe.bin','layout.json'];
export async function prepare([wasm,circuit,racer,exchange,probe,layout]){
  const net=await setup([wasm,circuit,racer]);
  net.exchange=await WebAssembly.compile(exchange);
  net.probe=probe;
  net.layout=JSON.parse(new TextDecoder().decode(layout));
  return net;
}

function levels(chip,net){
  const values=new Uint8Array(net.count);
  for(let i=0;i<values.length;i++)values[i]=chip.w[net.outputs[i]];
  return values;
}

// A measurement ends at channel 1 of an actual Proteus UART receiver.
// Read each nibble through the external host interface.
export function receiver(net, onSample) {
  const probe=new Chip(net);
  probe.load(net.probe,2);
  probe.ui=0;
  const idle=()=>{for(let i=0;i<4;i++)probe.clock(2);};
  idle();
  let count=0;
  function receive(pins) {
    count++;
    let snapshot;
    for(let i=0;i<pins.length;i++){
      const line=(pins[i]>>6)&2;
      probe.clock(line);
      if(onSample && count%32===1 && i===109)snapshot={...sample(net,probe),line};
    }
    idle();
    if((probe.host&224)!==96)throw Error('The probe missed a reply.');
    const lo=probe.host&15;
    probe.ui=128;idle();
    const byte=lo|((probe.host&15)<<4);
    probe.ui=0;idle();
    if((probe.host&224)!==64)throw Error('Unexpected extra reply.');
    probe.ui=16;idle();
    if(probe.host&32)throw Error('Serial framing error.');
    probe.ui=0;idle();
    if(snapshot)onSample({...snapshot,count,byte});
    return byte;
  }
  return {probe,receive};
}

function action(a){return [1+Math.floor(a/3),a%3-1];}
export function learn(teacher,rx,onState=()=>{}){
  let frames=0, queries=0;
  const transcript=[],singles=[];
  const model=discover(word=>{
    teacher.reset();
    queries++;
    const replies=word.map(symbol=>{
      frames++;
      const pins=teacher.run(...action(symbol));
      const reply=rx.receive(pins);
      // Keep the six opening probes for inspection. Discovery sees only the
      // final byte of each sequence returned by the receiver.
      if(word.length===1)singles[symbol]=Array.from(pins);
      return reply;
    });
    transcript.push([word,replies]);
    return replies.at(-1);
  },(q,path,row)=>onState({q,path,row,frames,queries}));
  return {...model,queries,frames,transcript,singles};
}

// A recorded reference is kept separate from the compiler. Test both orders
// at unseen offsets as well as ties, starting from every discovered state.
export function reference(teacher,paths){
  const captures=paths.map((path,q)=>Array.from({length:6},(_,a)=>{
    teacher.reset();
    for(const step of path)teacher.run(...action(step));
    const [order,sign]=action(a);
    const offset=sign*(2+((q*7+order*3)%15));
    return {order,offset,pins:teacher.run(order,offset)};
  }));
  const custom=[1,2].map(order=>Array.from({length:33},(_,i)=>{
    teacher.reset();return teacher.run(order,i-16);
  }));
  return {captures,custom};
}


// Save at quiet boundaries only. The two SRAM arrays hold the installed images
// throughout a test. The mutable registers and host pins reset with the snapshot.
function checkpoint(chip){
  const {ui,wr,levels,host,oe}=chip;
  return {w:chip.w.slice(),ui,wr,levels,host,oe};
}
function restore(chip,{w,...io}) {
  chip.w.set(w);
  Object.assign(chip,io);
}

export function analyze(pins){
  const start=pins.findIndex(p=>!(p&128));
  if(start<0 || start+200>pins.length)throw Error('Reply never arrived.');
  let event=0;
  for(let i=0;i<10;i++){
    const bit=pins[start+i*20]>>7;
    for(let j=1;j<20;j++)if((pins[start+i*20+j]>>7)!==bit)throw Error('Unstable serial bit.');
    if(i===0?bit:i===9?!bit:false)throw Error('Bad framing.');
    if(i>0&&i<9)event|=bit<<(i-1);
  }
  return {event,start,decision:pins.findIndex(p=>!(p&4)),match:pins.findIndex(p=>p&1),cancel:pins.findIndex(p=>p&2)};
}

export function program(net,model,onWrite=()=>{},venue=new Chip(net)) {
  const {layout}=net;
  const image=assemble(layout,model.rows);
  const sender=new Chip(net);
  sender.load(net.images.racer);
  venue.load(image,0,n=>{
    const count=(n-layout.header)/8;
    if(count>0&&Number.isInteger(count)&&count%16===0)onWrite(count,venue);
  });
  const view=new DataView(image.buffer);
  for(let i=0;i<layout.rows;i++)for(let bank=0;bank<2;bank++){
    if(venue.sram[512*bank+i]!==view.getUint32(layout.header+8*i+4*bank,true))
      throw Error('SRAM verification failed in row '+i+'.');
  }
  onWrite(layout.rows,venue);
  const save=()=>[checkpoint(sender),checkpoint(venue)];
  const clean=save();
  function measure(state,order,offset,capture=false,drain=false){
    if((order!==1&&order!==2)||!Number.isInteger(offset)||Math.abs(offset)>16)throw Error('Bad race settings.');
    restore(sender,state[0]);restore(venue,state[1]);
    const pins=new Uint8Array(240);
    const frames=capture?new Uint8Array(2*net.count*pins.length):null;
    let age=-1,cycles=0;
    function pulse(){
      if(++cycles>3800)throw Error('No arm signal from the replacement.');
      const request=sender.levels&3, arm=venue.levels&4;
      const mask=venue.clock(request)|sender.clock(arm);
      if(venue.oe!==132||sender.oe!==3||(venue.host&192)!==64||(sender.host&192)!==64)
        throw Error('Unexpected pad direction or host status.');
      if(age<0 && !(mask&4))return;
      age++;
      if(age>=pins.length)return;
      pins[age]=mask;
      if(frames){
        let j=2*net.count*age;
        for(const chip of [sender,venue])for(const wire of net.outputs)frames[j++]=chip.w[wire];
      }
    }
    sender.send(offset+16,0,pulse);
    for(let i=0;i<16;i++)pulse();
    venue.send(order,0,pulse);
    while(age<pins.length-1)pulse();
    if(drain){
      while(age<3100)pulse();
      if((sender.levels&3)||(venue.levels&4))throw Error('Requests did not clear.');
    }
    return {pins,frames};
  }
  return {image,venue,sender,measure,clean,save};
}

export function compare(expected,actual){
  if(expected.length!==240||actual.length!==expected.length)throw Error('Incomplete pin comparison.');
  const first=expected.findIndex((p,i)=>p!==actual[i]);
  return {want:analyze(expected),got:analyze(actual),first};
}

// Each prefix starts at a checkpoint reached by clocking the actual pair.
// The sealed exchange is absent. Only its earlier pin measurements are used.
export function verifyPair(pair,rows,references,progress=()=>{}){
  const states=[pair.clean], tests=[];
  for(const [q,cases] of references.captures.entries()){
    if(!states[q])throw Error('Unreachable test state.');
    for(const [a,{order,offset,pins}] of cases.entries()){
      const [next,event]=rows[q][a];
      const actual=pair.measure(states[q],order,offset,false,!states[next]);
      const {want,got,first}=compare(pins,actual.pins);
      if(first!==-1 || got.event!==event || got.match!==32 || got.cancel!==32+offset)
        throw Error('Replacement differs at state '+q+', tick '+first+'.');
      if(!states[next])states[next]=pair.save();
      tests.push({q,order,offset,event:got.event,original:want.event,decision:got.decision,start:got.start,
        originalPins:[...pins],replacementPins:[...actual.pins]});
    }
    progress(tests.length);
  }
  return tests;
}

export function tryOrder(net,pair,references,order,offset,damaged,capture=true){
  if(![1,2].includes(order)||!Number.isInteger(offset)||Math.abs(offset)>16)throw Error('Invalid challenge.');
  const slot=3*(order-1)+1+Math.sign(offset);
  const row=net.layout.slots[slot];
  const before=pair.venue.sram[512+row];
  // XOR the low bit of word B in the simulated memory itself. Read it back
  // while the fault is present, then restore it for independent experiments.
  if(damaged)pair.venue.sram[512+row]^=1;
  try {
    const after=pair.venue.sram[512+row];
    const expected=references.custom[order-1][offset+16];
    const {pins,frames}=pair.measure(pair.clean,order,offset,capture);
    const result=compare(expected,pins);
    if(damaged ? result.first<0 || (result.got.event^result.want.event)!==1 : result.first>=0)
      throw Error('The fault check did not reproduce.');
    return {...result,order,offset,damaged,row,before,after,expected,pins,frames,
      ram:[pair.sender.sram.slice(),pair.venue.sram.slice()]};
  } finally {
    pair.venue.sram[512+row]=before;
  }
}

export function sample(net,chip){
  return {wires:levels(chip,net),ram:chip.sram.slice()};
}
