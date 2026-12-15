// SPDX-License-Identifier: Apache-2.0
// Fill data fields in a pre-linked four-machine program. No board enters
// this assembler. The delay machine already has fixed neighbour checks.
function assemble(program, rules, replies) {
  const image = bytes(program.skeleton), view = new DataView(image.buffer);
  const {size,labels,regions} = rules;
  check(size===11 && regions.length===11 && rules.rows.length===11, 'Unsupported counter layout.');
  const denied = new Set(rules.pairs.map(([a,b])=>a*WIDTH+b));
  for (let a=0; a<WIDTH; a++) for (let b=a+1; b<WIDTH; b++) {
    const nearby = Math.abs(a%size-b%size)<=1 && Math.floor(b/size)-Math.floor(a/size)<=1;
    check(denied.has(a*WIDTH+b)===nearby, 'The spacing checks do not fit this program.');
  }
  function target(groups) {
    const t = groups[0].target;
    check(t<=3 && groups.every(g=>g.target===t), 'Nonuniform or unsupported count.');
    return t;
  }
  const bankB = row => 67 + 8*row + 4;
  for (const row of program.rowCounts) image[bankB(row)+1] |= target(rules.rows)<<4;
  for (const [pos,groups] of [[13,rules.columns],[29,regions]]) {
    const t = target(groups);
    view.setUint32(pos,groups.reduce((word,_,i)=>word | (t<<(i*2)),0),true);
  }
  let cursor = 0;
  labels.forEach((group,i) => {
    const address = program.regionRows[i];
    image[bankB(address)+1] |= (group+regions.length-cursor)%regions.length;
    cursor = (group+1)%regions.length;
  });
  for (const [key,rows] of Object.entries(program.slots)) {
    const reply = replies[key].slice(START);
    while (reply.length>1 && reply.at(-1)===reply.at(-2)) reply.pop();
    check(reply.length===rows.length, 'Unexpected response length.');
    rows.forEach((row,i) => {
      const n = reply[i];
      check(!(n & 128), 'Unexpected eighth data bit.');
      image[bankB(row)] = (n & 127) | (n>>8)<<7;
    });
  }
  return image;
}

// Matches bench.cpp. The SRAMs contain the whole program before the first
// board. The adapter only shifts data. It knows nothing about the puzzle.
function runFrame(chip, board) {
  let shift = 0;
  const trace = [];
  function half(pins) {
    for (let i=0; i<300; i++) {
      const prev = chip.levels, levels = chip.clock(pins);
      check((chip.host & 192)===64 && chip.oe===240, 'Proteus stopped or changed pin direction.');
      if (!(pins & 8)) shift = 0;
      else if (!(prev & 32) && (levels & 32)) {
        check(!((prev ^ levels) & 16), 'Unstable serial output.');
        shift = ((shift<<1) & 255) | ((levels>>4)&1);
      }
    }
  }
  for (let t=0; t<EDGES; t++) {
    let pins = t<3 ? 0 : 8;
    if (t>=4 && t<START) pins |= 4 | board[t-4];
    half(pins);
    trace.push((shift & 127) | ((shift & 128)<<1));
    half(pins | 2);
  }
  return trace;
}

async function digest(image) {
  const hash = await crypto.subtle.digest('SHA-256',image);
  return [...new Uint8Array(hash)].map(x=>x.toString(16).padStart(2,'0')).join('');
}

async function prepare(data, send) {
  const circuit = new Circuit(await expand(data.graph));
  const probe = circuit.probe(await expand(data.queries));
  send({kind:'probed',probe});
  const rules = discover(circuit);
  const {winner,visits} = solve(rules);
  const miss = nearMiss(rules,winner);
  send({kind:'found',rules,winner,miss,visits,regionRows:data.program.regionRows});
  // Learn the bytes to serialize from representative input classes.
  const single = new Uint8Array(WIDTH);
  single[0]=1;
  const examples = {pass:winner,pair:miss.board,count:single,zeros:new Uint8Array(WIDTH),
                    ones:new Uint8Array(WIDTH).fill(1)};
  const replies = {};
  for (const [name,board] of Object.entries(examples)) replies[name]=circuit.frame(board);
  const image = assemble(data.program, rules, replies);
  const hash = await digest(image);
  check(hash===data.program.digest, 'The assembled program differs from the verified image.');
  const module = await WebAssembly.compile(await expand(data.wasm));
  const chip = new Chip({module, ports:data.ports});
  const words = new DataView(image.buffer);
  const rows = words.getUint16(65,true);
  chip.load(image,0,n=>{
    if (n>=67 && (n-67)%512===0) send({kind:'loading',written:(n-67)/8});
  });
  chip.ui = 32;
  for (let row=0; row<rows; row++) for (let bank=0; bank<2; bank++)
    check(chip.sram[bank*512+row]===words.getUint32(67+8*row+bank*4,true),
          'Program memory verification failed.');
  send({kind:'loaded',rows,hash});
  function trial(board, damage) {
    check(board.length===WIDTH && board.every(bit=>bit===0 || bit===1),'Invalid input.');
    const source = circuit.frame(board);
    // Only select the fault site from the reference. In a normal trial
    // no part of the reference output is passed to the Proteus simulation.
    let fault = null;
    if (damage) {
      const key = Object.keys(replies).find(k=>source.every((value,i)=>replies[k][i]===value));
      check(key,'No matching serializer row.');
      const row = data.program.slots[key][key==='pair'?3:0];
      const before = chip.sram[512+row];
      const mask = key==='pair'?2:1;
      fault = {row,before,after:before^mask,mask};
      chip.sram[512+row] = fault.after;
    }
    let copy;
    try { copy = runFrame(chip,board); }
    finally { if (fault) chip.sram[512+fault.row] = fault.before; }
    const first = source.findIndex((n,i)=>n!==copy[i]);
    return {source,copy,first,original:message(source),proteus:message(copy),fault};
  }
  return {trial,image,rules,winner,miss,probe,visits,circuit};
}

// Rendering and simulation have separate event loops. The page checks the
// request ID before displaying a result, including after rapid edits.
let ready;
self.onmessage = async ({data}) => {
  try {
    if (data.kind==='init') {
      ready = prepare(data.payload,x=>self.postMessage(x));
      await ready;
    } else if (data.kind==='trial') {
      const lab = await ready;
      self.postMessage({kind:'result',id:data.id,...lab.trial(data.board,data.damage)});
    }
  } catch (error) {
    self.postMessage({kind:'error',reason:error.message});
  }
};
