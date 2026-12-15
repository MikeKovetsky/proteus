// SPDX-License-Identifier: Apache-2.0
import {learnFiles,prepare,receiver,learn,reference,program,verifyPair,tryOrder,sample} from './learning.mjs';
import {original,settings} from './original.mjs';

let net,teacher,rx,model,pair,references;
const post=(type,data={})=>self.postMessage({type,...data});
function snapshot(chip,line=0){
  return {...sample(net,chip),line};
}
async function boot(shuffle){
  net=await prepare(await Promise.all(learnFiles.map(async file=>{
    const response=await fetch(new URL(file,import.meta.url));
    if(!response.ok)throw Error('Unable to load '+file);
    return new Uint8Array(await response.arrayBuffer());
  })));
  teacher=original(net.exchange,settings(shuffle));
  rx=receiver(net,data=>post('sample',data));
  const {kinds,outputs,count,gateCount}=net;
  post('ready',{shuffle,circuit:{kinds,outputs,count,gateCount},...snapshot(rx.probe)});
}

function run({order,offset,damaged}){
  const result=tryOrder(net,pair,references,order,offset,damaged);
  self.postMessage({type:'race',result},[result.frames.buffer,result.pins.buffer]);
}

self.onmessage=async ({data})=>{
  try {
    switch(data.type){
      case 'start': await boot(data.shuffle);break;
      case 'probe':
        model=learn(teacher,rx,state=>post('state',state));
        post('learned',{model});
        break;
      case 'program':
        // Reload the receiver itself through its programming port. The learner
        // has finished before any of the comparison captures are collected.
        pair=program(net,model,(count,chip)=>post('write',{count,total:net.layout.rows,...snapshot(chip)}),rx.probe);
        post('programmed',{rows:net.layout.rows,image:pair.image,slots:net.layout.slots,...snapshot(pair.venue)});
        break;
      case 'swap': {
        references=reference(teacher,model.paths);
        teacher=null;
        rx=null;
        post('unplugged',{sender:snapshot(pair.sender)});
        const tests=verifyPair(pair,model.rows,references,count=>post('checked',{count}));
        post('verified',{tests});
        run({order:1,offset:5,damaged:false});
        break;
      }
      case 'race': run(data);break;
      default: throw Error('Unknown operation.');
    }
  }catch(e){
    post('error',{message:e.message});
  }
};
