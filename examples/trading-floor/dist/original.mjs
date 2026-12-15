// SPDX-License-Identifier: Apache-2.0
// Driver for the separately synthesized SystemVerilog exchange. This module
// sets its input pins. No copy of the venue's transition logic lives here.
export function settings(shuffle=false) {
  if(!shuffle) return {clips:[[40,40,20],[30,50,20]],ties:['FCF','CFC']};
  const pick = n => Math.floor(Math.random()*n);
  function partition(){
    let a=pick(9)+1,b=pick(8)+1;
    if(b>=a) b++;
    if(b<a) [a,b]=[b,a];
    return [10*a,10*(b-a),10*(10-b)];
  }
  const policy=()=>Array.from({length:3},()=>pick(2)?'F':'C').join('');
  return {clips:[partition(),partition()],ties:[policy(),policy()]};
}

export function original(module,{clips,ties}) {
  const vm=new WebAssembly.Instance(module).exports;
  const w=new Uint8Array(vm.memory.buffer);
  w[1]=1;
  clips.flat().forEach((qty,i)=>{
    for(let b=0;b<4;b++) w[4+i*4+b]=(qty/10>>b)&1;
    w[28+i]=+(ties[i>=3?1:0][i%3]==='F');
  });
  function clock(){
    vm.comb(); vm.rise(); vm.riseCommit(); vm.comb();
  }
  for(let i=0;i<4;i++) clock();
  w[3]=1;clock();
  function command(id){
    if(!w[39]||w[40]||!w[41])throw Error('Original exchange is busy.');
    w[34]=id&1;w[35]=(id>>1)&1;w[36]=1;clock();w[36]=0;
  }
  const reset=()=>command(0);
  function run(order,offset) {
    if((order!==1&&order!==2)||!Number.isInteger(offset)||Math.abs(offset)>16)
      throw Error('Invalid order or arrival time.');
    command(order);
    // Age 0 is the first high ARMED sample. P0/P1 are the two requests,
    // P2/P7 are the exchange's observable outputs, as in the replacement.
    const pins=new Uint8Array(240);
    let start=-1;
    for(let t=0;t<pins.length;t++){
      w[37]=+(t>=32);w[38]=+(t>=32+offset);
      pins[t]=w[37]|(w[38]<<1)|(w[40]<<2)|(w[41]<<7);
      if(start<0 && !w[41]) start=t;
      clock();
    }
    w[37]=w[38]=0;
    for(let i=0;i<4;i++)clock();
    if(start<0 || start+200>pins.length || !w[39])throw Error('Incomplete original reply.');
    return pins;
  }
  return {reset,run};
}
