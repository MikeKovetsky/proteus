// SPDX-License-Identifier: Apache-2.0
// The known contract is 121 data bits followed by 31 reply edges, with
// success on pin 8. The gate cone has no puzzle-specific labels.
const WIDTH = 121, START = 4 + WIDTH, EDGES = START + 31;
const range = n => Array.from({length:n}, (_, i) => i);
function check(ok, reason) {
  if (!ok) throw new Error(reason);
}
function bytes(text) {
  return Uint8Array.from(atob(text), c => c.charCodeAt(0));
}
async function expand(text) {
  const stream = new Blob([bytes(text)]).stream().pipeThrough(new DecompressionStream('gzip'));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}
function message(trace) {
  return String.fromCharCode(...trace.slice(START).map(x => x & 255)).replace(/\0+$/, '');
}

class Circuit {
  constructor(data) {
    const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
    const words = Int16Array.from({length:data.length/2}, (_, i) => view.getInt16(i*2, true));
    this.out = words.slice(-9 * EDGES);
    this.ops = words.subarray(0, words.length - this.out.length);
    this.wires = new Uint8Array(WIDTH + 2 + this.ops.length/2);
    this.wires[1] = 1;
    this.signal = this.out[START * 9 + 8];
  }
  // One forward pass computes the complete unrolled frame, including silence.
  frame(bits) {
    check(bits.length === WIDTH, 'Invalid board size.');
    const w = this.wires, ops = this.ops;
    w.set(bits, 2);
    for (let i = 0, n = WIDTH + 2; i < ops.length; i += 2, n++) {
      const a = ops[i], b = ops[i+1];
      w[n] = (a < 0 ? 1-w[-a] : w[a]) & (b < 0 ? 1-w[-b] : w[b]);
    }
    const trace = new Array(EDGES).fill(0);
    for (let i = 0; i < this.out.length; i++) {
      const n = this.out[i];
      trace[Math.floor(i/9)] |= (n < 0 ? 1-w[-n] : w[n]) << (i%9);
    }
    return trace;
  }
  probe(packed) {
    const histogram = new Map(), samples = [];
    const count = packed.length / 16;
    let wins = 0;
    for (let k = 0; k < count; k++) {
      const board = Uint8Array.from({length:WIDTH}, (_, i) => {
        const pos = WIDTH - 1 - i;
        return (packed[k*16 + (pos>>3)] >> (pos%8)) & 1;
      });
      const trace = this.frame(board);
      const text = message(trace);
      histogram.set(text, 1 + (histogram.get(text) || 0));
      if (trace.some(n => n & 256)) wins++;
      if (k % 48 === 0 || k === count-1) samples.push({board, count:k+1, text});
    }
    return {count, wins, samples, replies:[...histogram].sort((a,b) => b[1]-a[1])};
  }
  gate(n) {
    return n >= WIDTH+2;
  }
  pair(n) {
    const i = (n-WIDTH-2)*2;
    return [this.ops[i], this.ops[i+1]];
  }
  // A true AND requires both children. When A is required, !(A & B)
  // reduces to !B. Iterate until no further split is justified.
  factors() {
    const leaves = n => this.gate(n) ? this.pair(n).flatMap(leaves) : [n];
    const must = new Set(leaves(this.signal));
    const known = n => leaves(n).every(x => must.has(x));
    for (;;) {
      let changed = false;
      for (const n of must) {
        if (!this.gate(-n)) continue;
        const [a,b] = this.pair(-n);
        if (known(-a) || known(-b)) must.delete(n);
        else if (known(a) || known(b)) {
          must.delete(n);
          for (const x of leaves(known(a) ? -b : -a)) must.add(x);
        } else continue;
        changed = true;
        break;
      }
      if (!changed) return must;
    }
  }
}

// Reduced ordered decision diagrams. Matching the canonical root catches
// e.g. an extra three-star exception invisible to all the pair probes.
class Diagrams {
  constructor(circuit) {
    this.circuit = circuit;
    this.nodes = [[-1,0,0],[-1,1,1]];
    this.unique = new Map();
    this.neg = [1,0];
    this.cache = new Map();
    this.roots = new Map([[1,1]]);
  }
  node(x, a, b) {
    if (a === b) return a;
    const key = x + 128*(a + 524288*b);
    if (this.unique.has(key)) return this.unique.get(key);
    const n = this.nodes.length;
    check(n < 500000, 'Decision diagram budget exceeded.');
    this.nodes.push([x,a,b]);
    this.unique.set(key,n);
    return n;
  }
  invert(n) {
    if (this.neg[n] !== undefined) return this.neg[n];
    const [v,a,b] = this.nodes[n];
    const other = this.node(v,this.invert(a),this.invert(b));
    this.neg[n] = other;
    this.neg[other] = n;
    return other;
  }
  join(a,b) {
    if (a === 0 || b === 1 || a === b) return a;
    if (b === 0 || a === 1) return b;
    const key = a*524288 + b;
    if (this.cache.has(key)) return this.cache.get(key);
    let [x,lo,hi] = this.nodes[a], [y,off,on] = this.nodes[b];
    if (x < y) { x=y; lo=hi=a; }
    if (x > y) off=on=b;
    const root = this.node(x, this.join(lo,off), this.join(hi,on));
    this.cache.set(key,root);
    return root;
  }
  convert(n) {
    if (n < 0) return this.invert(this.convert(-n));
    if (!this.roots.has(n)) {
      const root = this.circuit.gate(n)
        ? this.join(...this.circuit.pair(n).map(x => this.convert(x)))
        : this.node(n-2,0,1);
      this.roots.set(n, root);
    }
    return this.roots.get(n);
  }
  weight(root, positions) {
    let layer = [root];
    for (let i = positions.length-1; i >= 0; i--) {
      const next = [];
      for (const n of layer) {
        let [v,a,b] = this.nodes[n];
        if (v !== positions[i]) a=b=n;
        if (!next.length) next.push(a);
        if (next[next.length-1] !== a) return -1;
        next.push(b);
      }
      layer = next;
    }
    return layer.filter(x => x===1).length === 1 && layer.every(x => x<=1) ? layer.indexOf(1) : -1;
  }
  exclusions(root, positions, pairs) {
    let rebuilt = 1;
    for (const x of positions) for (const y of positions) {
      if (x >= y) continue;
      let n = root;
      while (n > 1) {
        const [i,a,b] = this.nodes[n];
        n = (i===x || i===y) ? b : a;
      }
      if (!n) {
        rebuilt = this.join(rebuilt, this.node(y,1,this.node(x,1,0)));
        pairs.set(x*WIDTH+y,[x,y]);
      }
    }
    check(rebuilt === root, 'A gate condition cannot be expressed as excluded pairs.');
  }
}

function discover(circuit) {
  const support = [0n, 0n, ...range(WIDTH).map(i => 1n << BigInt(i))];
  for (let i=0; i<circuit.ops.length; i+=2) {
    support.push(support[Math.abs(circuit.ops[i])] | support[Math.abs(circuit.ops[i+1])]);
  }
  const groups = new Map(), diagrams = new Diagrams(circuit);
  for (const n of circuit.factors()) {
    const key = support[Math.abs(n)];
    groups.set(key, diagrams.join(groups.get(key) ?? 1, diagrams.convert(n)));
  }
  const counts = [], pairs = new Map();
  for (const [key,root] of groups) {
    const cells = range(WIDTH).filter(i => key & (1n << BigInt(i)));
    const target = diagrams.weight(root, cells);
    if (target < 0) diagrams.exclusions(root, cells, pairs);
    else counts.push({cells,target});
  }
  // Find complete contiguous and strided partitions. Number the remaining
  // sets by their first index, just as in discovery/schedule.py.
  const sets = new Map(counts.map(g => [g.cells.join(),g]));
  let size, rows, columns;
  for (size=2; size<WIDTH; size++) {
    if (WIDTH%size) continue;
    rows = range(WIDTH/size).map(r => sets.get(range(size).map(c=>r*size+c).join()));
    columns = range(size).map(c => sets.get(range(WIDTH/size).map(r=>r*size+c).join()));
    if (rows.every(Boolean) && columns.every(Boolean)) break;
  }
  check(size < WIDTH, 'Missing row or column checks.');
  const total = sets.get(range(WIDTH).join());
  check(total && total.target === rows.reduce((n,r)=>n+r.target,0), 'Inconsistent total.');
  const other = counts.filter(g=>g!==total && !rows.includes(g) && !columns.includes(g));
  const regions = other.sort((a,b)=>a.cells[0]-b.cells[0]);
  const labels = new Array(WIDTH).fill(-1);
  regions.forEach((g,k) => g.cells.forEach(i => {
    check(labels[i] === -1, 'Overlapping regions.');
    labels[i] = k;
  }));
  check(!labels.includes(-1), 'Missing region membership.');
  return {size,rows,columns,regions,labels,pairs:[...pairs.values()],total:total.target};
}

// Enumerate solutions from the inferred constraints alone. Propagate full or
// empty sets, then branch on a cell in the smallest undecided set.
function solve(rules) {
  const links = range(WIDTH).map(()=>[]);
  for (const [a,b] of rules.pairs) { links[a].push(b); links[b].push(a); }
  const groups = [...rules.regions,...rules.rows,...rules.columns];
  const found = [];
  let visits = 0;
  function put(b,i,value) {
    b[i] = value;
    if (value) for (const j of links[i]) {
      if (b[j] === 1) return false;
      b[j] = 0;
    }
    return true;
  }
  function search(b) {
    check(++visits < 1000000, 'Solution search limit reached.');
    let next, changed;
    do {
      changed = false;
      next = -1;
      let best = Infinity;
      for (const {cells,target} of groups) {
        let left = target, free = 0, candidate;
        for (const i of cells) {
          if (b[i]===1) left--;
          if (b[i]===-1) { free++; candidate = i; }
        }
        if (left < 0 || left > free) return;
        if (!free) continue;
        if (!left || free === left) {
          for (const i of cells) if (b[i] === -1) {
            if (!put(b,i,left ? 1 : 0)) return;
          }
          changed = true;
        } else if (free < best) { best=free; next=candidate; }
      }
    } while (changed);
    if (next === -1) { found.push(Uint8Array.from(b)); return; }
    for (const v of [1,0]) {
      const trial = b.slice();
      if (put(trial,next,v)) search(trial);
      check(found.length <= 1, 'More than one winning input.');
    }
  }
  search(new Int8Array(WIDTH).fill(-1));
  check(found.length === 1, 'No winning input.');
  return {winner:found[0],visits};
}

// Preserve row and column counts by moving two stars across a rectangle.
// Keep the region counts too, and minimize the number of forbidden pairs.
function nearMiss(rules, solution) {
  const stars = range(WIDTH).filter(i=>solution[i]), n = rules.size;
  let best;
  for (const x of stars) for (const y of stars) {
    if (x>=y) continue;
    const a = x-x%n+y%n, b = y-y%n+x%n;
    if (solution[a] || solution[b]) continue;
    const board = solution.slice();
    board[x]=board[y]=0;
    board[a]=board[b]=1;
    if (!rules.regions.every(g=>g.cells.reduce((s,i)=>s+board[i],0)===g.target)) continue;
    const collisions = rules.pairs.filter(([u,v])=>board[u] && board[v]);
    if (collisions.length && (!best || collisions.length < best.collisions.length))
      best = {board,collisions,moves:[[x,a],[y,b]]};
  }
  check(best, 'No near miss found.');
  return best;
}
