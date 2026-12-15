
// Added to the demo engine in the single-file player. Use the same four
// machines and expose a sample at every latch to the WebGL mesh.
let experiment, outputs, trace, tick;
const originalClock=Chip.prototype.clock;
Chip.prototype.clock=function(pins) {
  const v=originalClock.call(this,pins);
  if (trace && (++tick%600===300)) {
    const at=Math.floor(tick/600)*(outputs.length+4096);
    for(let j=0;j<outputs.length;j++)trace[at+j]=this.w[outputs[j]];
    trace.set(new Uint8Array(this.sram.buffer),at+outputs.length);
  }
  return v;
};
self.onmessage=async({data})=>{
  try {
    if(data.payload){
      outputs=data.outputs;
      experiment=prepare(data.payload,()=>{});
    }
    const model=await experiment;
    tick=0;
    trace=new Uint8Array((outputs.length+4096)*156);
    const result=model.trial(data.board,data.damage);
    check(tick===93600,'Incomplete frame.');
    self.postMessage({id:data.id,result,frames:trace},[trace.buffer]);
    trace=null;
  } catch(error){self.postMessage({error:error.message});}
};
