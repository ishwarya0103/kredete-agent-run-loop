# Kredete Agent Run Loop

A minimal but real slice of an autonomous agent's run loop: submit a goal, it executes a short
sequence of steps against a mocked tool, and you get back a tracked, credit-accounted result.
Built for the Kredete take-home task — see `TASK.md` for the original spec.

## Setup and run

```bash
chmod +x run.sh && ./run.sh
```

Creates `.venv` if it doesn't exist, installs dependencies only if they've changed, and starts
the server at http://localhost:8000. Safe to re-run any time. Ctrl-C to stop.

<details>
<summary>Manual fallback, if you'd rather not use the script</summary>

```bash
python3 -m venv .venv && source .venv/bin/activate   # first time only
pip install -r backend/requirements.txt              # first time only
uvicorn backend.main:app --reload --port 8000
```
</details>

## The endpoints

- **`POST /runs`** — body `{"goal": "..."}`, optional `Idempotency-Key` header. Creates a run and
  starts executing it in the background against the mocked tool; returns the run record
  immediately (status `pending`). A repeated `Idempotency-Key` returns the original run instead
  of starting a new one — no double execution, no double charge.
- **`GET /runs/{id}`** — returns the current run record: status, each step so far, the final
  output once done, and `credits_spent`.

## Try these in the browser

Open http://localhost:8000, type a goal, and watch the steps appear live.

| Goal | Demonstrates |
|---|---|
| `find the best budget espresso machine` | Happy path — a normal run that completes in 4 steps. |
| `fail-on-step-2: find the best budget espresso machine` | Forced partial failure — the run stops on step 2, ends in `failed`, and keeps the credits already spent. |
| `tea, coffee, juice, soda, milk, water` | Loop cap — 6 subgoals need an 8-step plan, so the run stops at the 5-step cap with `max_steps_exceeded`. |

The retry/idempotency scenario (same request submitted twice, no double-run or double-charge)
needs an `Idempotency-Key` header, which the plain browser form doesn't send — that one has to be
demonstrated with curl. See `demo.md` for the exact commands.

## Docs in this repo

- **`decisions.md`** — the required design-decisions writeup: how the loop is bounded, how the
  mid-run failure is handled, how credits are counted, and the one trade-off I'm least sure about.
- **`demo.md`** — exact curl commands to reproduce the three required scenarios (normal run,
  duplicate request, forced failure), with expected output for each.
- **`ai-context-summary.md`** — a technical summary of what was built and why, for my own
  reference while preparing the walkthrough. Not the submission's AI note.
