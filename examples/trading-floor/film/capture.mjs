// SPDX-License-Identifier: Apache-2.0
// Run the public simulator offline. Refuse to narrate a result that has drifted.
import {mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {files,setup,simulate,BEFORE} from '../dist/engine.mjs';
import {learnFiles,prepare,receiver,learn,program,reference,verifyPair,tryOrder,sample,analyze} from '../dist/learning.mjs';
import {original,settings} from '../dist/original.mjs';
const read = names => names.map(file=>readFileSync(new URL('../dist/'+file,import.meta.url)));
const dest = new URL('../.local/film/plates/',import.meta.url);
mkdirSync(dest,{recursive:true});
const save=(file,data)=>writeFileSync(new URL(file,dest),data);
const race = await setup(read(files));
const {count,gateCount}=race;
const shots = {count,gateCount};
for(const policy of ['fill','cancel']){
  const {frames,ram,pins,match,cancel,decision,positions} = simulate(race,{policy,offset:0,replay:false});
  assert.deepEqual([match,cancel,decision,positions[0]],[32,32,36,policy==='fill'?100:0]);
  save(policy+'.bin',frames);
  shots[policy]={match,cancel,decision,shares:positions[0],pins:[...pins.slice(BEFORE,BEFORE+65)],ram:ram.map(r=>[...r])};
}
const delta=shots.fill.ram[1].flatMap((v,i)=>v===shots.cancel.ram[1][i]?[]:[i%512]);
assert.deepEqual([...new Set(delta)],[15]);

const net=await prepare(read(learnFiles));
assert.equal(net.count,count);
let teacher=original(net.exchange,settings());
shots.orders=[1,2].map(order=>{
  teacher.reset();
  return Array.from({length:3},()=>10*(analyze(teacher.run(order,5)).event&15));
});
assert.deepEqual(shots.orders,[[40,40,20],[30,50,20]]);
const samples=[],writes=[],states=[];
const rx=receiver(net,shot=>samples.push(shot));
const model=learn(teacher,rx,data=>states.push(data));
assert.deepEqual([model.queries,model.frames,model.rows.length,model.rows.flat().length],[582,2310,16,96]);
const pair=program(net,model,(rows,chip)=>writes.push({rows,...sample(net,chip)}),rx.probe);
const refs=reference(teacher,model.paths);
teacher=null;
const tests=verifyPair(pair,model.rows,refs);
assert.equal(tests.length,96);
for(const test of tests){
  assert.equal(test.originalPins.length,240);
  assert.deepEqual(test.originalPins,test.replacementPins);
}
for(const [name,damaged] of [['good',false],['bad',true],['fixed',false]]){
  const {got,want,pins,expected,ram,row,before,after,first,frames}=tryOrder(net,pair,refs,1,5,damaged);
  assert.deepEqual([row,before,after,want.event,got.event,first],[201,0x180024,damaged?0x180025:0x180024,36,damaged?37:36,damaged?59:-1]);
  shots[name]={got,want,pins:[...pins],expected:[...expected],ram:ram.map(r=>[...r]),row,before,after,first};
  if(name!=='fixed')save(name+'.bin',frames);
}
for (const [name,steps] of [['read',samples],['write',writes]]){
  shots[name]=steps.map(({wires,ram,...fields})=>({...fields,ram:[...ram]}));
  save(name+'.bin',Buffer.concat(steps.map(s=>s.wires)));
}
Object.assign(shots,{states,tests,slots:net.layout.slots,rows:net.layout.rows,probes:model.queries,replies:model.frames});
save('shots.json',JSON.stringify(shots));
console.log(JSON.stringify({count,gateCount,orders:shots.orders,states:states.length,probes:shots.probes,replies:shots.replies,
  rows:shots.rows,matched:tests.length,ticks:tests.length*240,firstDifference:shots.bad.first,restored:shots.fixed.first===-1}));
