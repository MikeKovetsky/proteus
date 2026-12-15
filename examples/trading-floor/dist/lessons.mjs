// SPDX-License-Identifier: Apache-2.0
// The tour sets inputs. The two chips supply the decision, the timing and the receipts.
export const scenarios = [
  {policy:'fill',   offset:0, replay:false},
  {policy:'cancel', offset:0, replay:false},
  {policy:'cancel', offset:1, replay:false},
  {policy:'cancel', offset:1, replay:true}
];

export function explainRace({match, cancel, verdict}) {
  const gap = Math.abs(match - cancel);
  if (gap === 0) return 'Both messages arrived on tick '+match+'. The tie rule favored '+
    (verdict === 'FILL' ? 'the purchase.' : 'your cancellation.');
  return 'Your cancellation came '+gap+' tick'+(gap === 1 ? '' : 's')+
    (cancel > match ? ' after the seller match.' : ' before the seller match.');
}

export function lessonResult(step, {match, cancel, decision, events, positions, verdict}) {
  const shares = positions[0];
  const title = verdict === 'FILL' ? 'You bought '+shares+' shares.' : 'You canceled in time.';
  switch (step) {
    case 1:
      return [title, 'A tick is one step of the chip’s clock. Both messages arrived on tick '+match+'. The rule says to buy on a tie. The exchange reported the purchase on tick '+decision+'.'];
    case 2:
      return [title, 'Same tie on tick '+match+'. Now the exchange cancels on a tie, so you own '+shares+' shares. What if your message arrives one tick later?'];
    case 3:
      return [title, 'The seller was ready on tick '+match+'. You canceled on tick '+cancel+', too late for the tie rule to help. What if the exchange repeats its reply?'];
    case 4: {
      const copies = events.filter(e => e.type === 'E' && e.seq === 4).length;
      return ['One trade. Three answers.', 'You bought '+shares+' shares once. The exchange sent '+copies+' copies of receipt #4. Three programs read those same replies. Only one got your balance right.'];
    }
    default: throw Error('Unknown lesson');
  }
}

// The exchange reuses the whole reply for a repeated confirmation. A cancel
// also carries a quantity, the number of shares canceled, not shares bought.
export function describeReplies(events) {
  const seen = new Set();
  return events.map(({order, seq, type, qty}) => {
    const id = order * 256 + seq;
    const copy = seen.has(id);
    seen.add(id);
    if (copy) return 'Copy of #'+seq+'. No new trade.';
    switch (type) {
      case 'A': return 'Order received for '+qty+' shares.';
      case 'E': return 'You bought '+qty+' shares.';
      case 'I': return 'Your cancellation came too late.';
      case 'C': return 'Order canceled. You bought 0 shares.';
      default: return 'Unrecognized reply.';
    }
  });
}
