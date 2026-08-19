# Decisions

## How I bounded the loop

`MAX_STEPS = 5`, enforced live in `execute_run()`: before each step, if the next index would
exceed the cap, execution stops immediately, status becomes `max_steps_exceeded`, and that step
never runs — no silent truncation, no infinite loop. Plan length is derived from the goal, so a
goal can genuinely exceed the cap. Enforced live, not upfront, because a real agent doesn't know
its full step count in advance.

## How I handled the mid-run failure

When a step fails, status becomes `failed`, prior steps stay `completed`, the failing step is
marked `failed`, and execution stops — this also catches genuinely unexpected tool errors, not
just the scripted `fail-on-step-N` case. Credits already spent are kept, not refunded: that work
genuinely happened, and refunding would misrepresent it. Partial refunds were considered and
rejected — more complexity for little benefit. A failed run is terminal; retrying means a fresh
`POST /runs` with a new `Idempotency-Key`, not a resume.

## How I counted credits precisely

`STEP_COST = 10` credits per completed step, added to `credits_spent` (a plain `int`) only on
completion — no floats anywhere, so no drift. Idempotent retries return the original run
untouched; a duplicate never adds credits, regardless of run state.

## The trade-off I'm least sure about

Enforcing the cap live instead of rejecting the request upfront. Live enforcement mirrors real
agent behavior and preserves credit for completed work, but a client can submit a goal guaranteed
to hit the cap and still pay for the steps that ran first, with no early warning. An upfront check
would fail faster and cheaper, at the cost of needing the full plan known before committing —
which doesn't generalize to an agent whose step count isn't known ahead of time.
