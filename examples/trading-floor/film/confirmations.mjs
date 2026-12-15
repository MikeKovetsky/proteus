// SPDX-License-Identifier: Apache-2.0
// Verify the claims in The Third Confirmation and sample the 3D board from
// the actual learned image. Input is an untouched Mystery Exchange demo run.
import {readFileSync as read,writeFileSync as write,mkdirSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';
import {Chip} from '../dist/engine.mjs';
import {learnFiles,prepare,receiver,sample} from '../dist/learning.mjs';
import {original,settings} from '../dist/original.mjs';

const here = new URL('../.local/receipts/',import.meta.url);
// Another film can reuse these checks with its own run and output folder.
const folder = (arg,fallback)=>arg ? pathToFileURL(resolve(arg)+'/') : new URL(fallback,here);
const run = folder(process.argv[2],'experiment/');
const assets = folder(process.argv[3],'plates/');
const input = name=>read(new URL(name,run));
const save = (name,data)=>write(new URL(name,assets),data);
mkdirSync(assets,{recursive:true});
const report=JSON.parse(input('report.json'));
const {receipt,fork,witnesses,events,sessions,corpus}=report;
for (const [name,digest] of Object.entries(receipt.files)){
  assert.equal(createHash('sha256').update(input(name)).digest('hex'),digest);
}
assert.deepEqual(receipt.rules,settings());
assert.deepEqual([events,sessions,corpus.length,Object.keys(witnesses).length],[12890,2548,399,4]);
const net=await prepare(learnFiles.map(f=>read(new URL('../dist/'+f,import.meta.url))));
assert.deepEqual(net.images.racer,input('racer.bin'));
assert.deepEqual(net.probe,input('receiver.bin'));
const shots={count:net.count,gateCount:net.gateCount,events,sessions,rules:receipt.rules,
  stats:receipt.stats,bugs:witnesses,shortHistories:corpus.length};
const decoders=JSON.parse(execFileSync('python3',['-B','-c',`
import json,sys
from examples.mystery_exchange.gateway import position
r=json.load(sys.stdin)
def accounts(values):
    return [position(values,key) for key in ('correct','duplicate','same_quantity')]
for name,bug in r['witnesses'].items():
    assert position(bug['events'])==bug['expected']
    assert position(bug['events'],name)==bug['actual']!=bug['expected']
print(json.dumps([accounts([e['event'] for e in row]) for row in r['fork']]))
`],{input:JSON.stringify(report),cwd:fileURLToPath(new URL('../../../',import.meta.url))}));
assert.deepEqual(decoders[16],[40,40,40]);
assert.deepEqual(decoders[17],[80,120,40]);
shots.ledger=decoders[17];
shots.tieLedger=decoders[16];

// Replay every real probe request with the browser circuit and check the
// byte that comes back through the simulated Proteus receiver.
let exchange=original(net.exchange,settings());
const readFrames=[],writes=[];
const rx=receiver(net,shot=>readFrames.push(shot));
const log=JSON.parse(input('queries.json'));
assert.equal(log.length,receipt.stats.queries);
let replies=0;
for(const [word,answer] of log){
  exchange.reset();
  const observed=[];
  for(const a of Buffer.from(word,'hex')){
    observed.push(rx.receive(exchange.run(1+Math.floor(a/3),a%3-1)));
    replies++;
  }
  assert.equal(Buffer.from(observed).toString('hex'),answer);
}
assert.equal(replies,receipt.stats.frames);
const venue=rx.probe;
const image=input('clone.bin');
venue.load(image,0,n=>{
  const rows=(n-net.layout.header)/8;
  if(rows>0&&rows%16===0)writes.push({rows,...sample(net,venue)});
});
writes.push({rows:receipt.stats.entries,...sample(net,venue)});
for(let n=0;n<receipt.stats.entries;n++)for(let b=0;b<2;b++){
  assert.equal(venue.sram[512*b+n],image.readUInt32LE(net.layout.header+8*n+4*b));
}
for(const [key,steps] of [['read',readFrames],['write',writes]]){
  shots[key]=steps.map(({wires,ram,...rest})=>({...rest,ram:[...ram]}));
  save(key+'.bin',Buffer.concat(steps.map(s=>s.wires)));
}
exchange=null;
const sender=new Chip(net);
sender.load(input('racer.bin'));
// Each captured step uses the two physical program images. Inspect the
// four connected pin levels on every clock against the Verilator capture.
const step=(entry,name)=>{
  let age=-1,cycles=0,edge=0;
  const frames=new Uint8Array(240*net.count*2),pins=[];
  function tick(){
    assert.ok(++cycles<3600,'No ready signal');
    const request=sender.levels&3,arm=venue.levels&4;
    const mask=venue.clock(request)|sender.clock(arm);
    assert.equal(venue.oe,132);
    assert.equal(sender.oe,3);
    if(age<0&&!(mask&4))return;
    age++;
    if(age>=240)return;
    while(edge+1<entry.pins.length&&entry.pins[edge+1][0]<=age)edge++;
    assert.equal(mask,entry.pins[edge][1]&135,'Pin mismatch at tick '+age);
    pins.push(mask);
    let at=2*age*net.count;
    for(const dev of [sender,venue])for(const wire of net.outputs)frames[at++]=dev.w[wire];
  }
  sender.send(16+entry.offset,0,tick);
  for(let i=0;i<16;i++)tick();
  venue.send(entry.order,0,tick);
  while(age<3099)tick();
  assert.equal(pins.length,240);
  if(name){
    shots[name]={...entry,pins,ram:[[...sender.sram],[...venue.sram]]};
    save(name+'.bin',frames);
  }
};
for(const [index,name] of [[16,'tie'],[17,'late']]){
  const trace=fork[index];
  venue.send(0,0,()=>venue.clock(0));
  for(let i=0;i<32;i++)venue.clock(0);
  step(trace[0],index===16?'first':null);
  step(trace[1],name);
  assert.deepEqual(trace.map(e=>e.original),trace.map(e=>e.event));
  assert.deepEqual(trace.map(e=>e.event),index===16?[36,86,86,0]:[36,68,68,114]);
}
shots.confirmations=fork[17].slice(0,3).map(e=>({id:e.event>>5&3,qty:10*(e.event&15),code:e.event}));
assert.deepEqual(shots.confirmations.map(e=>e.id),[1,2,2]);
save('shots.json',JSON.stringify(shots));
console.log({replies,matchedEvents:events,sessions,accountShares:shots.ledger,confirmations:shots.confirmations,clocks:4*240});
