// SPDX-License-Identifier: Apache-2.0
// Capture the film's gate values, SRAM contents and order traces. Compare
// both generations against independent Verilator and reference runs.
import {readFileSync as read,writeFileSync as write,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import {Chip} from '../dist/engine.mjs';
import {prepare,learnFiles,receiver,sample,analyze} from '../dist/learning.mjs';
import {original} from '../dist/original.mjs';

const [dir,assets] = process.argv.slice(2);
if (!dir || !assets) throw Error('Expected the lineage.py output directory and capture directory.');
mkdirSync(assets,{recursive:true});
const load=name=>JSON.parse(read(join(dir,name+'.json')));
const output=(name,data)=>write(join(assets,name),data);
const net=await prepare(learnFiles.map(f=>read(new URL('../dist/'+f,import.meta.url))));
const card=load('card'),record=load('lineage');
const [rows,stats,queries]=load('A');
assert.deepEqual(load('B')[0],rows);
const [other]=load('B2');
const changes=rows.flat().flatMap((v,i)=>JSON.stringify(v)===JSON.stringify(other.flat()[i])?[]:[i]);
assert.equal(changes.length,4);
assert.ok(changes.every(i=>i%6===1));
const shots={count:net.count,gateCount:net.gateCount,stats,events:record.baseline.events,
  sessions:record.baseline.sessions,slots:[],rows};
assert.deepEqual([shots.events,shots.sessions,record.changed.events],[12888,2547,12888]);

// These are the original receiver's responses, before any replacement.
let exchange=original(net.exchange,card);
const rxFrames=[],rx=receiver(net,x=>rxFrames.push(x));
let replies=0;
for(const [word,expected] of queries){
  exchange.reset();
  const bytes=Buffer.from(word,'hex').map(a=>rx.receive(exchange.run(1+Math.floor(a/3),a%3-1)));
  replies+=bytes.length;
  assert.equal(bytes.toString('hex'),expected);
}
assert.equal(replies,5589);
assert.equal(replies,stats.frames);
function stack(key,shotsInTime){
  shots[key]=shotsInTime.map(({wires,ram,...rest})=>({...rest,ram:[...ram]}));
  output(key+'.bin',Buffer.concat(shotsInTime.map(v=>v.wires)));
}
stack('listen',rxFrames);
for(const key of ['A','B','A2','B2']){
  const changed=key.endsWith('2'), writes=[];
  // Load the exact host binary. The browser assembler uses a different
  // state enumeration and can assign different addresses to the same rule.
  const image=read(join(dir,key+'.bin'));
  const venue=new Chip(net),sender=new Chip(net);
  sender.load(net.images.racer);
  venue.load(image,0,n=>{
    const rows=(n-net.layout.header)/8;
    if(rows>0&&rows%8===0)writes.push({rows,...sample(net,venue)});
  });
  writes.push({rows:net.layout.rows,...sample(net,venue)});
  for(let i=0;i<net.layout.rows;i++)for(let bank=0;bank<2;bank++){
    assert.equal(venue.sram[i+512*bank],image.readUInt32LE(net.layout.header+i*8+bank*4));
  }
  if(key.startsWith('B'))stack(changed?'reload':'load',writes);
  const reference=original(net.exchange,changed?{...card,ties:['CFC','FFC']}:card);
  for(let i=0;i<3;i++){
    const expected=record.trials[key][i];
    venue.send(0,0,()=>venue.clock(0));
    for(let j=0;j<32;j++)venue.clock(0);
    const pins=new Uint8Array(240),gates=Buffer.alloc(240*net.count);
    let age=-1,cycles=0;
    function tick(){
      assert.ok(++cycles<3600,'no ready signal');
      const input=sender.levels&3,armed=venue.levels&4;
      const mask=venue.clock(input)|sender.clock(armed);
      assert.equal(venue.oe,132);
      assert.equal(sender.oe,3);
      if(age<0&&!(mask&4))return;
      if(++age>=240)return;
      pins[age]=mask;
      let at=age*net.count;
      for(const wire of net.outputs)gates[at++]=venue.w[wire];
    }
    sender.send(15+i,0,tick);
    for(let j=0;j<16;j++)tick();
    venue.send(1,0,tick);
    while(age<3099)tick();
    reference.reset();
    assert.deepEqual(pins,reference.run(1,i-1));
    let edge=0;
    for(let t=0;t<240;t++){
      while(edge+1<expected.pins.length&&expected.pins[edge+1][0]<=t)edge++;
      assert.equal(pins[t],expected.pins[edge][1]&135,'Verilator mismatch at '+key+' clock '+t);
    }
    const got=analyze(pins);
    for(const field of Object.keys(got))assert.equal(got[field],expected[field]);
    assert.equal(got.event,i===0||changed&&i===1?58:33);
    if(i===1){
      shots[key]={...got,pins:[...pins],ram:[...venue.sram]};
      output(key+'.bin',gates);
    }
  }
}
for(let i=0;i<512;i++){
  if([i,i+512].some(j=>shots.A.ram[j]!==shots.A2.ram[j]))shots.slots.push(i);
}
assert.equal(shots.slots.length,4);
assert.deepEqual(shots.A,shots.B);
assert.deepEqual(shots.A2,shots.B2);
assert.equal(shots.B.pins.findIndex((b,t)=>b!==shots.B2.pins[t]),59);
output('shots.json',JSON.stringify(shots));
console.log({replies,verifiedClocks:4*3*240,cells:net.count,programRows:net.layout.rows,
  changedSlots:shots.slots,events:shots.events,before:shots.B.event,after:shots.B2.event});
