// SPDX-License-Identifier: Apache-2.0
// Cross-check the film's sampled SPI windows with the independent Verilator run.
import {readFileSync,writeFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {gzipSync} from 'node:zlib';
import assert from 'node:assert/strict';
import {Chip,parseCircuit} from '../../trading-floor/dist/engine.mjs';

const root=fileURLToPath(new URL('../../../',import.meta.url));
const out=resolve(process.argv[2]), file=name=>readFileSync(resolve(out,'run',name));
const web=name=>readFileSync(resolve(root,'examples/trading-floor/dist',name));
const sha=b=>createHash('sha256').update(b).digest('hex');
const receipt=JSON.parse(file('receipt.json')), card=JSON.parse(file('reveal.json'));
assert.deepEqual(card,JSON.parse(readFileSync(new URL('./card.json',import.meta.url))));
assert.equal(sha(file('reveal.json')),receipt.commitment);
for(const [name,digest] of Object.entries(receipt.files))assert.equal(sha(file(name)),digest);
const {stats,settings}=receipt;
const {transactions,traces,mutation,exhaustive,absent,transcript}=JSON.parse(file('verification.json'));
assert.deepEqual([settings.clock_khz,settings.serve,stats.entries,stats.queries,transactions],[60000,6000,109,3328,3606]);
assert.deepEqual(stats.paths.at(-1),card.key);
assert.equal(absent,'MISO is not driven as SCK rises');
assert.match(mutation,/^transaction 5 /);
assert.equal(exhaustive.complete&&exhaustive.equal,true);
const {original,clone,damaged}=traces;
const message=read=>Buffer.from(read.rx.slice(1,9)).toString('ascii');
assert.equal(message(original[1]),'JANE ST.');
assert.equal(message(damaged[1]),'KANE ST.');
assert.equal(damaged[1].rx[1]^original[1].rx[1],1);
assert.deepEqual(damaged[1].rx.slice(2),original[1].rx.slice(2));
assert.deepEqual(original[2].rx,original[0].rx);
assert(original[0].rx.every(x=>x===255));
const py=(source,input)=>execFileSync('python3',['-B','-c',source],{input,cwd:root});
const probe=py('import sys;from learn.host.probes import SPI;sys.stdout.buffer.write(SPI[2500])');
const image=file('clone.bin');
const fault=py('import sys;from learn.lab.swap import damage;sys.stdout.buffer.write(damage(sys.stdin.buffer.read(),74))',image);
const delta=image.findIndex((v,i)=>v!==fault[i]);
assert.equal(image.filter((v,i)=>v!==fault[i]).length,1);
assert.equal(image[delta]^fault[delta],1);
const header=image.length-8*stats.entries,row=(delta-header-4)/8;
assert(Number.isInteger(row)&&row>=0&&row<stats.entries);
const net={...parseCircuit(web('circuit.bin')),module:await WebAssembly.compile(web('chip.wasm'))};
const data={row,transactions,transcript,queries:stats.queries,rows:stats.entries,key:card.key,read:card.read,
  count:net.count,gateCount:net.gateCount,activity:{},answer:message(clone[1]),other:message(damaged[1]),
  model:stats.states,raw:clone[1],relocked:clone[2].rx.slice(1,9),bad:damaged[1]};
const frames=[];
function record(chip){
  const sample=Buffer.alloc(net.count+4096);
  for(let i=0;i<net.count;i++)sample[i]=chip.w[net.outputs[i]];
  chip.sram.forEach((n,i)=>sample.writeUInt32LE(n,net.count+4*i));
  frames.push(sample);
}
function sequence(name,f){
  const start=frames.length;f();
  data.activity[name]=[start,frames.length-start];
}
// Illustrate a read with the probe program, driving its input with the
// reference's reply. Check data in both directions, including host readback.
sequence('probe',()=>{
  const chip=new Chip(net);
  chip.load(probe,4);
  chip.ui=0;
  let tick=0,sent=[],b=0,bits=0,index=0;
  const run=()=>{
    const prev=chip.levels;
    const bitIndex=index-Number(!!(prev&1));
    const miso=original[1].rx[bitIndex>>3]>>(7-bitIndex%8)&1;
    chip.clock(miso<<2);
    if(!(chip.levels&8)&&(chip.levels&1)&&!(prev&1)){
      b=(b<<1)|(chip.levels>>1&1);index++;
      if(++bits===8){sent.push(b);bits=0;b=0;}
    }
    if(tick++%5===0)record(chip);
  };
  for(let i=0;i<5;i++)run();
  function expect(want){
    while(!(chip.host&32)){run();assert(tick<12000);}
    let got=0;
    for(const shift of [0,4]){
      got|=(chip.host&15)<<shift;chip.ui^=128;
      for(let i=0;i<5;i++)run();
    }
    assert.equal(got,want);
    assert(!(chip.host&128));
  }
  function send(x){chip.send(x,chip.ui&128,run);}
  send(1);expect(0);
  original[1].tx.slice(0,9).forEach((value,i)=>{send(3);send(value);expect(original[1].rx[i]);});
  send(2);expect(0);
  assert.deepEqual(sent,original[1].tx.slice(0,9));
});
function exercise(img,broken){
  const chip=new Chip(net);
  const load=()=>chip.load(img,24,n=>{
    if(!broken&&n>=header&&(n-header)%8===0)record(chip);
  });
  if(broken)load();else sequence('load',load);
  for(let i=0;i<stats.entries;i++)for(let bank=0;bank<2;bank++)
    assert.equal(chip.sram[bank*512+i],img.readUInt32LE(header+i*8+bank*4));
  const host=chip.ui;
  let wire=null;
  function run(n,input){
    for(let i=0;i<n;i++){
      const out=chip.clock(input);
      assert.equal(chip.ui,host);
      assert.equal(chip.oe&~4,0);
      if(wire){wire.push(input|out);record(chip);}
    }
  }
  function transfer(tx){
    run(10,16);
    const reply=[];
    for(const byte of tx){
      let value=0;
      for(let i=7;i>=0;i--){
        const level=16|((byte>>i&1)<<1);
        run(i===7?3:5,level);
        assert.equal(chip.oe,4);
        const bit=chip.levels&4;
        value=value<<1|bit>>2;
        run(5,level|1);
        assert.equal(chip.levels&4,bit);
      }
      run(2,16);reply.push(value);
    }
    run(10,24);assert.equal(chip.oe,0);return reply;
  }
  run(60,8);run(500,24);
  const refs=broken?damaged:clone;
  refs.forEach((ref,i)=>{
    assert.deepEqual(ref.tx,original[i].tx);
    assert.deepEqual(ref.edges,original[i].edges);
    if(!broken)assert.deepEqual(ref.rx,original[i].rx);
    if(i===1)for(const command of card.key)assert.deepEqual(transfer([command]),[255]);
    if(broken&&i===0){assert.deepEqual(transfer(ref.tx),ref.rx);return;}
    wire=[];
    sequence(broken?'fault':['locked','read','empty'][i],()=>{
      assert.deepEqual(transfer(ref.tx),ref.rx);
    });
    for(const [j,t] of ref.edges.entries()){
      assert.equal(wire[t]&1,1);
      assert.equal((wire[t]>>2)&1,(ref.rx[j>>3]>>(7-j%8))&1);
    }
    wire=null;
  });
}
exercise(image,false);exercise(fault,true);
assert.equal(net.count,8425);
writeFileSync(resolve(out,'shots.json'),JSON.stringify(data));
writeFileSync(resolve(out,'die.gz'),gzipSync(Buffer.concat(frames),{level:6}));
console.log({answer:data.answer,changed:data.other,row,transactions,frames:frames.length,activity:data.activity,
  sampledBits:[...clone,...damaged.slice(1)].reduce((n,r)=>n+r.edges.length,0),exhaustive});
