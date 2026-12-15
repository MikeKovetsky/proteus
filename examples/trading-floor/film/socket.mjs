// SPDX-License-Identifier: Apache-2.0
// Captures for The Missing Chip. Both inputs are unmodified simulation runs.
// Check the controller's samples, including the two reads of the one-shot message.
import {readFileSync as read,writeFileSync as write,mkdirSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {Chip} from '../dist/engine.mjs';
import {learnFiles,prepare,sample} from '../dist/learning.mjs';

const base=new URL('../.local/socket/',import.meta.url);
const folder=fileURLToPath(base);
const get=name=>read(new URL('spi/'+name,base));
const save=(name,data)=>write(new URL('plates/'+name,base),data);
mkdirSync(new URL('plates/',base),{recursive:true});
const receipt=JSON.parse(get('receipt.json'));
const {settings,stats}=receipt;
for(const [name,digest] of Object.entries(receipt.files)){
  assert.equal(createHash('sha256').update(get(name)).digest('hex'),digest);
}
const {traces,transactions,absent}=JSON.parse(get('verification.json'));
assert.equal(absent,'MISO is not driven as SCK rises');
assert.deepEqual([transactions,settings.clock_khz,settings.serve,stats.queries,stats.entries],[3606,60000,6000,3328,109]);
assert.deepEqual(stats.paths.at(-1),[15,48,150]);
const path=stats.paths.at(-1),net=await prepare(learnFiles.map(f=>read(new URL('../dist/'+f,import.meta.url))));
const chip=new Chip(net),image=get('clone.bin'),program=[],wireStates=[];
const record=rows=>{
  const {ram,wires}=sample(net,chip);
  program.push({rows,ram:[...ram]});
  wireStates.push(wires);
};
chip.load(image,24,n=>{
  const rows=(n-net.layout.header)/8;
  if(rows>=0&&rows%3===0)record(rows);
});
record(stats.entries);
for(let i=0;i<stats.entries;i++)for(let bank=0;bank<2;bank++)
  assert.equal(chip.sram[bank*512+i],image.readUInt32LE(net.layout.header+8*i+bank*4));
save('program.bin',Buffer.concat(wireStates));

// Run the learned SPI program in the same gate simulator used for the board.
// P0 is clock, P1 command, P2 reply, P3 select and P4 reset (both active low).
const wire=[],frames=[];
const run=(n,input,dump=false)=>{
  for(let i=0;i<n;i++){
    const out=chip.clock(input);
    assert.equal(chip.oe & ~4,0);
    if(dump){
      wire.push(input|out);
      frames.push(Uint8Array.from(net.outputs,idx=>chip.w[idx]));
    }
  }
};
const transfer=(tx,dump=false)=>{
  run(10,16,dump);
  const reply=[];
  for(const byte of tx){
    let value=0;
    for(let i=7;i>=0;i--){
      const input=16|((byte>>i&1)<<1);
      run(i===7?3:5,input,dump);
      assert.equal(chip.oe,4,'reply line floating');
      const bit=chip.levels&4;
      value=(value<<1)|(bit>>2);
      run(5,input|1,dump);
      assert.equal(chip.levels&4,bit,'reply changed during clock high');
    }
    run(2,16,dump);
    reply.push(value);
  }
  run(10,24,dump);
  assert.equal(chip.oe,0);
  return reply;
};
run(60,8);
run(500,24);
for(let i=0;i<3;i++){
  const ref=traces.original[i],copy=traces.clone[i];
  assert.deepEqual(copy.tx,ref.tx);
  assert.deepEqual(copy.rx,ref.rx);
  assert.deepEqual(copy.edges,ref.edges);
  if(i===1)for(const op of path)assert.deepEqual(transfer([op]),[255]);
  const origin=wire.length;
  const received=transfer(copy.tx,i>0);
  assert.deepEqual(received,copy.rx);
  if(i>0)for(const [k,cycle] of copy.edges.entries()){
    const pins=wire[origin+cycle];
    assert.equal(pins&1,1);
    assert.equal((pins>>2)&1,(ref.rx[k>>3]>>(7-k%8))&1);
  }
  assert.equal(Buffer.from(received.slice(1,9)).toString('hex'),i===1?'50524f5445555321':'ffffffffffffffff');
}
save('spi.bin',Buffer.concat(frames));
// Illustrate a missed deadline by delaying the falling edge of the reply.
// Only the second curve has artificial delay. The actual capture passes.
const readout=traces.clone[1],edge=readout.edges[8];
const at=t=>readout.pins.findLast(([cycle])=>cycle<=t)[1];
const bit=t=>(at(t)>>2)&1;
const fall=readout.pins.find(([t])=>t>readout.edges[7] && bit(t-1)===1 && bit(t)===0)[0];
const late=fall+2;
assert.deepEqual([edge,fall,bit(edge),bit(edge-2)],[93,92,0,1]);
assert.ok(late>edge);
const spi={path,program,queries:stats.queries,rows:stats.entries,transactions,reply:Buffer.from(readout.rx.slice(1,9)).toString('ascii'),
  clock:settings.serve*1000,edge,fall,late,readback:readout.rx.slice(1,9),bits:readout.edges.slice(8,16).map(bit),
  pins:wire,ram:[...chip.sram]};
assert.deepEqual(spi.bits,[0,1,0,1,0,0,0,0]);
// The wide shot draws each change one core cycle before the sample.
for(const [i,b] of spi.bits.entries()){
  const clock=readout.edges[8+i];
  assert.equal(bit(clock),b);
  assert.equal(bit(clock-1),b);
  assert.equal(bit(clock-2),i?spi.bits[i-1]:1);
}
execFileSync(process.execPath,[fileURLToPath(new URL('confirmations.mjs',import.meta.url)),'venue','plates'],{cwd:folder,stdio:'inherit'});
const shots=JSON.parse(read(new URL('plates/shots.json',base)));
const fork=JSON.parse(read(new URL('venue/report.json',base))).fork;
const accounting=JSON.parse(execFileSync('python3',['-B','-c',`
import json,sys
from examples.mystery_exchange.gateway import position
runs=json.load(sys.stdin)
def test(run):
    events=[step["event"] for step in run[:2]]
    return [position(events),position(events,"first_fill")]
print(json.dumps([test(run) for run in runs]))
`],{input:JSON.stringify([fork[16],fork[17]]),cwd:fileURLToPath(new URL('../../../',import.meta.url))}));
assert.deepEqual(accounting,[[40,40],[80,40]]);
assert.deepEqual([shots.tie.match,shots.tie.cancel,shots.late.match,shots.late.cancel],[32,32,32,33]);
save('shots.json',JSON.stringify({...shots,spi,accounting}));
console.log({transactions,reply:spi.reply,rows:spi.rows,edge,fall,late,accounting,spiClocks:wire.length});
