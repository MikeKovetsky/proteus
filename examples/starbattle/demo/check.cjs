// SPDX-License-Identifier: Apache-2.0
// Exercise exactly the worker and data from our own bundled HTML in Node 22+.
const {readFileSync} = require('node:fs');
const assert = require('node:assert/strict');
const html = readFileSync(process.argv[2],'utf8');
const script = id => html.split('id="'+id+'">')[1].split('</script>')[0];
const data = JSON.parse(script('parts'));
const prepare = new Function('self', script('worker') + '\nreturn prepare;')({});
async function main() {
  const events = [];
  const lab = await prepare(data,x=>events.push(x));
  assert.deepEqual(lab.probe.replies,[['TRY AGAIN',2210],['EMPTY SKY',1],['BIG BANG',1]]);
  assert.equal(lab.probe.wins,0);
  assert.equal(lab.rules.regions.length,11);
  assert.equal(lab.rules.pairs.length,420);
  assert.equal(lab.rules.total,22);
  assert.equal(events.at(-1).rows,427);
  assert.equal(lab.miss.collisions.length,1);
  const custom = lab.winner.slice();
  custom[0]^=1;
  const boards=[lab.winner,lab.miss.board,new Uint8Array(121),new Uint8Array(121).fill(1),custom];
  // Select fresh cases after the browser image is frozen.
  const more=JSON.parse(readFileSync(0,'utf8'));
  const results=[];
  for (const [i,board] of [...boards,...more.map(b=>Uint8Array.from(b, Number))].entries()) {
    const ok=lab.trial(board,false);
    assert.equal(ok.first,-1);
    assert.deepEqual(ok.copy,ok.source);
    assert.equal(ok.source.length,156);
    assert.equal(!!(ok.source[125]&256),i===0);
    const record={board:board.join(''),words:ok.copy};
    if (i<boards.length) {
      const bad=lab.trial(board,true), again=lab.trial(board,false);
      assert.equal(bad.first, i===1?128:125);
      assert.equal(bad.copy.filter((n,k)=>n!==ok.source[k]).length,1);
      assert.equal(bad.copy[bad.first]^ok.source[bad.first],bad.fault.mask);
      assert.deepEqual(bad.source,ok.source);
      assert.deepEqual(again,ok);
      if (i===1) {
        assert.equal(bad.original,'TWO"NOT TOUCH');
        assert.equal(bad.proteus,'TWO NOT TOUCH');
        assert.equal(bad.fault.row,353);
      }
      record.fault=bad.fault;
      record.damagedWords=bad.copy;
    }
    results.push(record);
  }
  assert.equal(new Set(results.map(r=>String(r.words))).size,5);
  console.log(JSON.stringify({results,image:Buffer.from(lab.image).toString('base64')}));
}
main().catch(error=>{console.error(error);process.exitCode=1;});
