# Decisions

## How I bounded the loop

`MAX_STEPS = 5` is a hard cap enforced inside `execute_run()`, checked before each step starts:
if the next step index would be `>= MAX_STEPS`, execution stops immediately, the run's status is
set to `max_steps_exceeded`, and the step that would have exceeded the cap is never started (no
silent truncation, no infinite loop). The plan builder derives step count from the goal — one
search step per comma-separated subgoal — so a goal can legitimately need more steps than the cap
allows, which is what makes the cap reachable and testable rather than theoretical.

The cap is enforced *live*, during execution, rather than by rejecting the request upfront based
on a precomputed plan length. This mirrors how a real agent works: it doesn't know its full step
count in advance, it decides the next step as it goes, so the guard has to live at "am I about to
take one step too many," not "does my plan look too long before I start." This is also the
trade-off I'm least sure about — see below.

## How I handled the mid-run failure

A step can fail partway (simulated via a goal containing `fail-on-step-N`). When it does:

- **State**: the run's status becomes `failed`. Steps before the failure keep `status: completed`;
  the failing step is marked `status: failed` with an explanatory result. The run does not
  continue past the failure.
- **Credits**: credits already spent on the steps that completed before the failure are kept, not
  refunded. Those tool calls genuinely ran — in a real system they'd have genuinely cost API usage
  or compute — so refunding them would mean the accounting lies about what actually happened.
  I considered a partial-refund model instead, but it needs its own rules for what counts as
  "wasted" work, which adds complexity for a benefit I don't think a candidate/demo system needs.
  Keeping spent credits is the simpler, more honest default.
- **Retry**: a failed run is terminal — there is no resume-from-step-N. To retry, the client
  submits a brand-new `POST /runs` with a new `Idempotency-Key`. This is deliberately a fresh
  attempt, not a continuation, which keeps the state machine simple (a run is either still going
  or it's done, one way or another) and matches how the task frames retries — the "same request
  twice" case is about not double-running, not about resuming a broken one.

## How I counted credits precisely

Each completed step costs a fixed `STEP_COST = 10` credits. `credits_spent` on a run is a plain
Python `int`, incremented by `STEP_COST` only at the moment a step's status flips to `completed`
— never before, so a step that fails or never starts (because the cap or a failure stopped
execution) never contributes credits. No floating point appears anywhere in the credit math, so
there's no drift to reason about — it's just integer addition, and integer addition doesn't lose
precision.

Idempotent retries (same `Idempotency-Key`) return the original run's record as-is without
touching credits at all — a duplicate request never adds to `credits_spent`, regardless of
whether the underlying run has finished, is still running, or already failed.

## The trade-off I'm least sure about

Enforcing the step cap live (checking before each step) instead of rejecting the request upfront
if the anticipated plan is already too long. Live enforcement is more realistic for how an agent
actually operates and it's what lets partial credit for genuinely-completed work stand — but it
means a client can submit a goal that's guaranteed to hit the cap and still pay for the steps that
ran before it did, with no early warning. An upfront length check would fail faster and cheaper
for the caller, at the cost of requiring the system to know (or bound) the full plan before
committing to it, which doesn't generalize as well to a real agent whose step count isn't known in
advance.
