# Demo script — three required scenarios

Run these one at a time, in order, against a freshly started server. Each block is one command
to paste and run, followed by what you should see and what to say about it.

## Setup (do this once, before recording, or as the first thing on camera)

```bash
cd /Users/ishwarya/Desktop/kredete-agent-run-loop
source .venv/bin/activate
uvicorn backend.main:app --port 8000
```

Leave that running in one terminal. Run the commands below from a second terminal. (You can also
have http://localhost:8000 open in a browser tab to show the UI updating live alongside the curl
output, but the curl output alone is enough to narrate from.)

---

## Scenario 1: a normal run that completes in a few steps

```bash
curl -s -X POST http://localhost:8000/runs \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: demo-normal-run" \
  -d '{"goal":"find the best budget espresso machine"}' | python3 -m json.tool
```

**What you'll see:** a run record with `"status": "pending"`, an empty `"steps": []`, and
`"credits_spent": 0`. Note the `"id"` field — that's the run id.

**Say:** "The POST returns immediately, before any steps have run — execution happens in the
background so the client isn't blocked."

Now poll it (swap in the real id from the previous response, or just wait ~5 seconds and rerun
this a couple of times to watch steps fill in):

```bash
curl -s http://localhost:8000/runs/<RUN_ID> | python3 -m json.tool
```

**What you'll see (after ~4-5 seconds):** `"status": "completed"`, 4 steps each
`"status": "completed"` with a `"result"` string, a populated `"output"` field, and
`"credits_spent": 40` (4 steps × 10 credits each).

**Say:** "Every completed step adds a fixed, integer number of credits — 10 per step, 4 steps,
40 credits, no floating point anywhere in that math."

---

## Scenario 2: the exact same request sent twice (simulated client retry)

Re-run the *identical* POST from Scenario 1 — same goal, same `Idempotency-Key` header:

```bash
curl -s -X POST http://localhost:8000/runs \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: demo-normal-run" \
  -d '{"goal":"find the best budget espresso machine"}' | python3 -m json.tool
```

**What you'll see:** the *same* `"id"` as Scenario 1's run, `"status": "completed"` (or whatever
state it's currently in if you run this before it finishes), and `"credits_spent"` unchanged from
before — not doubled.

**Say:** "Same Idempotency-Key means this is treated as the same request arriving twice — the
server hands back the original run instead of starting a new one or charging credits again. This
works regardless of whether the original run had already finished."

---

## Scenario 3: a tool step forced to fail partway

```bash
curl -s -X POST http://localhost:8000/runs \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: demo-forced-failure" \
  -d '{"goal":"fail-on-step-2: find the best budget espresso machine"}' | python3 -m json.tool
```

Wait ~3-4 seconds, then:

```bash
curl -s http://localhost:8000/runs/<RUN_ID> | python3 -m json.tool
```

**What you'll see:** `"status": "failed"`. In `"steps"`: step 1 `"status": "completed"` with a
result, step 2 `"status": "failed"` with an error result, and no further steps. `"credits_spent":
10` — only the one completed step before the failure. The `"output"` field spells out that 10
credits were spent and kept (not refunded), and that retrying means a new `POST /runs` with a new
`Idempotency-Key`, not resuming this run.

**Say:** "The run stops cleanly at the point of failure. Credits already spent on the step that
actually completed are kept — that work genuinely happened — but nothing further runs. To retry,
you submit a brand-new request with a new idempotency key; this failed run itself is terminal and
never resumes."

---

## Optional: show the loop-bounding cap too

Not one of the three required scenarios, but worth having ready if asked "what stops a run from
looping forever":

```bash
curl -s -X POST http://localhost:8000/runs \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: demo-max-steps" \
  -d '{"goal":"topic-a, topic-b, topic-c, topic-d, topic-e, topic-f"}' | python3 -m json.tool
```

Wait ~6 seconds, then GET the run. **What you'll see:** `"status": "max_steps_exceeded"`, exactly
5 completed steps (out of an 8-step plan this goal would have needed), `"credits_spent": 50`, and
an `"output"` explaining the cap was hit and those 5 steps' credits are kept.
