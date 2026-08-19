# AI context summary

Objective record of what was built with AI assistance across phases, the decisions to be able to
explain unprompted, and code worth reading closely before recording rather than taking on faith.
This is not the AI note for the submission — that's written separately, by the human, based on
what actually happened while working.

## What was built, by phase

**Phase 1 (happy path):**
- `backend/main.py`: FastAPI app, in-memory `RUNS` dict, `POST /runs` (starts a run as a
  background task against a mocked tool), `GET /runs/{id}` (poll for status), serves
  `frontend/index.html` at `/`.
- `frontend/index.html`: single-file vanilla JS UI — goal form, polls every 700ms, renders steps
  as they complete and the final output.
- Mocked tool (`mock_web_search`) and a plan builder (`build_plan`) producing canned per-step
  results. No real model or API calls anywhere.

**Phase 2 (loop bounding, idempotency, credit accounting):**
- `MAX_STEPS = 5` hard cap, enforced live in `execute_run()`.
- `build_plan()` changed to derive step count from the goal (one search step per comma-separated
  subgoal) so a goal can actually exceed the cap — this is what makes the cap testable.
- `Idempotency-Key` request header, mapped to run id in `IDEMPOTENCY_KEYS`.
- `STEP_COST = 10` (int), `credits_spent` (int) on each run, incremented only on step completion.
- `fail-on-step-N` goal convention to force a mid-run failure for testing.
- Frontend: color-coded terminal states (`completed`/`failed`/`max_steps_exceeded`), a
  persistent credits-spent line.

**Phase 3 (this round):** `decisions.md`, `demo.md`, this file. No code changes.

## Decisions you should be able to explain unprompted

1. **Idempotency mechanism.** An `Idempotency-Key` request header (not a body field — chosen to
   match the conventional REST idiom, e.g. Stripe's API, and to keep the request body about the
   run's content only). `IDEMPOTENCY_KEYS: dict[str, str]` maps key → run id. On `POST /runs`, if
   the key was seen before, the handler returns the existing run's current record immediately —
   whatever state it's in, finished or not — without creating a new run or touching credits. It's
   opt-in: no header means no dedup, every request creates a new run.

2. **Why credits aren't refunded on failure or cap.** Completed steps genuinely ran — in a real
   system they'd have genuinely cost API usage or compute — so refunding them would make the
   accounting misrepresent what actually happened. This was a deliberate choice over a
   partial-refund model, which would need its own rules for what counts as "wasted" work.

3. **Why the cap is enforced live, not rejected upfront.** `execute_run()` checks before each step
   whether the next index would exceed `MAX_STEPS`; it doesn't reject the request based on a
   precomputed plan length before starting. This mirrors how a real agent decides its next step at
   runtime rather than knowing its full plan in advance. This is the trade-off flagged as least
   certain — see `decisions.md` for the alternative and its cost.

4. **Retry means a new run, not a resume.** A `failed` or `max_steps_exceeded` run is terminal.
   Retrying means a fresh `POST /runs` with a new `Idempotency-Key`, not resume-from-step-N logic.

## Code worth reading closely before recording, not just taking on faith

- **`create_run()` in `backend/main.py`** — the idempotency check-then-write has no `await`
  between reading `IDEMPOTENCY_KEYS` and writing to it, which is what makes it safe without a
  lock: Python's asyncio event loop is single-threaded and cooperative, so nothing else can run
  between those two lines. This only holds because the code stays that way — if an `await` were
  ever inserted between the check and the write (e.g. some async validation step), the atomicity
  argument breaks and a race becomes possible. Worth understanding this well enough to defend it
  if asked "what if two identical requests arrive at the exact same instant."
- **This in-memory design does not survive multiple processes.** If this were ever run behind
  multiple Uvicorn workers or multiple server instances, `RUNS` and `IDEMPOTENCY_KEYS` would not
  be shared between them, and both idempotency and credit accounting would silently break (each
  process would have its own view of the world). Fine for this take-home's single-process scope,
  but worth being ready to name as a known limitation, not something overlooked.
- **`build_plan()`'s comma-splitting** is doing double duty: it's both "how the plan is generated"
  and "the mechanism that makes the step cap reachable/testable." A goal with no commas always
  produces the original 4-step plan; a goal with N commas produces roughly N+2 steps. This is a
  deliberate test hook, not an attempt at real goal decomposition — worth being able to say that
  plainly if asked why plan length depends on comma count.
- **`fail-on-step-N` is 1-indexed against a 0-indexed steps list** — the check in `execute_run()`
  is `(i + 1) == fail_step`, comparing the loop's 0-indexed `i` to the 1-indexed number in the
  goal string. Easy to misstate as "step N" meaning `steps[N]` if not read carefully.
- **Step objects are mutated in place, not replaced.** `RunModel`/`StepModel` instances stored in
  `RUNS` are mutated directly as execution progresses (`step.status = "completed"`, etc.), and
  `GET /runs/{id}` serializes whatever is currently in the dict at request time. There's no
  separate "commit" step — the object *is* the live state. Straightforward once seen, but worth
  being able to explain why polling shows steps appearing incrementally without any extra syncing
  code.
