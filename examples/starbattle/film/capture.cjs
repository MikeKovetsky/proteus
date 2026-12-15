// SPDX-License-Identifier: Apache-2.0
// Sample the actual browser experiment at each puzzle latch and during load.
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const {gzipSync}=require('node:zlib');
const at=name=>path.resolve(__dirname,name);
const html=fs.readFileSync(at('../demo/index.html'),'utf8');
const tag=id=>html.split('id="'+id+'">')[1].split('</script>')[0];
const {Chip,prepare}=new Function('self',tag('worker')+'\nreturn {Chip,prepare};')({});
const payload=JSON.parse(tag('parts'));
const work=process.argv[2];
if(!work) throw Error('Choose an output directory.');
async function main(){
  const {parseCircuit}=await import('../../trading-floor/dist/engine.mjs');
  const net=parseCircuit(fs.readFileSync(at('../../trading-floor/dist/circuit.bin')));
  assert.equal(net.count,8425);
  assert.deepEqual([...net.ports],payload.ports);
  const frames=[],shots={count:net.count,gateCount:net.gateCount,outputs:[...net.outputs],activity:{},tests:{},slots:[]};
  function sample(chip){
    const buf=Buffer.alloc(net.count+4096);
    for(let i=0;i<net.count;i++)buf[i]=chip.w[net.outputs[i]];
    chip.sram.forEach((n,i)=>buf.writeUInt32LE(n,net.count+i*4));
    frames.push(buf);
  }
  const load=Chip.prototype.load;
  Chip.prototype.load=function(image,idle,callback){
    load.call(this,image,idle,n=>{
      if(n===1||n===image.length||(n>=67&&(n-67)%64===0))sample(this);
      callback(n);
    });
    sample(this);
  };
  const lab=await prepare(payload,()=>{});
  shots.activity.load=[0,frames.length];
  const {circuit,rules,probe,winner,miss}=lab;
  assert.equal(probe.count,2212); assert.equal(probe.wins,0);
  assert.deepEqual(probe.replies,[['TRY AGAIN',2210],['EMPTY SKY',1],['BIG BANG',1]]);
  assert.equal(rules.pairs.length,420);
  assert.equal(rules.total,22);
  assert.equal(miss.collisions.length,1);
  assert.equal(miss.moves.length,2);
  Object.assign(shots,{winner:[...winner],hint:[...miss.board],moves:miss.moves,
    collision:miss.collisions[0],regions:rules.labels,groups:rules.regions.map(g=>g.cells),
    samples:probe.samples.map(o=>({...o,board:[...o.board]})),replies:probe.replies,
    rows:(lab.image.length-67)/8,program:payload.program.digest});
  const seed=probe.samples.find(o=>o.board.reduce((a,b)=>a+b)===22);
  shots.example=seed ? [...seed.board]:[...winner];
  if(!seed) {
    const i=shots.example.indexOf(1),j=shots.example.indexOf(0);
    shots.example[i]=0;shots.example[j]=1;
  }
  function cone(n,depth) {
    return [n,...(depth && circuit.gate(Math.abs(n))?
      circuit.pair(Math.abs(n)).map(k=>cone(k,depth-1)):[])];
  }
  shots.fanIn=cone(circuit.signal,5);
  const clock=Chip.prototype.clock;
  let ticks=0;
  Chip.prototype.clock=function(pins) {
    const val=clock.call(this,pins);
    if(++ticks%600===300) sample(this);
    return val;
  };
  for(const [key,board] of [['example',Uint8Array.from(shots.example)],['win',winner],
                            ['hint',miss.board],['fault',miss.board],['repair',miss.board]]){
    const start=frames.length;
    ticks=0;
    const result=lab.trial(board,key==='fault');
    assert.equal(ticks,93600);
    assert.equal(frames.length-start,156);
    assert.equal(result.first,key==='fault'?128:-1);
    shots.activity[key]=[start,156];
    shots.tests[key]=result;
  }
  const {example,win,hint,fault,repair}=shots.tests;
  assert.equal(example.original,'TRY AGAIN');
  assert.equal(win.proteus,'(* TWO STARS *)');
  assert.equal(hint.proteus,'TWO"NOT TOUCH');
  assert.equal(fault.proteus,'TWO NOT TOUCH');
  assert.deepEqual(hint,repair);
  const {row,before,after}=fault.fault;
  assert.equal(row,353);
  assert.equal(before^after,2);
  shots.slots=[row];
  for(const key of ['hint','fault','repair']){
    const [index]=shots.activity[key];
    assert.equal(frames[index+128].readUInt32LE(net.count+4*(512+row)),key==='fault'?after:before);
  }
  fs.mkdirSync(work,{recursive:true});
  fs.writeFileSync(path.join(work,'activity.gz'),gzipSync(Buffer.concat(frames),{level:9}));
  fs.writeFileSync(path.join(work,'shots.json'),JSON.stringify(shots));
  console.log('Checked',frames.length,'snapshots,',Object.keys(shots.tests).length*156,'edges',
              'and both SRAMs. Changed row',row,'in bank B.');
}
main().catch(e=>{console.error(e);process.exitCode=1;});
