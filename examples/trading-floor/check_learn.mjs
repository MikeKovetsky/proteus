// SPDX-License-Identifier: Apache-2.0
// Browser modules, with no DOM or network. The Python harness supplies only the
// teacher's straps and compares the results against independent RTL runs.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {original,settings} from './dist/original.mjs';
import {trialSummary,inferred} from './dist/readout.mjs';
import {discover,assemble} from './dist/discover.mjs';
import {prepare,learnFiles,receiver,learn,reference,program,verifyPair,tryOrder,analyze} from './dist/learning.mjs';
const net=await prepare(learnFiles.map(f=>readFileSync('dist/'+f)));
const asHex=bytes=>Buffer.from(bytes).toString('hex');
assert.throws(()=>discover(()=>42),/distinguish/);
assert.throws(()=>assemble(net.layout,[]),/Incomplete/);
const images=new Set();
for(const card of JSON.parse(readFileSync(0,'utf8'))){
  const rx=receiver(net);
  let teacher=original(net.exchange,card);
  const model=learn(teacher,rx);
  assert.equal(model.singles.length,6);
  for(const [a,pins] of model.singles.entries()){
    assert.equal(pins.length,240);
    assert.equal(analyze(pins).event,model.rows[0][a][1]);
    assert.deepEqual(model.transcript[a],[[a],[analyze(pins).event]]);
  }
  const {paths,rows}=model;
  assert.deepEqual(inferred(rows),card.clips.map((clips,i)=>({
    clips,ties:[...card.ties[i]].map(c=>c==='F'?'buy':'cancel')
  })));
  const pair=program(net,model,undefined,rx.probe);
  const refs=reference(teacher,paths);
  teacher=null;
  const tests=verifyPair(pair,rows,refs);
  assert.equal(tests.length,96);
  assert.equal(tests.filter(t=>Math.abs(t.offset)>1).length,64);
  const image=asHex(pair.image);
  assert(!images.has(image));
  images.add(image);
  const pins=refs.captures.flat().map(s=>asHex(s.pins));
  for(const [i,test] of tests.entries()){
    assert.equal(asHex(test.originalPins),pins[i]);
    assert.deepEqual(test.originalPins,test.replacementPins);
  }
  const cases=[];
  for (const order of [1,2])for(let offset=-16;offset<=16;offset++){
    const good=tryOrder(net,pair,refs,order,offset,false,false);
    const bad=tryOrder(net,pair,refs,order,offset,true,false);
    const fixed=tryOrder(net,pair,refs,order,offset,false,false);
    assert.equal(good.first,-1);
    assert.equal(bad.first,good.got.start+20);
    assert.equal(bad.before^bad.after,1);
    assert.equal(bad.got.event^good.got.event,1);
    assert.deepEqual(fixed.pins,good.pins);
    const manual=trialSummary(good,tests,'manual');
    const fault=trialSummary(bad,tests,'manual');
    const repair=trialSummary(fixed,tests,'repair');
    const canceled=offset<0 || (offset===0 && card.ties[order-1][0]==='C');
    const quantity=canceled?100:card.clips[order-1][0];
    const report=10*((quantity/10)^1);
    const arrival=offset<0?'Cancel first':offset>0?'Seller first':canceled?'Tie · cancel wins':'Tie · buy wins';
    for(const text of [manual,fault,repair]){
      assert.ok(text.attempt.includes(arrival));
      const timing=!offset?'Same tick':Math.abs(offset)+(Math.abs(offset)===1?' tick':' ticks')+(offset<0?' early':' late');
      assert.ok(text.attempt.startsWith('Order '+order+' · '+timing+' · '));
      assert.ok(!text.title.includes('96'));
    }
    assert.ok(manual.copy.includes(canceled?'before any shares were bought':quantity+' shares.'));
    assert.ok(fault.copy.includes(quantity+' shares '+(canceled?'canceled':'bought')));
    assert.ok(fault.copy.includes('>'+report+'<'));
    assert.ok(fault.copy.includes('row '+bad.row+' ')&&fault.copy.includes('>'+bad.first+'<'));
    if(report>100)assert.ok(fault.copy.includes('more than the entire order'));
    if(report===0)assert.ok(fault.copy.includes('zero-share'));
    assert.ok(repair.title.includes('match again'));
    assert.equal(manual.copy,repair.copy);
    if(order===1&&offset===5){
      const suite=trialSummary(good,tests,'suite');
      assert.ok(suite.title.includes('96 recorded tests'));
      assert.ok(suite.copy.includes('once per learned rule'));
      const keys=tests.map(t=>[t.q,t.order,Math.sign(t.offset)].join('/'));
      assert.equal(new Set(keys).size,rows.length*6);
      assert.ok(suite.copy.includes('four signals')&&suite.copy.includes('240 ticks per test'));
    }
    cases.push([order,offset,bad.row,asHex(good.pins),asHex(bad.pins)]);
  }
  const unstable=refs.custom[0][0].slice();
  unstable[analyze(unstable).start+8]^=128;
  assert.throws(()=>analyze(unstable),/Unstable/);
  assert.throws(()=>tryOrder(net,pair,refs,2,17,false));
  assert.throws(()=>tryOrder(net,pair,refs,0,0,false));
  console.log(JSON.stringify({model,image,pins,tests,cases}));
}
for(let i=0;i<100;i++){
  const {clips,ties}=settings(true);
  assert(clips.every(group=>group.every(v=>v>=10&&v%10===0)&&group.reduce((a,b)=>a+b,0)===100));
  assert(ties.every(s=>/^[FC]{3}$/.test(s)));
}
