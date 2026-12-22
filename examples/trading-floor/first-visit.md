# Can a new visitor explain the race?

This document records usability walkthroughs for our browser demos and
provides a repeatable script for future human testing. For each new version,
bring in a fresh visitor on a clean browser tab at the public root URL,
sharing only the link and the script below, never the observer notes, source
code, previous reactions, or project guide.

## Visitor script

Look at the page before you click. What do you think this is? What can you
do here? What would you try first?

Go through the main experience. Choose one change yourself. Say what you
expect to happen before you make that change, then try it.

How would you explain what just happened to a friend? What was the point?
Where did you hesitate or change your mind? What would have helped? Mention
anything you only understood after opening help.

## Observer notes

Watch for five concrete questions:

* Before clicking, did they recognize their goal and the first action, or
  think they had to react quickly or spend money?
* Could they explain who sends each message and who acts on it?
* Could they explain why identical timing can yield two outcomes, and
  correctly predict a change of their own?
* Did they distinguish the number of actual trades from the number of
  retransmitted confirmations, and state how many shares they actually own?
* What could they tell you about the purpose of the chips?

Log anything skipped as unobserved, keep spontaneous explanations separate
from facts read in help, and never treat clicking through the tour as proof
of understanding. Prioritize UI changes around repeated misunderstandings
and wrong predictions while keeping the script unchanged across versions.

## Changes tested on 13 December 2026

These four first-visit trials used GPT-6 Luna at low reasoning effort, each
in a fresh scratch directory with only the public URL, neutral task, and
browser instructions (no repository docs or earlier notes). These runs
surface confusing wording, though they do not measure how human visitors
understand the page.

### Version 3, laptop

The visitor followed the tied fill and shifted the cancellation one tick
earlier to get zero shares, but mistook the chip names for dashboard labels
until opening help. Because they exited the guide after the first race, the
repeated-receipt step was unobserved, and they re-ran the race unsure
whether their edit had already taken effect.

In response, Version 4 labeled both chips directly in the 3D scene, stated
that two copies of one design run different programs, named the four-step
demo, displayed the tick gap in results, explained that free controls apply
immediately, and relabeled playback as **Watch in slow motion**.

### Second laptop visit, previous page still visible

This visitor described both chip roles, both tie outcomes, and the repeated
receipt, then moved the cancel from one tick late to a tie under cancel
priority and verified the zero position. The trace's technical byte labels
were hard to follow. Because browser logs still showed old button text, this
counts as another baseline visit (and initial URL-based guesses from the
first two visitors were excluded).

Version 5 added plain-English translations of exchange replies alongside the
four-byte technical view, labeled the fields, and interpreted a live receipt
on every run. For the remaining visits we checked the published version and
asked for a visible heading with the first impression.

### Version 5, laptop

Before clicking, this visitor recognized the race between the seller's
message and the cancel. They predicted that flipping the tie rule would stop
the fill (a choice offered by the guide), and understood that duplicate
confirmations made the three clients disagree. They still opened help for
chip roles, the clock unit, and how the two programs relate, and asked for
clearer labels showing all three numbers read the same receipts.

Version 6 tied the scene colors to the role names in the opening paragraph,
showed each role's program name, defined a tick on the first result, and
clarified what the three accounting programs report.

### Version 6, phone layout

At 390 × 844, the visitor understood the cancellation race before clicking,
jumped into free controls after the first tie, predicted and verified that
delaying the cancel by one tick let the seller win, and read arrival versus
decision times straight from the trace without opening help. They expected
to tweak timing during the tour, wanted controls easier to spot, and did not
report reaching the repeated-receipt step (so their understanding of it
remains unobserved).

Version 7 emphasized **Try the controls** and added **Resume demo** when
exiting steps one through three so visitors can restore a step's original
settings and result. We verified that return flow in a browser, though it
has not yet had another independent walkthrough.

### What remains unknown

All four trials used one model without randomizing revisions or viewports,
so a report from one version cannot prove that a change improved
understanding on another. In live human testing, watch whether someone who
explores the controls early returns to the tour and explains the 100, 0, and
200 share counts unprompted.

## Project-informed reviews of Learn & Replace

On 13 December 2026 we ran a separate set of reviews using GPT-6 Luna at low
reasoning effort *with* the Proteus project guide, asking whether an
informed reader can explain Learn & Replace accurately using the screens as
evidence. Because prior context can fill in gaps, keep these findings
strictly separate from the first visits above.

### Exercise

Assign each reviewer a role (such as chip designer, trading engineer, or
project supporter), have them pick a sentence on the landing screen, walk
through the demo, predict and test one change, and explain what happened
before opening help. Log what came from the UI versus memory versus the
evidence panel, and check every claim against the live simulation: who
learned the rules, which chip switched roles, which chip drove test signals,
where reference replies came from, how the automated suite differs from a
manual trial, and whether a corrupted quantity is recognized as a fictional
trade report.

### Version 8

* The laptop reviewer tried cancellations five and six ticks late (both
  returning 40), flipped row 201 to see 50, restored it to 40, and asked to
  surface the test limits and the browser's role on the main screen.
* The phone reviewer navigated from Race into Learn & Replace at 390 × 844,
  correctly predicted that shifting a late cancel from five ticks to four
  still filled 40 shares, and asked for a sharper separation between Race's
  single order and the two-buyer lab.
* One session could not open a browser. A fresh reviewer used ordered
  screenshots of a random run at 1024 × 768; they predicted the discrepancy
  and spotted the 10-to-0 change at tick 59, but misassigned the copy role
  to the second Proteus (in reality, the first blue chip becomes the copy
  while the second drives test inputs).

Version 9 kept the blue chip's identity visible across the swap, named the
new orange chip as the sender, labeled the original's reply as a recording,
explained what the 96 tests cover, made manual control edits run a single
trial on a fresh 100-share order, and flagged impossible faulted quantities
such as canceling 110 shares on a 100-share order.

### Version 9

A fresh hardware reviewer correctly identified the blue copy and orange
sender, scoped the result to simulation, and traced the 40-to-50 mismatch to
tick 59. A fresh phone reviewer also got both roles right and separated the
manual trial from the 96-test suite.

However, the phone report claimed an early cancel bought 30 shares on order
2. Checking the captured screen text showed two presses had only moved the
cancel from five ticks late to four and then three ticks late (still labeled
**Seller first**), so the 30-share fill was right for that setting and an
early cancel was never actually tested. That reviewer also asked how the 96
tests map to the 96 rules.

A random-exchange report was incomplete and excluded from the teach-back
check; it also conflated saving evidence with repairing a fault, so we
re-tested downloading evidence on a faulted run and confirmed the mismatch
stayed intact.

### Version 10

Version 10 clarified that the sender checks each learned rule once and added
explicit **1 tick early**, **Tie**, and **1 tick late** presets relative to
the seller alongside − and + step buttons. On the default exchange at 390 ×
844, Codex verified all six order/timing combinations on fresh orders, with
recordings and copies both reporting these first replies:

| Order | 1 tick early | Tie | 1 tick late |
|---|---|---|---|
| 1 | Canceled 100 | Bought 40 | Bought 40 |
| 2 | Canceled 100 | Canceled 100 | Bought 30 |

On order 2 one tick early, flipping one bit in row 18 caused the blue chip
to report 110 shares canceled (first diverging at tick 58); saving evidence
preserved the fault, and restoring the bit returned to 100 (random exchanges
can produce different clip sizes and tie outcomes).

A fresh informed phone review reached **1 tick early** on order 2 and
identified both chips, though its summary conflated separate runs: logs
showed they switched to **1 tick late** before flipping the bit (shifting
30 to 20 at tick 59), then clicked **New rules** where order 2's first fill
became 40 on a new exchange. The summary also described the two counts of 96
as coincidental rather than noting that the suite tests every learned
state-input pair once.

### Version 11

Because reading immediately after changing a control could briefly show the
stale result while the worker ran, Version 11 now hides the old answer and
marks the trial pending, displaying the active rule set (example or random),
order, timing, and arrival order on every result. Codex verified both timing
directions plus a burst of 66 control inputs ending on order 2, one tick
early, where both replies showed 100 shares canceled.

### Reading these observations

Treat these small, project-informed model reviews as bug-finding exercises
that expose concrete misreadings and give reproducible steps. They cannot
estimate how many first-time human visitors will understand the demo. For a
real human test, use the neutral script at the top, ask them to point to
which chip answers after the swap, ask them to make the cancel arrive one
tick before the seller, and record both the setting they actually reach and
how they explain it.
